import { useState, useRef, useEffect, useSyncExternalStore, useMemo } from 'react'
import {
  ArrowLeft,
  Check,
  Link2,
  LockKeyhole,
  NotebookPen,
  PictureInPicture2,
  Pin,
  Plus,
  Trash2,
  X,
  ListPlus,
} from 'lucide-react'
import { editor, type Snapshot } from './editor'
import { info, refs, noteTitle, refName, entry, focusRefs, related, notesOnly, targets, isRef } from './notes'
import type { Item, NoteRef, NoteInfo } from './plan'
import { NotePreview } from './NotePreview'
import './notes.css'

const useNotes = () => useSyncExternalStore(editor.subscribe, editor.get)
const statusLabels = {
  loading: '연결 중',
  saved: '저장됨',
  saving: '저장 중',
  dirty: '저장 대기',
  failed: '저장 실패',
  conflict: '변경 충돌',
}
const focusBody = () =>
  requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>('.noteWriter textarea')?.focus())

export function RelatedNotes({ data, kind, id }: { data: Snapshot; kind: NoteRef['kind']; id: string }) {
  const list = data.items.filter((e) => notesOnly(e) && related(e.value, { kind, id }))
  if (!list.length) return null
  return (
    <details className="relatedNotes">
      <summary>관련 메모 {list.length}개</summary>
      {list.map(({ value: n }) => (
        <details key={n.id}>
          <summary>{noteTitle(n)}</summary>
          <p>{info(n).sensitive ? '민감한 메모는 메모 화면에서 확인하세요.' : n.body || n.title}</p>
        </details>
      ))}
    </details>
  )
}

function Changes() {
  const { stage, data, note } = useNotes()
  if (stage === 'failed')
    return (
      <div className="problem" role="alert">
        저장하지 못했습니다. 입력은 이 창에 남아 있습니다.
        <button className="button" onClick={() => editor.flush()}>
          다시 시도
        </button>
      </div>
    )
  if (stage !== 'conflict') return null
  const current = entry(data!, note!.id)?.value
  return (
    <div className="problem" role="alert">
      <b>다른 창에서 변경했습니다. 내 초안을 유지하고 있습니다.</b>
      <p>최신본{current?.deleted ? ' · 휴지통' : ''}</p>
      <pre>{current ? current.title + '\n' + current.body : '복원 후 원본 없음'}</pre>
      <div className="row">
        <button className="button" onClick={() => editor.resolve(false)}>
          최신본 사용
        </button>
        <button className="button primary" onClick={() => editor.resolve(true)}>
          둘 다 보관
        </button>
      </div>
    </div>
  )
}

function LinkPanel({ data, n, patch }: { data: Snapshot; n: Item; patch: (p: Partial<NoteInfo>) => void }) {
  const [q, query] = useState('')
  const list = useMemo(() => targets(data), [data])
  const options = list.filter(
    (o) => !related(n, o.ref) && o.name.toLowerCase().includes(q.trim().toLowerCase()),
  )
  const current = focusRefs(data).filter((ref) => !related(n, ref))
  return (
    <div className="linkPanel">
      {!!current.length && (
        <button className="small" onClick={() => patch({ refs: [...info(n).refs, ...current] })}>
          현재 집중 연결
        </button>
      )}
      <input
        type="search"
        placeholder="연결할 항목 찾기"
        aria-label="연결 검색"
        value={q}
        onChange={(e) => query(e.target.value)}
      />
      <select
        aria-label="관련 항목"
        value=""
        onChange={(e) => {
          const found = options.find((v) => v.ref.kind + v.ref.id === e.target.value)
          if (found) patch({ refs: [...info(n).refs, found.ref] })
          query('')
        }}
      >
        <option value="">항목을 선택해 연결</option>
        {['할 일', '일정', '활동·과목·교재', '집중 기록'].map((group) => {
          const selected = options.filter((o) => o.group === group)
          return (
            !!selected.length && (
              <optgroup label={group} key={group}>
                {selected.map(({ name, ref }) => (
                  <option value={ref.kind + ref.id} key={ref.id}>
                    {name}
                  </option>
                ))}
              </optgroup>
            )
          )
        })}
      </select>
    </div>
  )
}

function TaskPanel({ n, close }: { n: Item; close: () => void }) {
  const [value, set] = useState(info(n).sensitive ? '' : noteTitle(n))
  const [id] = useState(() => crypto.randomUUID())
  const [msg, fail] = useState('')
  const submit = async () => {
    if (!value.trim() || !(await editor.flush())) return
    const { data } = editor.get()
    const original = entry(data!, n.id)
    if (!original) return
    const error = await editor.update('note-task', {
      epoch: data!.epoch,
      id: n.id,
      revision: original.revision,
      title: value.trim(),
      task: id,
    })
    if (error) fail(error)
    else close()
  }
  return (
    <div className="linkPanel">
      <input
        aria-label="새 할 일 제목"
        placeholder="새 할 일 제목"
        value={value}
        maxLength={500}
        onChange={(e) => set(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.nativeEvent.isComposing && !e.repeat && e.keyCode !== 229) void submit()
        }}
      />
      <button className="button primary" disabled={!value.trim()} onClick={submit}>
        생성 및 연결
      </button>
      <button title="할 일 만들기 취소" onClick={close}>
        <X size={15} />
      </button>
      {msg && <small role="alert">{msg}</small>}
      {info(n).sensitive && <small>할 일 제목은 오늘 화면에 표시됩니다.</small>}
    </div>
  )
}

