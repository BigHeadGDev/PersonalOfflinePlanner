import { useEffect, useRef, useState } from 'react'
import { X, Trash2, ExternalLink, Plus, LockKeyhole } from 'lucide-react'
import { editor } from './editor'
import {
  blank,
  kinds,
  colors,
  statuses,
  overlap,
  type Item,
  type Kind,
  type Entry,
  type Catalog,
} from './plan'

export type Draft = { entry: Entry; epoch: string }
type Props = { draft: Draft; db: Catalog; day: string; busy: boolean; close: () => void }
export function Composer({ draft, db, day, busy, close }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const title = useRef<HTMLInputElement>(null)
  const composing = useRef(false)
  const sending = useRef(false)
  const [base, setBase] = useState(draft.entry)
  const [i, set] = useState(base.value)
  const [error, fail] = useState('')
  const [deleting, remove] = useState(false)
  const [check, addCheck] = useState('')
  const [request] = useState(() => crypto.randomUUID())
  const edit = (v: Partial<Item>) => {
    set({ ...i, ...v })
    fail('')
  }
  const isEvent = i.kind === 'event',
    isTask = i.kind === 'task'
  const linked = isEvent && !!i.link
  const original = db.byId.get(i.id)
  const stale = original && original.revision !== base.revision
  const related = db.active.filter((a) => a.link === i.id)
  useEffect(() => {
    if (error) dialog.current?.querySelector('[role="alert"]')?.scrollIntoView({ block: 'center' })
  }, [error])
  const options = db.active.filter((a) => a.kind === 'task' || (!isEvent && a.kind === 'event'))
  const parent = db.parent(deleting ? base.value : i)
  const clashes = db.events.filter((a) => overlap(a, i))
  const hasTime = i.start.length === 16
  const commit = async () => {
    if (composing.current || sending.current || busy) return
    const value = deleting
      ? { ...base.value, deleted: true }
      : { ...i, title: (linked ? db.label(i) : i.title).trim(), deleted: false }
    if (!value.title) return fail('제목을 입력하세요.')
    if (!deleting && isEvent && (!i.start || !i.end || (i.allDay ? i.end < i.start : i.end <= i.start)))
      return fail('종료를 시작 이후로 설정하세요.')
    if (!deleting && i.url && !/^https?:\/\/[^\s]+$/i.test(i.url))
      return fail('http 또는 https 웹 주소를 입력하세요.')
    if (!deleting && check.trim()) value.checks = [...i.checks, { text: check.trim(), done: false }]
    sending.current = true
    const message = await editor.update('item', {
      item: value,
      revision: base.revision,
      epoch: draft.epoch,
      request,
    })
    sending.current = false
    if (message) fail(message)
    else close()
  }
  useEffect(() => {
    const el = dialog.current!
    el.showModal()
    title.current?.focus()
    return () => el.close()
  }, [])
  const cancel = () => {
    if (busy) return
    if (deleting) remove(false)
    else close()
  }
  const changeKind = (kind: Kind) => {
    if (i.kind === kind) return
    set({ ...blank(kind, day).value, title: i.title, body: i.body, category: i.category })
    fail('')
    addCheck('')
    title.current?.focus()
  }
  const chooseParent = (id: string) => {
    const task = db.byId.get(id)?.value
    edit({
      link: id,
      ...(isEvent
        ? {
            title: task?.title || db.label(i),
            category: task?.category || i.category,
            status: task ? 'open' : db.source(i).status,
          }
        : {}),
    })
  }
  const checkAdd = () => {
    if (check.trim()) {
      edit({ checks: [...i.checks, { text: check.trim(), done: false }] })
      addCheck('')
    }
  }
  return (
    <dialog
      className="composer"
      ref={dialog}
      aria-label="빠른 입력"
      onCancel={(e) => {
        e.preventDefault()
        cancel()
      }}
      onCompositionStart={() => {
        composing.current = true
      }}
      onCompositionEnd={() => {
        composing.current = false
      }}
      onKeyDown={(e) => {
        if (
          e.key !== 'Enter' ||
          e.nativeEvent.isComposing ||
          composing.current ||
          e.nativeEvent.keyCode === 229
        )
          return
        const t = e.target as HTMLElement
        if (t.tagName === 'BUTTON' || t.tagName === 'SELECT' || (t.tagName === 'TEXTAREA' && !e.ctrlKey))
          return
        e.preventDefault()
        if (e.repeat || deleting) return
        if (t.id === 'addCheck') {
          checkAdd()
          return
        }
        void commit()
      }}
    >
      <header>
        {base.revision || deleting ? (
          <h2>
            {kinds[i.kind]} {deleting ? '삭제' : '편집'}
          </h2>
        ) : (
          <div className="toggle">
            {(Object.keys(kinds) as Kind[]).map((k) => (
              <button key={k} aria-pressed={i.kind === k} onClick={() => changeKind(k)}>
                {kinds[k]}
              </button>
            ))}
          </div>
        )}
        <button className="icon" title="닫기" onClick={cancel}>
          <X />
        </button>
      </header>
      {deleting ? (
        <div className="deletion">
          <h3>{db.label(base.value)}</h3>
          <p>휴지통으로 옮기고 이 항목의 알림을 중지합니다.</p>
          {base.value.link && <p>연결된 {parent ? kinds[parent.kind] : '항목'}은 그대로 남습니다.</p>}
          {related.length > 0 && (
            <>
              <p>
                연결된 일정 {related.filter((a) => a.kind === 'event').length}건과 메모{' '}
                {related.filter((a) => a.kind === 'note').length}건은 유지됩니다. 연결된 일정의 알림과 완료
                연동은 복구할 때까지 중지됩니다.
              </p>
              <p>{related.map(db.label).join(' · ')}</p>
            </>
          )}
        </div>
      ) : (
        <fieldset disabled={busy}>
          <input
            className="subject"
            aria-label="제목"
            ref={title}
            placeholder={isTask ? '할 일 제목' : isEvent ? '일정 제목' : '메모 제목'}
            value={linked ? db.label(i) : i.title}
            readOnly={linked}
            maxLength={500}
            onChange={(e) => edit({ title: e.target.value })}
          />
          {linked && <small>제목과 완료 상태는 연결한 할 일에서 관리합니다.</small>}
          {!isTask && (
            <label>
              {isEvent ? '할 일 연결' : '관련 항목'}
              <select value={i.link} onChange={(e) => chooseParent(e.target.value)}>
                <option value="">연결 안 함</option>
                {parent?.deleted && <option value={parent.id}>휴지통 · {parent.title}</option>}
                {options.map((a) => (
                  <option key={a.id} value={a.id}>
                    {kinds[a.kind]} · {db.label(a)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {isEvent && (
            <>
              <div className="row">
                <label className="tick">
                  <input
                    type="checkbox"
                    checked={i.allDay}
                    onChange={(e) =>
                      edit(
                        e.target.checked
                          ? {
                              allDay: true,
                              start: i.start.slice(0, 10),
                              end: i.end.slice(0, 10),
                              remind: null,
                            }
                          : { allDay: false, start: i.start + 'T09:00', end: i.end + 'T10:00' },
                      )
                    }
                  />
                  종일
                </label>
                <label className="tick">
                  <input
                    type="checkbox"
                    checked={i.fixed}
                    onChange={(e) =>
                      edit({ fixed: e.target.checked, color: e.target.checked ? 'red' : i.color })
                    }
                  />
                  <LockKeyhole size={15} />
                  고정 일정
                </label>
              </div>
              <div className="fields">
                {(['start', 'end'] as const).map((k) => (
                  <label key={k}>
                    {k === 'start' ? '시작' : '종료'}
                    <input
                      type={i.allDay ? 'date' : 'datetime-local'}
                      value={i[k]}
                      onChange={(e) => edit({ [k]: e.target.value })}
                    />
                  </label>
                ))}
              </div>
              {clashes.length > 0 && (
                <small className="warning">
                  겹치는 일정 · {clashes.map(db.label).join(', ')} (기존 일정 유지)
                </small>
              )}
            </>
          )}
          {isTask && (
            <>
              <div className="fields">
                <label>
                  마감일
                  <input
                    type="date"
                    value={i.start.slice(0, 10)}
                    onChange={(e) =>
                      edit({
                        start: e.target.value ? e.target.value + i.start.slice(10) : '',
                        ...(!e.target.value ? { pin: false, remind: null } : {}),
                      })
                    }
                  />
                </label>
                <label>
                  마감 시각
                  <input
                    type="time"
                    disabled={!i.start}
                    value={i.start.slice(11)}
                    onChange={(e) =>
                      edit({
                        start: i.start.slice(0, 10) + (e.target.value ? 'T' + e.target.value : ''),
                        ...(!e.target.value ? { remind: null } : {}),
                      })
                    }
                  />
                </label>
              </div>
              {!i.start && <small>마감일을 비워 두면 날짜 없는 할 일에 저장됩니다.</small>}
              <div className="fields">
                <label>
                  예상 시간 (분)
                  <input
                    type="number"
                    min="1"
                    max="99999"
                    value={i.estimate || ''}
                    placeholder="선택"
                    onChange={(e) => edit({ estimate: Number(e.target.value) })}
                  />
                </label>
                <label>
                  우선순위
                  <select
                    value={i.priority}
                    onChange={(e) => edit({ priority: e.target.value as Item['priority'] })}
                  >
                    <option value="normal">보통</option>
                    <option value="high">높음</option>
                    <option value="low">낮음</option>
                  </select>
                </label>
              </div>
            </>
          )}
          <div className="fields">
            <label>
              활동 분류
              <input
                list="categories"
                placeholder="예) 공부, 생활"
                maxLength={60}
                value={i.category}
                onChange={(e) => edit({ category: e.target.value })}
              />
            </label>
            <datalist id="categories">
              {[...new Set(db.active.map((a) => a.category).filter(Boolean))].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </datalist>
            {isEvent ? (
              <label>
                일정 색상
                <select value={i.color} onChange={(e) => edit({ color: e.target.value as Item['color'] })}>
                  {Object.entries(colors).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              isTask && <StatusField i={i} edit={edit} />
            )}
          </div>
          {isEvent && (
            <>
              <div className="fields">
                <label>
                  장소
                  <input
                    maxLength={300}
                    value={i.location}
                    onChange={(e) => edit({ location: e.target.value })}
                  />
                </label>
                {!linked && <StatusField i={i} edit={edit} />}
              </div>
              <div className="row">
                <label>
                  웹 링크
                  <input
                    type="url"
                    value={i.url}
                    onChange={(e) => edit({ url: e.target.value })}
                    placeholder="https://"
                  />
                </label>
                {base.value.url && base.value.url === i.url && (
                  <button
                    className="button"
                    onClick={async () =>
                      fail(
                        await editor.update('link', {
                          epoch: draft.epoch,
                          revision: base.revision,
                          item: base.value,
                          request,
                        }),
                      )
                    }
                  >
                    <ExternalLink />
                    열기
                  </button>
                )}
              </div>
            </>
          )}
          {(isTask || isEvent) && (
            <div className="fields">
              <label>
                알림
                <select
                  disabled={!hasTime}
                  value={i.remind ?? ''}
                  onChange={(e) => edit({ remind: e.target.value === '' ? null : Number(e.target.value) })}
                >
                  <option value="">{hasTime ? '없음' : '시각 지정 후 선택'}</option>
                  {[0, 5, 10, 15, 30, 60, 1440].map((n) => (
                    <option key={n} value={n}>
                      {n === 0 ? '정각' : n === 1440 ? '하루 전' : n + '분 전'}
                    </option>
                  ))}
                </select>
              </label>
              <label className="tick">
                <input
                  type="checkbox"
                  disabled={!i.start}
                  checked={i.pin}
                  onChange={(e) => edit({ pin: e.target.checked })}
                />
                D-Day 고정
              </label>
            </div>
          )}
          {isTask && (
            <div className="checks">
              {i.checks.map((a, n) => (
                <div className="row" key={n}>
                  <input
                    aria-label="체크"
                    type="checkbox"
                    checked={a.done}
                    onChange={() =>
                      edit({ checks: i.checks.map((v, j) => (j === n ? { ...v, done: !v.done } : v)) })
                    }
                  />
                  <input
                    aria-label="체크리스트 내용"
                    maxLength={500}
                    value={a.text}
                    onChange={(e) =>
                      edit({ checks: i.checks.map((v, j) => (j === n ? { ...v, text: e.target.value } : v)) })
                    }
                  />
                  <button
                    title="체크 항목 삭제"
                    onClick={() => edit({ checks: i.checks.filter((_, j) => n !== j) })}
                  >
                    <X />
                  </button>
                </div>
              ))}
              <div className="row">
                <input
                  id="addCheck"
                  placeholder="체크리스트 추가"
                  maxLength={500}
                  value={check}
                  onChange={(e) => addCheck(e.target.value)}
                />
                <button className="icon" title="체크 추가" onClick={checkAdd}>
                  <Plus />
                </button>
              </div>
            </div>
          )}
          <label>
            {i.kind === 'note' ? '메모 본문' : '상세 내용'}
            <textarea
              placeholder="내용을 적어 두세요."
              maxLength={100000}
              value={i.body}
              onChange={(e) => edit({ body: e.target.value })}
            />
          </label>
          {related.length > 0 && <small>연결된 항목 · {related.map(db.label).join(' / ')}</small>}
        </fieldset>
      )}
      {error && (
        <p role="alert" className="warning">
          {error}
        </p>
      )}
      {stale && base.revision > 0 && (
        <div className="problem">
          {original.value.deleted
            ? '다른 창에서 삭제했습니다. 휴지통에서 복구할 수 있습니다.'
            : '저장된 내용이 바뀌었습니다.'}
          <pre>
            {original.value.title} · {original.value.start} {statuses[original.value.status]}
            {'\n'}
            {original.value.body}
          </pre>
          <button
            className="button"
            onClick={() => {
              if (original.value.deleted) {
                close()
                return
              }
              setBase(original)
              set(original.value)
              remove(false)
              fail('')
              addCheck('')
            }}
          >
            최신본 사용
          </button>
        </div>
      )}
      <footer>
        {base.revision > 0 && !deleting && (
          <button
            className="icon warning"
            onClick={() => {
              remove(true)
              fail('')
            }}
          >
            <Trash2 />
            삭제
          </button>
        )}
        <button className="button" onClick={cancel}>
          취소
        </button>
        <button className="button primary" disabled={busy} onClick={commit}>
          {deleting ? '휴지통으로 이동' : busy ? '저장 중' : '저장'}
          {!deleting && <kbd>Ctrl Enter</kbd>}
        </button>
      </footer>
    </dialog>
  )
}
function StatusField({ i, edit }: { i: Item; edit: (v: Partial<Item>) => void }) {
  return (
    <label>
      상태
      <select value={i.status} onChange={(e) => edit({ status: e.target.value as Item['status'] })}>
        {Object.entries(statuses).map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
    </label>
  )
}
