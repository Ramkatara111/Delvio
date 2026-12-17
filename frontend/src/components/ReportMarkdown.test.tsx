import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { jumpTarget } from '../reportLinks'
import ReportMarkdown from './ReportMarkdown'

const REPORT = `# Coffee

- Coffee may lower the risk of type 2 diabetes. [[1]](#source-1)

## Sources

1. <a id="source-1"></a>[A study](<https://example.com/study>) — example.com (study, reliability high)
`

const html = (markdown: string) => renderToStaticMarkup(<ReportMarkdown markdown={markdown} />)

describe('ReportMarkdown', () => {
  it('keeps citations and their targets', () => {
    const out = html(REPORT)
    expect(out).toContain('href="#source-1"')
    expect(out).toContain('id="user-content-source-1"')
    expect(out).toContain('<h1>Coffee</h1>')
  })

  it('opens web pages in a new tab', () => {
    expect(html(REPORT)).toContain('href="https://example.com/study" target="_blank" rel="noopener noreferrer"')
  })

  it('removes dangerous HTML that came from a web page', () => {
    const out = html(
      '1. <a id="source-1"></a>Title <img src="x" onerror="alert(1)"><script>alert(2)</script> [x](javascript:alert(3))',
    )
    expect(out).not.toContain('onerror')
    expect(out).not.toContain('<script')
    expect(out).not.toContain('javascript:')
  })
})

describe('jumpTarget', () => {
  it('maps citations to the renamed ids, and ignores other links', () => {
    expect(jumpTarget('#source-4')).toBe('user-content-source-4')
    expect(jumpTarget('https://example.com')).toBeNull()
    expect(jumpTarget('#')).toBeNull()
    expect(jumpTarget(undefined)).toBeNull()
  })
})