type Panel = 'links' | 'task' | 'privacy' | 'delete' | ''
export function Writer({
  back,
  close,
  mini = false,
}: {
  back?: () => void
  close?: () => void
  mini?: boolean
}) {
  const { data, note, stage, busy, locked } = useNotes()
  const [preview, render] = useState(false)
  const [tag, setTag] = useState('')
  const [panel, pick] = useState<Panel>('')
  const toggle = (p: Panel) => pick(p === panel ? '' : p)
  const n = note!,
    d = data!,
    meta = info(n)
  const links = refs(n).filter((r) => r.kind !== 'study' || !d.display.studyHidden)
  const [fold, setFold] = useState<{ id: string; open: boolean }>()
  const expanded = fold?.id === n.id ? fold.open : links.length <= 3
  const current = entry(d, n.id)
  const readonly = locked || busy
  const patch = (p: Partial<NoteInfo>) => editor.edit({ note: { ...meta, ...p } })
  const addTag = () => {
    const t = tag.trim().replace(/^#+/, '').trim()
    if (t && meta.tags.length < 50 && !meta.tags.some((v) => v.toLowerCase() === t.toLowerCase()))
      patch({ tags: [...meta.tags, t] })
    setTag('')
  }
  const done = async () => {
    if (!(await editor.flush())) return
    close?.()
  }
  const remove = async () => {
    if (!(await editor.flush())) return
    editor.edit({ deleted: true })
    if (await editor.flush()) {
      pick('')
      close?.()
      back?.()
    }
  }
  const status = (
    <span role="status" className={'status ' + stage}>
      {stage === 'saved' && <Check size={14} />}
      {statusLabels[stage]}
    </span>
  )
  const select = (id: string) => void editor.choose(id).then((ok) => ok && focusBody())
  const tools = (
    <div className="noteTools">
      <button
        title={n.pin ? '고정 해제' : '고정'}
        aria-pressed={n.pin}
        onClick={() => editor.edit({ pin: !n.pin })}
      >
        <Pin size={16} />
      </button>
      <button title="연결 관리" aria-pressed={panel === 'links'} onClick={() => toggle('links')}>
        <Link2 size={16} />
        연결
      </button>
      <button
        title="민감 및 공유 설정"
        aria-pressed={meta.sensitive || meta.excluded || panel === 'privacy'}
        onClick={() => toggle('privacy')}
      >
        <LockKeyhole size={16} />
        {meta.sensitive ? '민감' : '보호'}
      </button>
      <button
        title="할 일 만들기"
        disabled={!current && !(n.title.trim() || n.body.trim())}
        onClick={() => toggle('task')}
      >
        <ListPlus size={17} />할 일
      </button>
      <button
        title="미니 창 열기"
        onClick={async () => {
          if (await editor.flush()) await editor.openMini('memo')
        }}
      >
        <PictureInPicture2 size={17} />
      </button>
      <button title="메모 삭제" disabled={!current} onClick={() => toggle('delete')}>
        <Trash2 size={16} />
      </button>
    </div>
  )
  return (
    <section
      className={'noteWriter' + (mini ? ' memo' : '')}
      onKeyDown={(e) => {
        if (e.nativeEvent.isComposing || e.keyCode === 229) {
          if (e.key === 'Enter') e.preventDefault()
          return
        }
        if (!e.ctrlKey || e.repeat) return
        if (e.key.toLowerCase() === 's' || e.key === 'Enter') {
          e.preventDefault()
          void done()
        }
      }}
    >
      {mini ? (
        <header>
          <select
            aria-label="미니 메모 선택"
            value={current ? n.id : ''}
            onChange={(e) => select(e.target.value)}
          >
            <option value="">새 메모</option>
            {d.items.filter(notesOnly).map(({ value: i }) => (
              <option key={i.id} value={i.id}>
                {noteTitle(i)}
              </option>
            ))}
          </select>
          <button title="새 메모" onClick={() => select('')}>
            <Plus size={16} />
          </button>
          {status}
        </header>
      ) : (
        <>
          <div className="writerTop">
            {back && (
              <button
                className="listBack small"
                onClick={async () => {
                  if (await editor.flush()) back()
                }}
              >
                <ArrowLeft size={16} />
                목록
              </button>
            )}
            <div className="toggle">
              <button aria-pressed={!preview} onClick={() => render(false)}>
                편집
              </button>
              <button aria-pressed={preview} onClick={() => render(true)}>
                미리보기
              </button>
            </div>
            {tools}
          </div>
          {panel === 'privacy' && (
            <div className="privacyPanel">
              <label>
                <input
                  type="checkbox"
                  checked={meta.sensitive}
                  onChange={(e) =>
                    patch({ sensitive: e.target.checked, excluded: e.target.checked || meta.excluded })
                  }
                />
                민감한 메모
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={meta.excluded}
                  disabled={meta.sensitive}
                  onChange={(e) => patch({ excluded: e.target.checked })}
                />
                외부 공유 제외
              </label>
              <small>
                민감한 메모는 오늘·목록에서 내용을 숨기고 향후 외부 공유에서 제외합니다. 암호화되지 않으며
                개인 복구용 백업에는 포함됩니다.
              </small>
            </div>
          )}
          {panel === 'links' && <LinkPanel data={d} n={n} patch={patch} />}
          {panel === 'task' && <TaskPanel n={n} close={() => pick('')} />}
          {panel === 'delete' && (
            <div className="linkPanel">
              메모만 휴지통으로 옮길까요?
              <button className="button" onClick={() => pick('')}>
                취소
              </button>
              <button className="button primary" onClick={remove}>
                삭제
              </button>
            </div>
          )}
          <input
            className="noteTitle"
            aria-label="제목"
            value={n.title}
            maxLength={500}
            placeholder="제목 (선택)"
            readOnly={readonly || preview}
            onChange={(e) => editor.edit({ title: e.target.value })}
            onCompositionStart={() => editor.composition(true)}
            onCompositionEnd={() => editor.composition(false)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing && e.keyCode !== 229) focusBody()
            }}
          />
          <div className="chips">
            {meta.tags.map((t) => (
              <button
                key={t}
                className="tagChip"
                title={t + ' 태그 제거'}
                onClick={() => patch({ tags: meta.tags.filter((v) => v !== t) })}
              >
                #{t}
                <X size={12} />
              </button>
            ))}
            <input
              aria-label="태그 추가"
              placeholder="+ 태그 입력"
              value={tag}
              maxLength={48}
              onChange={(e) => setTag(e.target.value)}
              onBlur={addTag}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.nativeEvent.isComposing && e.keyCode !== 229) {
                  e.preventDefault()
                  addTag()
                }
              }}
            />
          </div>
          <div className="chips links">
            {!!links.length && (
              <button aria-expanded={expanded} onClick={() => setFold({ id: n.id, open: !expanded })}>
                연결 {links.length}개 · {expanded ? '접기' : '펼치기'}
              </button>
            )}
            {expanded &&
              links.map((r) => (
                <button
                  title={refName(d, r) + ' 연결 해제'}
                  key={r.kind + r.id}
                  onClick={() => {
                    if (r.kind === 'item' && r.id === n.link) editor.edit({ link: '' })
                    else patch({ refs: meta.refs.filter((v) => !isRef(v, r)) })
                  }}
                >
                  <Link2 size={13} />
                  {refName(d, r)}
                  <X size={12} />
                </button>
              ))}
          </div>
        </>
      )}
      {preview ? (
        <NotePreview body={n.body} locked={readonly} />
      ) : (
        <textarea
          aria-label={close && !mini ? '메모 본문' : '메모 내용'}
          spellCheck={false}
          maxLength={100000}
          readOnly={readonly}
          value={n.body}
          placeholder={mini ? '떠오른 생각을 적어 두세요.' : '여기서 바로 메모를 시작하세요.'}
          onCompositionStart={() => editor.composition(true)}
          onCompositionEnd={() => editor.composition(false)}
          onChange={(e) => editor.edit({ body: e.target.value })}
        />
      )}
      {mini && d.focus.session && (
        <small>
          {related(n, { kind: 'session', id: d.focus.session.record.id }) ? (
            '현재 집중에 연결됨'
          ) : (
            <button
              onClick={() => patch({ refs: [...meta.refs, ...focusRefs(d).filter((r) => !related(n, r))] })}
            >
              현재 집중 연결
            </button>
          )}
        </small>
      )}
      <Changes />
      {!mini && (
        <div className="writerFoot">
          {status}
          <small>{n.body.length.toLocaleString()}자</small>
          {meta.sensitive && <small>민감 · 공유 제외</small>}
          {close ? (
            <button className="button primary" onClick={done}>
              완료 <kbd>Ctrl Enter</kbd>
            </button>
          ) : (
            <button className="small" disabled={readonly || stage === 'saved'} onClick={done}>
              지금 저장 <kbd>Ctrl S</kbd>
            </button>
          )}
        </div>
      )}
    </section>
  )
}

export function QuickNote({ close }: { close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const { note } = useNotes()
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    el.querySelector('textarea')?.focus()
    return () => el.close()
  }, [])
  const exit = async () => {
    if (await editor.flush()) close()
  }
  return (
    <dialog
      className="quickNoteDialog"
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        void exit()
      }}
    >
      <header>
        <h2>
          <NotebookPen size={20} />
          빠른 메모
        </h2>
        <button title="닫기" onClick={exit}>
          <X size={18} />
        </button>
      </header>
      <Writer key={note!.id} close={close} />
    </dialog>
  )
}

export function MiniNotes({ close }: { close: () => void }) {
  const { note } = useNotes()
  useEffect(() => {
    focusBody()
  }, [])
  return <Writer mini key={note!.id} close={close} />
}
