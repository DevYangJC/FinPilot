import { describe, it, expect } from 'vitest'
import { render } from '@testing-library/react'
import MarkdownRenderer from '../components/MarkdownRenderer'

describe('MarkdownRenderer (react-markdown)', () => {
  it('渲染 GFM 表格', () => {
    const md = '| A | B |\n|---|---|\n| 1 | 2 |'
    render(<MarkdownRenderer content={md} />)
    const table = document.querySelector('.md-table')
    expect(table).not.toBeNull()
    expect(table?.textContent).toContain('1')
    expect(table?.textContent).toContain('2')
  })

  it('渲染代码块：语言标签 + 复制按钮 + 高亮类', () => {
    const md = '```python\ndef f():\n    return 1\n```'
    render(<MarkdownRenderer content={md} />)
    const block = document.querySelector('.md-code-block')
    expect(block).not.toBeNull()
    expect(block?.textContent).toContain('def f()')
    expect(document.querySelector('.md-code-lang')?.textContent).toBe('python')
    expect(document.querySelector('.md-code-copy')).not.toBeNull()
    // rehype-highlight 输出 hljs 类
    expect(document.querySelector('code.hljs')).not.toBeNull()
    expect(document.querySelector('span.hljs-keyword')).not.toBeNull()
  })

  it('链接新标签页打开', () => {
    const { container } = render(<MarkdownRenderer content="[x](https://example.com)" />)
    const a = container.querySelector('a') as HTMLAnchorElement
    expect(a.textContent).toBe('x')
    expect(a.target).toBe('_blank')
    expect(a.rel).toContain('noopener')
  })

  it('原始 HTML 不注入 DOM（XSS 防护），以转义文本显示', () => {
    render(<MarkdownRenderer content={'安全内容 <script>alert(1)</script> 之后'} />)
    expect(document.querySelector('script')).toBeNull()
    expect(document.body.textContent).toContain('安全内容')
    expect(document.body.textContent).toContain('之后')
  })

  it('行内代码渲染', () => {
    render(<MarkdownRenderer content={'inline `code` here'} />)
    expect(document.body.textContent).toContain('code')
  })

  it('列表与标题', () => {
    render(<MarkdownRenderer content={'# H1\n\n- a\n- b'} />)
    expect(document.querySelector('h1')?.textContent).toBe('H1')
    expect(document.querySelectorAll('li')).toHaveLength(2)
  })
})
