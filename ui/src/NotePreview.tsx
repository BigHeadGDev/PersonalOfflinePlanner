import { type ReactNode, useState } from 'react'
import { editor } from './editor'
import { entry } from './notes'

// Render a small Markdown subset as React text nodes. No HTML, embeds or live anchors.
function safe(url: string) {
  try {
    const u = new URL(url)
    return (
      /^https?:\/\/[^/]/i.test(url) &&
      !u.username &&
      !u.password &&
      !/[\s\\<>"\x00-\x1f]/.test(url) &&
      url.length <= 2048
    )
  } catch {
    return false
  }
}
function inline(text: string, open: (url: string) => void) {
  const nodes: ReactNode[] = []
  const parts =
    /(!?)\[([^\]\n]{1,500})\]\(([^)\n]{1,2048})\)|\*\*([^*\n]{1,1000})\*\*|\*([^*\n]{1,1000})\*|__([^_\n]{1,1000})__|\x60([^\x60]{1,1000})\x60/g
  let at = 0
  for (const m of text.matchAll(parts)) {
    const i = m.index!
    nodes.push(text.slice(at, i))
    if (m[3]) {
      const url = m[3]
      nodes.push(
        m[1] ? (
          <span key={i}>[이미지 생략 · {m[2]}]</span>
        ) : safe(url) ? (
          <button key={i} className="textLink" title={url} onClick={() => open(url)}>
            {m[2]} ↗
          </button>
        ) : (
          <span key={i}>{m[2]} (차단된 링크)</span>
        ),
      )
    } else
      nodes.push(
        m[7] ? (
          <code key={i}>{m[7]}</code>
        ) : m[5] ? (
          <em key={i}>{m[5]}</em>
        ) : (
          <strong key={i}>{m[4] || m[6]}</strong>
        ),
      )
    at = i + m[0].length
  }
  nodes.push(text.slice(at))
  return nodes
}
export function NotePreview({ body, locked }: { body: string; locked: boolean }) {
  const [url, ask] = useState('')
  const lines = body.split(/\r\n|\n|\r/)
  const positions: number[] = [0]
  for (const m of body.matchAll(/\r\n|\n|\r/g)) positions.push(m.index! + m[0].length)
  const blocks: ReactNode[] = []
  const toggle = (index: number, checked: boolean) => {
    const at = positions[index] + lines[index].indexOf('[') + 1
    editor.edit({ body: body.slice(0, at) + (checked ? 'x' : ' ') + body.slice(at + 1) })
  }
  const launch = async () => {
    if (!(await editor.flush())) return
    const { data, note } = editor.get()
    const current = entry(data!, note!.id)
    if (!current) return
    const error = await editor.update('note-link', {
      epoch: data!.epoch,
      revision: current.revision,
      id: note!.id,
      url,
    })
    if (error) editor.report(error)
    ask('')
  }
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    if (/^\s*\x60{3}/.test(line)) {
      const begin = i++
      while (i < lines.length && !/^\s*\x60{3}/.test(lines[i])) i++
      blocks.push(
        <pre key={begin}>
          <code>{lines.slice(begin + 1, i).join('\n')}</code>
        </pre>,
      )
      continue
    }
    const head = /^(#{1,6})\s+(.*)/.exec(line)
    const list = /^\s*([-+*]|\d+\.)\s+(?:\[([ xX])\]\s*)?(.*)$/.exec(line)
    const index = i
    if (head)
      blocks.push(
        <div
          className={'mdHeading level' + head[1].length}
          role="heading"
          aria-level={head[1].length}
          key={i}
        >
          {inline(head[2], ask)}
        </div>,
      )
    else if (list)
      blocks.push(
        <div className="mdList" key={i}>
          {list[2] ? (
            <input
              disabled={locked}
              type="checkbox"
              aria-label={list[3] || '체크 항목'}
              checked={list[2] !== ' '}
              onChange={(e) => toggle(index, e.target.checked)}
            />
          ) : (
            <span>{list[1].endsWith('.') ? list[1] : '•'}</span>
          )}
          <span>{inline(list[3], ask)}</span>
        </div>,
      )
    else if (line.startsWith('>'))
      blocks.push(<blockquote key={i}>{inline(line.replace(/^> ?/, ''), ask)}</blockquote>)
    else {
      // Keep large runs of ordinary lines in one text block.
      let end = i
      while (
        end + 1 < lines.length &&
        !/^(?:#{1,6}\s|>|\s*(?:\x60{3}|(?:[-+*]|\d+\.)\s))/.test(lines[end + 1])
      )
        end++
      const text = lines.slice(i, end + 1).join('\n')
      blocks.push(
        <div key={i}>
          {inline(text, ask)}
          {(!text || text.endsWith('\n')) && <br />}
        </div>,
      )
      i = end
    }
  }
  return (
    <div className="notePreview" tabIndex={0}>
      {url && (
        <div className="openUrl">
          <b>외부 브라우저에서 열까요?</b>
          <div>{url}</div>
          <button className="button" onClick={() => ask('')}>
            취소
          </button>
          <button className="button primary" disabled={locked} onClick={launch}>
            링크 열기
          </button>
        </div>
      )}
      {blocks}
    </div>
  )
}
