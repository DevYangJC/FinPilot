import { FetchError } from '../utils/errors'

/**
 * 与后端 /agent/chat/stream 的共享 SSE 客户端。
 *
 * 单一事实来源：桌面 AgentChatPage 与移动端 useAgentChatStream 此前各自
 * 实现了一套 fetch + ReadableStream 解析（协议极易漂移），这里统一协议层，
 * 调用方只负责把事件映射到自己的 UI 状态。
 */
export interface SseEvent {
  type: string
  content?: string
  message?: string
  conversation_id?: string
  thinking_time_ms?: number
  payload?: Record<string, unknown>
}

export interface StreamChatPayload {
  question: string
  conversation_id?: string | null
  history?: Array<{ role: string; content: string }>
  deep_think?: boolean
  use_web?: boolean
  files?: Array<{ name: string; type?: string; size?: number; base64?: string }>
  model?: string
}

export interface StreamChatOptions {
  payload: StreamChatPayload
  /** 每解析出一个 SSE 事件即回调（含 error 类型，UI 展示由调用方决定） */
  onEvent: (ev: SseEvent) => void
  /** 外部中止（AbortController.signal） */
  signal?: AbortSignal
}

/**
 * POST {base}/agent/chat/stream 并逐帧解析 SSE（data: 前缀，JSON 事件）。
 * 解析出错的行静默跳过；HTTP 非 2xx 抛 FetchError。
 */
export async function streamAgentChat(options: StreamChatOptions): Promise<void> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1'
  const endpoint = `${baseUrl}/agent/chat/stream`

  const response = await fetch(endpoint, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(options.payload),
    signal: options.signal,
  })

  if (!response.ok) {
    const text = await response.text()
    throw new FetchError({
      status: response.status,
      url: endpoint,
      method: 'POST',
      bodyText: text,
      message: text || `HTTP ${response.status}`,
    })
  }

  const reader = response.body?.getReader()
  if (!reader) {
    throw new FetchError({
      status: response.status,
      url: endpoint,
      method: 'POST',
      message: 'stream body not readable',
    })
  }

  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''
    for (const line of lines) {
      const trimmed = line.trim()
      if (!trimmed.startsWith('data: ')) continue
      const jsonStr = trimmed.slice(6)
      if (jsonStr === '[DONE]') continue
      try {
        options.onEvent(JSON.parse(jsonStr) as SseEvent)
      } catch {
        // 跳过无法解析的行，不中断整个流
      }
    }
  }
}
