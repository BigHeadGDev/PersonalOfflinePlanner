import { useDeferredValue, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { LockKeyhole, Pin, RotateCcw, Search, SlidersHorizontal, Plus } from 'lucide-react'
import { editor, type Snapshot } from './editor'
import { dateKey } from './plan'
import { noteTitle, info, notesOnly, refs } from './notes'
import { Writer } from './NoteWriter'

const blank = { q: '', tag: '', subject: '', from: '', to: '' }
function snippet(text: string, term: string) {
  const value = text.trim().replace(/[\r\n]+/g, ' ')
  const at = term ? value.toLowerCase().indexOf(term) : -1
  const begin = Math.max(0, at - 25)
  return (
    <>
      {begin > 0 ? '…' : ''}
      {at < 0 ? (
        value.slice(0, 110)
      ) : (
        <>
          {value.slice(begin, at)}
          <mark>{value.slice(at, at + term.length)}</mark>
          {value.slice(at + term.length, at + term.length + 82)}
        </>
      )}
    </>
  )
}

export function Notebook({ data }: { data: Snapshot }) {
  const { note, stage } = useSyncExternalStore(editor.subscribe, editor.get)
  const [filter, set] = useState(blank)
  const [opened, detail] = useState(false)
  const [show, filters] = useState(false)
  const [sort, order] = useState<'created' | 'updated'>('updated')
  const [limit, more] = useState(60)
  const input = useRef<HTMLInputElement>(null)
  const search = useDeferredValue(filter.q.trim().toLowerCase())
  const change = (v: Partial<typeof blank>) => {
    set({ ...filter, ...v })
    more(60)
  }
  const pick = async (id: string) => {
    if (!(await editor.choose(id))) return
    detail(true)
    if (!id)
      requestAnimationFrame(() =>
        document.querySelector<HTMLTextAreaElement>('.noteWriter textarea')?.focus(),
      )
  }
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (!e.ctrlKey || e.isComposing || e.repeat || document.querySelector('dialog[open]')) return
      if (e.key.toLowerCase() === 'f') {
        e.preventDefault()
        detail(false)
        requestAnimationFrame(() => input.current?.focus())
      }
      if (e.key.toLowerCase() === 'n') {
        e.preventDefault()
        void pick('')
      }
    }
    const fresh = () => void pick('')
    window.addEventListener('keydown', key)
    window.addEventListener('pop-new-note', fresh)
    return () => {
      window.removeEventListener('keydown', key)
      window.removeEventListener('pop-new-note', fresh)
    }
  }, [])
  const indexed = useMemo(
    () =>
      data.items.filter(notesOnly).map((e) => {
        const n = e.value
        return { e, n, haystack: (n.title + '\n' + n.body).toLowerCase(), day: dateKey(new Date(e.updated)) }
      }),
    [data.items],
  )
  const tags = useMemo(() => Array.from(new Set(indexed.flatMap(({ n }) => info(n).tags))).sort(), [indexed])
  const subjects = Object.values(data.study.entries).filter((n) => n.kind === 'subject')
  const rows = useMemo(
    () =>
      indexed
        .filter(({ n, haystack, day }) => {
          if (search && !haystack.includes(search)) return false
          if (filter.tag && !info(n).tags.includes(filter.tag)) return false
          if ((filter.from && day < filter.from) || (filter.to && day > filter.to)) return false
          if (!data.display.studyHidden && filter.subject) {
            const linked = refs(n)
              .filter((r) => r.kind === 'study')
              .map((r) => data.study.entries[r.id])
            const fixed = linked.filter((t) => t?.kind === 'subject')
            return (fixed.length ? fixed : linked).some(
              (t) => t?.id === filter.subject || t?.parent === filter.subject,
            )
          }
          return true
        })
        .sort(
          (a, b) => Number(b.n.pin) - Number(a.n.pin) || (b.e[sort] || '').localeCompare(a.e[sort] || ''),
        ),
    [
      indexed,
      filter.tag,
      filter.from,
      filter.to,
      filter.subject,
      search,
      sort,
      data.study,
      data.display.studyHidden,
    ],
  )
  const applied = !!(filter.tag || filter.from || filter.to || filter.subject)
  const focusIndex = (i: number) => {
    if (i < 0 || i >= rows.length) return
    if (i >= limit) more(i + 60)
    requestAnimationFrame(() => document.querySelectorAll<HTMLButtonElement>('.noteResult')[i]?.focus())
  }
  const narrow = opened || stage === 'failed' || stage === 'conflict'
  return (
    <section className={'notebook ' + (narrow ? 'reading' : 'listing')}>
      <div className="noteBrowser">
        <div className="noteSearch">
          <Search size={17} />
          <input
            ref={input}
            type="search"
            aria-label="메모 검색"
            placeholder="제목과 본문 검색"
            value={filter.q}
            onChange={(e) => change({ q: e.target.value })}
            onKeyDown={(e) => {
              if (e.nativeEvent.isComposing || e.keyCode === 229) return
              if (e.key === 'Enter' && rows.length && !e.repeat) {
                e.preventDefault()
                void pick(rows[0].n.id)
              }
              if (e.key === 'ArrowDown') {
                e.preventDefault()
                focusIndex(0)
              }
              if (e.key === 'Escape') set(blank)
            }}
          />
          <button title="검색 필터" aria-pressed={show || applied} onClick={() => filters(!show)}>
            <SlidersHorizontal size={17} />
          </button>
        </div>
        {show && (
          <div className="noteFilters">
            <label>
              수정일 시작
              <input type="date" value={filter.from} onChange={(e) => change({ from: e.target.value })} />
            </label>
            <label>
              수정일 끝
              <input type="date" value={filter.to} onChange={(e) => change({ to: e.target.value })} />
            </label>
            {!data.display.studyHidden && (
              <select
                aria-label="과목 필터"
                value={filter.subject}
                onChange={(e) => change({ subject: e.target.value })}
              >
                <option value="">모든 과목</option>
                {subjects.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.name}
                    {n.archived ? ' (보관)' : ''}
                  </option>
                ))}
              </select>
            )}
            <select
              aria-label="태그 필터"
              value={filter.tag}
              onChange={(e) => change({ tag: e.target.value })}
            >
              <option value="">모든 태그</option>
              {tags.map((t) => (
                <option key={t} value={t}>
                  #{t}
                </option>
              ))}
            </select>
          </div>
        )}
        <div className="noteSort">
          <b>{rows.length}개</b>
          {(applied || filter.q) && (
            <button className="small" onClick={() => set(blank)}>
              <RotateCcw size={13} />
              초기화
            </button>
          )}
          <select aria-label="정렬" value={sort} onChange={(e) => order(e.target.value as typeof sort)}>
            <option value="updated">최근 수정순</option>
            <option value="created">최근 생성순</option>
          </select>
        </div>
        <div
          className="results"
          key={JSON.stringify([search, filter.tag, filter.from, filter.to, filter.subject, sort])}
        >
          {rows.slice(0, limit).map(({ n, e }, idx) => {
            const hidden = info(n).sensitive
            return (
              <div key={n.id}>
                {(!idx || rows[idx - 1].n.pin !== n.pin) && <h3>{n.pin ? '고정한 메모' : '일반 메모'}</h3>}
                <button
                  className="noteResult"
                  onClick={() => pick(n.id)}
                  aria-pressed={note?.id === n.id}
                  onKeyDown={(e) => {
                    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                      e.preventDefault()
                      focusIndex(idx + (e.key === 'ArrowDown' ? 1 : -1))
                    }
                  }}
                >
                  <span className="resultTop">
                    {n.pin && <Pin size={13} />} {hidden && <LockKeyhole size={14} />}
                    <b>{snippet(noteTitle(n), hidden ? '' : search)}</b>
                  </span>
                  <span>{hidden ? '미리보기 숨김' : snippet(n.body || '본문 없음', search)}</span>
                  <small>
                    <time>
                      {new Date(e[sort] || e.updated).toLocaleString('ko-KR', {
                        month: 'numeric',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                        hour12: false,
                      })}
                    </time>
                    {!hidden &&
                      info(n)
                        .tags.slice(0, 2)
                        .map((t) => <span key={t}>#{t}</span>)}
                  </small>
                </button>
              </div>
            )
          })}
          {!rows.length && (
            <div className="noNotes">
              {indexed.length ? '조건에 맞는 메모가 없습니다.' : '저장된 메모가 없습니다.'}
              <button className="small" onClick={() => pick('')}>
                <Plus size={15} />새 메모
              </button>
            </div>
          )}
          {rows.length > limit && (
            <button className="button" onClick={() => more(limit + 60)}>
              더 보기
            </button>
          )}
        </div>
      </div>
      <Writer key={note!.id} back={() => detail(false)} />
    </section>
  )
}
