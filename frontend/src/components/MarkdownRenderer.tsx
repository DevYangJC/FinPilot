import { useCallback, useMemo } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import rehypeSanitize, { defaultSchema } from 'rehype-sanitize'
import 'highlight.js/styles/github-dark.css'

/**
 * MarkdownRenderer
 * ----------------
 * 金融 Agent 返回的表格 / 代码 / 结构化内容渲染器。
 *
 * 基于 react-markdown + remark-gfm + rehype-highlight（highlight.js 全语言
 * 高亮，替代旧版手写正则解析器与自制语法高亮）+ rehype-sanitize（XSS 清洗，
 * 原始 HTML 一律剥离，仅允许 markdown 生成的元素）。
 *
 * 保留旧版 DOM 结构与 CSS 类名（md-body / md-code-block / md-table 等），
 * 主题样式与复制按钮行为不变。
 */

interface MarkdownRendererProps {
  content: string
  className?: string
}

// 默认 schema 对 code/span 的 className 仅放行 language-*（防 class 注入），
// 会把 rehype-highlight 生成的 hljs 类剥掉，这里扩展放行 hljs-* 与 language-*
const sanitizeSchema = {
  ...defaultSchema,
  attributes: {
    ...defaultSchema.attributes,
    code: [['className', /^(hljs|language-)/]],
    span: [['className', /^hljs-/]],
  },
}

/* ------------------------------------------------------------------ */
/*  注入一次样式（与旧版类名保持一致，语法高亮由 highlight.js 主题接管）   */
/* ------------------------------------------------------------------ */

let styleInjected = false
function ensureStyle(): void {
  if (styleInjected || typeof document === 'undefined') return
  styleInjected = true
  const css = `
.md-body { font-size: 0.875rem; line-height: 1.65; word-break: break-word; }
.md-body > :first-child { margin-top: 0; }
.md-body > :last-child { margin-bottom: 0; }
.md-body h1 { font-size: 1.5rem; font-weight: 700; margin: 0.8em 0 0.4em; }
.md-body h2 { font-size: 1.3rem; font-weight: 700; margin: 0.8em 0 0.4em; }
.md-body h3 { font-size: 1.12rem; font-weight: 600; margin: 0.7em 0 0.35em; }
.md-body h4 { font-size: 1rem; font-weight: 600; margin: 0.6em 0 0.3em; }
.md-body h5,.md-body h6 { font-size: 0.9rem; font-weight: 600; margin: 0.5em 0 0.3em; }
.md-body p { margin: 0.5em 0; }
.md-body ul,.md-body ol { margin: 0.5em 0; padding-left: 1.5em; }
.md-body li { margin: 0.2em 0; }
.md-body blockquote { margin: 0.5em 0; padding: 0.3em 0.9em; border-left: 3px solid var(--color-border,#444); color: var(--color-text-muted,#9aa); background: rgba(127,127,127,0.06); }
.md-body hr { border: none; border-top: 1px solid var(--color-border,#444); margin: 0.9em 0; }
.md-body a { color: var(--color-primary,#3b82f6); text-decoration: underline; }
.md-body a:hover { opacity: 0.85; }
.md-body img { max-width: 100%; border-radius: 6px; }
.md-body :not(pre) > code { background: rgba(127,127,127,0.18); padding: 1px 5px; border-radius: 4px; font-family: var(--font-mono,monospace); font-size: 0.85em; }
.md-body .md-table-wrap { overflow-x: auto; margin: 0.6em 0; }
.md-body .md-table { width: 100%; border-collapse: collapse; font-size: 0.82rem; }
.md-body .md-table th,.md-body .md-table td { border: 1px solid var(--color-border,#3a3f4b); padding: 6px 10px; text-align: left; vertical-align: top; }
.md-body .md-table th { background: rgba(127,127,127,0.12); font-weight: 700; }
.md-body .md-table tbody tr:nth-child(even) { background: rgba(127,127,127,0.04); }
.md-body .md-code-block { margin: 0.6em 0; border: 1px solid var(--color-border,#3a3f4b); border-radius: 8px; overflow: hidden; background: rgba(0,0,0,0.28); }
.md-body .md-code-head { display: flex; justify-content: space-between; align-items: center; padding: 4px 10px; font-size: 0.7rem; color: #9aa4b2; border-bottom: 1px solid var(--color-border,#3a3f4b); background: rgba(127,127,127,0.08); }
.md-body .md-code-lang { font-family: var(--font-mono,monospace); text-transform: lowercase; }
.md-body .md-code-copy { background: transparent; border: 1px solid #4a505c; color: #9aa4b2; border-radius: 4px; padding: 1px 9px; font-size: 0.7rem; cursor: pointer; transition: all .15s ease; }
.md-body .md-code-copy:hover { background: rgba(255,255,255,0.1); color: #fff; border-color: #6a707c; }
.md-body .md-code-block pre { margin: 0; padding: 10px 12px; overflow-x: auto; }
.md-body .md-code-block pre code { font-family: var(--font-mono,monospace); font-size: 0.8rem; line-height: 1.55; white-space: pre; color: #e6edf3; }
.md-body strong { font-weight: 700; }
.md-body em { font-style: italic; }
.md-body del { text-decoration: line-through; opacity: 0.8; }
`
  const style = document.createElement('style')
  style.setAttribute('data-md-renderer', 'true')
  style.textContent = css
  document.head.appendChild(style)
}
ensureStyle()

/* ------------------------------------------------------------------ */
/*  组件                                                                */
/* ------------------------------------------------------------------ */

export default function MarkdownRenderer({ content, className }: MarkdownRendererProps) {
  const sanitized = useMemo(() => content ?? '', [content])

  const handleClick = useCallback((e: React.MouseEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement
    const btn = target.closest('.md-code-copy') as HTMLButtonElement | null
    if (!btn) return
    const block = btn.closest('.md-code-block')
    const codeEl = block?.querySelector('pre code')
    if (!codeEl) return
    const text = codeEl.textContent || ''
    const clipboard = navigator.clipboard
    const flash = () => {
      const original = btn.textContent
      btn.textContent = '已复制'
      window.setTimeout(() => {
        btn.textContent = original
      }, 1500)
    }
    if (clipboard && typeof clipboard.writeText === 'function') {
      void clipboard.writeText(text).then(flash).catch(() => {
        /* ignore */
      })
    } else {
      // 回退：使用临时 textarea 执行复制
      try {
        const ta = document.createElement('textarea')
        ta.value = text
        ta.style.position = 'fixed'
        ta.style.opacity = '0'
        document.body.appendChild(ta)
        ta.select()
        document.execCommand('copy')
        document.body.removeChild(ta)
        flash()
      } catch {
        /* ignore */
      }
    }
  }, [])

  return (
    <div
      className={`md-body${className ? ` ${className}` : ''}`}
      onClick={handleClick}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight, [rehypeSanitize, sanitizeSchema]]}
        components={{
          // 链接默认新标签页打开
          a: (props) => <a {...props} target="_blank" rel="noopener noreferrer" />,
          // 图片懒加载
          img: (props) => <img {...props} loading="lazy" />,
          // 表格套滚动容器，类名与旧版 CSS 一致
          table: (props) => (
            <div className="md-table-wrap">
              <table className="md-table" {...props} />
            </div>
          ),
          // 代码块：语言标签 + 复制按钮 + pre（事件委托见容器 onClick）
          pre: ({ children }) => {
            const codeEl = children as
              | React.ReactElement<{ className?: string }>
              | null
              | undefined
            const cls = String(codeEl?.props?.className || '')
            const lang = (cls.match(/language-([\w+-]+)/) || [])[1] || ''
            return (
              <div className="md-code-block">
                <div className="md-code-head">
                  <span className="md-code-lang">{lang || 'text'}</span>
                  <button type="button" className="md-code-copy">
                    复制
                  </button>
                </div>
                <pre>{children}</pre>
              </div>
            )
          },
        }}
      >
        {sanitized}
      </ReactMarkdown>
    </div>
  )
}
