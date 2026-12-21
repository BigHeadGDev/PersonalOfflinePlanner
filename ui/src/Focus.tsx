import { useSyncExternalStore } from 'react'
import { useState, useEffect, useRef, type ReactNode } from 'react'
import {
  Play,
  Pause,
  Square,
  SkipForward,
  Timer,
  PictureInPicture2,
  Settings2,
  X,
  Volume2,
  Check,
  Maximize2,
  Trash2,
  RotateCcw,
  ChevronLeft,
  ChevronRight,
  Plus,
  NotebookPen,
} from 'lucide-react'
import { MiniNotes, RelatedNotes } from './NoteWriter'
import { related } from './notes'
import { Hills } from './identity'
import { editor, type Snapshot } from './editor'
import { compare } from './metrics'
import { daily } from './intervals'
import { elapsed } from './time'
import { shift, type Item, type Catalog } from './plan'
import {
  actual,
  progress,
  minutes,
  duration,
  digits,
  manual,
  modes,
  phases,
  units,
  localStamp,
  onDate,
  total,
  today,
  counted,
  type Focus,
  type Log,
  type Options,
  suggestion,
  type Span,
} from './time'
import { StudyPicker, RangeFields } from './StudyFields'
import { linked, active, studyTime, rangeText, parseRanges } from './study'
import './focus.css'

type Props = { data: Snapshot }
const mini = new URLSearchParams(location.search).has('mini')
const present = () => window.dispatchEvent(new Event('pop-result'))
export async function control(action: string, fields: object = {}, base = editor.get().data!, quiet = false) {
  const error = await editor.update('focus', {
    epoch: base.epoch,
    revision: base.focus.revision,
    request: crypto.randomUUID(),
    command: { action, ...fields },
  })
  if (error && !quiet) editor.report(error)
  return error
}
export const startFocus = (target = '', studyId?: string) => control('start', { target, studyId })
const finish = async () => {
  if (!(await control('finish')) && mini) await editor.command('main')
}
function openResult() {
  if (mini) void editor.command('main')
  else present()
}
const limit = (o: Options) =>
  o.mode === 'watch' ? 0 : 60000 * (o.mode === 'pomodoro' ? o.minutes : o.countdown)
const isRest = (f: Focus) => ['rest', 'restPaused', 'ready'].includes(f.session?.phase || '')
// One render pulse per visible window. The host owns expiration and checkpoints.
const readers = new Set<() => void>()
let beat = 0
let ticks: number | undefined
function pulse() {
  beat++
  readers.forEach((notify) => notify())
}
function visibility() {
  clearInterval(ticks)
  if (readers.size && !document.hidden && !window.popHidden) {
    pulse()
    ticks = window.setInterval(pulse, 1000)
  }
}
const readTick = () => beat
function idleTime() {
  return () => {}
}
function subscribeTime(cb: () => void) {
  readers.add(cb)
  if (readers.size === 1) {
    document.addEventListener('visibilitychange', visibility)
    visibility()
  }
  return () => {
    readers.delete(cb)
    if (!readers.size) {
      clearInterval(ticks)
      document.removeEventListener('visibilitychange', visibility)
    }
  }
}
export function ClockFace({ focus: f, ring = false }: { focus: Focus; ring?: boolean }) {
  const s = f.session
  const active = s?.phase === 'running' || s?.phase === 'rest'
  useSyncExternalStore(active ? subscribeTime : idleTime, readTick)
  const elapsed = (s?.elapsed || 0) + (active ? Math.max(0, performance.now() - f.received) : 0)
  const max = s ? s.limit : limit(f.options)
  const text = digits(max ? Math.ceil(Math.max(0, max - elapsed) / 1000) * 1000 : elapsed)
  if (!ring) return <strong className="clockDigits">{text}</strong>
  return (
    <div className="dial">
      <svg viewBox="0 0 200 200" aria-hidden>
        <circle cx="100" cy="100" r="96" pathLength="100" />
        <circle
          cx="100"
          cy="100"
          r="96"
          pathLength="100"
          strokeDasharray={(max ? Math.min(100, (elapsed / max) * 100) : 0) + ' 100'}
        />
      </svg>
      <Timer size={24} />
      <strong className={'clockDigits ' + (text.length > 6 ? 'hours' : '')}>{text}</strong>
      <span>{modeLabel(f)}</span>
    </div>
  )
}
function modeLabel(f: Focus) {
  const s = f.session
  const n = s?.number ?? 1
  if (f.options.mode === 'watch' && !s?.record.studyCredit) return '스톱워치'
  if (f.options.mode !== 'pomodoro') return modes[f.options.mode]
  if (isRest(f) && s?.phase !== 'ready')
    return (n % f.options.every ? '짧은 휴식' : '긴 휴식') + ' · ' + n + '세트'
  return '뽀모도로 · ' + (s?.phase === 'ready' ? n + 1 : n) + '세트'
}
const phaseName = (f: Focus) =>
  f.session
    ? f.session.phase === 'running' && f.options.mode === 'countdown'
      ? '카운트다운 중'
      : phases[f.session.phase]
    : '시작 전'
export function useFocusKeys(data: Snapshot, target = '', enabled = true, studyId?: string) {
  useEffect(() => {
    if (!enabled) return
    const key = (e: KeyboardEvent) => {
      if (
        e.isComposing ||
        e.keyCode === 229 ||
        e.repeat ||
        e.altKey ||
        e.ctrlKey ||
        e.metaKey ||
        document.querySelector('dialog[open]') ||
        (e.target as HTMLElement).matches('input,textarea,select,[contenteditable]')
      )
        return
      const p = data.focus.session?.phase
      const k = e.key.toLowerCase()
      if (k === 'f' && !p) {
        e.preventDefault()
        void startFocus(target, studyId)
      } else if (k === 'p' && p && ['running', 'rest', 'paused', 'restPaused'].includes(p)) {
        e.preventDefault()
        void control(p === 'running' || p === 'rest' ? 'pause' : 'resume')
      } else if (k === 'e' && p && (p === 'running' || p === 'paused')) {
        e.preventDefault()
        void finish()
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [data.focus, target, enabled, studyId])
}
function Controls({ data, target = '', studyId }: Props & { target?: string; studyId?: string }) {
  const s = data.focus.session
  const p = s?.phase
  const paused = p === 'paused' || p === 'restPaused'
  const rest = isRest(data.focus)
  if (!s)
    return (
      <button className="button primary" onClick={() => startFocus(target, studyId)}>
        <Play size={16} fill="currentColor" />
        {target ? '집중 시작' : '바로 집중'}
      </button>
    )
  if (p === 'finish' || p === 'recovery')
    return (
      <button className="button primary" onClick={openResult}>
        {p === 'finish' ? '결과 입력' : '복구 확인'}
      </button>
    )
  return (
    <div className="controls">
      {p === 'ready' ? (
        <button className="button primary" onClick={() => control('next')}>
          <Play size={15} />
          다음 집중
        </button>
      ) : (
        <button className="button primary" onClick={() => control(paused ? 'resume' : 'pause')}>
          {paused ? <Play size={15} /> : <Pause size={15} fill="currentColor" />}
          {paused ? '재개' : '일시정지'}
        </button>
      )}
      {rest && p !== 'ready' && (
        <button className="button" title="휴식 건너뛰기" onClick={() => control('skip')}>
          <SkipForward size={15} />
          건너뛰기
        </button>
      )}
      <button className="button" onClick={() => (rest ? control('discard') : finish())}>
        <Square size={13} fill="currentColor" />
        {rest ? '종료' : '마치기'}
      </button>
    </div>
  )
}
export function QuickTimer({ data, open }: Props & { open: () => void }) {
  const f = data.focus,
    s = f.session
  return (
    <section className="scenery quickTimer">
      <Hills />
      <header>
        <button onClick={open}>
          <Timer size={17} />
          {s ? phaseName(f) : '집중 타이머'}
        </button>
        <button title="미니 창 열기" onClick={() => editor.openMini('timer')}>
          <PictureInPicture2 size={19} />
        </button>
      </header>
      <button className="quickClock" onClick={open}>
        <ClockFace focus={f} />
      </button>
      {s && (
        <b title={s.record.title}>
          {s.record.title} · {modeLabel(f)}
        </b>
      )}
      <Controls data={data} />
    </section>
  )
}
export function MiniFocus({ data, environment }: Props & { environment: string }) {
  const f = data.focus,
    s = f.session
  const [note, show] = useState(() => {
    try {
      const intent = localStorage.getItem('pop-mini-view')
      return intent ? intent === 'memo' : !s
    } catch {
      return !s
    }
  })
  const previous = useRef(s?.record.id)
  const switchView = async (want: boolean, fromMain = false) => {
    if (!(await editor.flush())) return
    if (want) {
      let id = ''
      if (fromMain)
        try {
          id = localStorage.getItem('pop-mini-note') || ''
        } catch {}
      if (id) {
        await editor.refresh()
        if (!(await editor.choose(id, true))) return
      } else if (s && !related(editor.get().note!, { kind: 'session', id: s.record.id })) {
        if (!(await editor.choose())) return
      }
    }
    show(want)
  }
  useEffect(() => {
    if (note) void switchView(true, true)
  }, [])
  useEffect(() => {
    const view = (e: StorageEvent) => {
      if (e.key === 'pop-mini-view' && e.newValue) void switchView(e.newValue === 'memo', true)
    }
    window.addEventListener('storage', view)
    return () => window.removeEventListener('storage', view)
  }, [data])
  useEffect(() => {
    if (s && s.record.id !== previous.current) void switchView(false)
    previous.current = s?.record.id
  }, [s?.record.id])
  useEffect(() => {
    const quick = (e: KeyboardEvent) => {
      if (
        !note &&
        e.key.toLowerCase() === 'm' &&
        !e.ctrlKey &&
        !e.altKey &&
        !e.metaKey &&
        !e.isComposing &&
        !e.repeat
      ) {
        e.preventDefault()
        void switchView(true)
      }
    }
    window.addEventListener('keydown', quick)
    return () => window.removeEventListener('keydown', quick)
  })
  useFocusKeys(data)
  return (
    <>
      <header className="miniTitle">
        <b title={s?.record.title}>POP · {s?.record.title || environment || '집중'}</b>
        <div className="row">
          <button
            className="icon"
            title={note ? '타이머 보기' : '메모 보기'}
            onClick={() => switchView(!note)}
          >
            {note ? <Timer /> : <NotebookPen />}
          </button>
          <button className="icon" title="메인 창 복귀" onClick={() => editor.command('main')}>
            <Maximize2 />
          </button>
        </div>
      </header>
      {note ? (
        <MiniNotes close={() => show(false)} />
      ) : (
        <section className="miniClock">
          <small>
            {phaseName(f)} · {modeLabel(f)}
          </small>
          <ClockFace focus={f} />
          <Controls data={data} />
        </section>
      )}
    </>
  )
}
export function Progress({ data, item }: Props & { item: Item }) {
  if (!item.goal) return null
  const p = progress(data.records, item)
  return (
    <span className="quantity">
      {p.amount}/{item.goal}
      {item.unit} · {p.percent}% · 남은 {p.remaining}
      {item.unit}
      {p.next && ' · 다음 ' + p.next}
    </span>
  )
}
export function Unit({ value, set }: { value: string; set: (v: string) => void }) {
  const [custom, choose] = useState(!!value && !units.includes(value))
  return (
    <label>
      단위
      <select
        aria-label="단위"
        value={custom ? 'custom' : value}
        onChange={(e) => {
          const v = e.target.value
          choose(v === 'custom')
          set(v === 'custom' ? '' : v)
        }}
      >
        <option value="">선택 안 함</option>
        {units.map((u) => (
          <option key={u}>{u}</option>
        ))}
        <option value="custom">직접 입력</option>
      </select>
      {custom && (
        <input
          placeholder="예: 세트"
          aria-label="사용자 지정 단위"
          maxLength={24}
          value={value}
          onChange={(e) => set(e.target.value)}
        />
      )}
    </label>
  )
}
export function Modal({ children, close, label }: { children: ReactNode; close: () => void; label: string }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = ref.current!
    editor.focusDraft = true
    node.showModal()
    node.querySelector<HTMLInputElement>('[data-first]')?.focus()
    return () => {
      node.close()
      editor.focusDraft = false
    }
  }, [])
  return (
    <dialog
      className="focusDialog"
      aria-label={label}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        if (!editor.get().busy) close()
      }}
    >
      <header>
        <h2>{label}</h2>
        <button title="닫기" onClick={close}>
          <X size={18} />
        </button>
      </header>
      {children}
    </dialog>
  )
}
function TimerOptions({ data, close }: Props & { close: () => void }) {
  const [base] = useState(data)
  const [o, set] = useState(data.focus.options)
  const [error, fail] = useState('')
  const change = (args: Partial<Options>) => set({ ...o, ...args })
  const field = (key: 'minutes' | 'short' | 'every' | 'long' | 'countdown', label: string, max: number) => (
    <label>
      {label}
      <input
        type="number"
        min={1}
        max={max}
        value={o[key] || ''}
        onChange={(e) => change({ [key]: Number(e.target.value) })}
      />
    </label>
  )
  return (
    <Modal label="타이머 설정" close={close}>
      <fieldset disabled={!!data.focus.session}>
        <div className="fields">
          {field('minutes', '집중 (분)', 720)}
          {field('short', '짧은 휴식 (분)', 180)}
          {field('long', '긴 휴식 (분)', 240)}
          {field('every', '긴 휴식 주기 (세트)', 20)}
          {field('countdown', '카운트다운 (분)', 1440)}
        </div>
        <label className="tick">
          <input type="checkbox" checked={o.auto} onChange={(e) => change({ auto: e.target.checked })} />
          휴식이 끝나면 다음 집중 자동 시작
        </label>
      </fieldset>
      {!!data.focus.session && <small>집중을 종료한 뒤 시간 설정을 바꿀 수 있습니다.</small>}
      <div className="soundRow">
        <label className="tick">
          <input type="checkbox" checked={o.muted} onChange={(e) => change({ muted: e.target.checked })} />
          무음
        </label>
        <input
          aria-label="알림 음량"
          type="range"
          disabled={o.muted}
          min={0}
          max={100}
          value={o.volume}
          onChange={(e) => change({ volume: Number(e.target.value) })}
        />
        {o.volume}%
        <button className="button" disabled={o.muted || !o.volume} onClick={() => editor.sound(o.volume)}>
          <Volume2 size={16} />
          미리 듣기
        </button>
      </div>
      <small>앱 단축키　F 시작　P 정지·재개　E 마치기　M 메모</small>
      {error && (
        <p role="alert" className="warning">
          {error}
        </p>
      )}
      <footer>
        <button className="button" onClick={close}>
          취소
        </button>
        <button
          className="button primary"
          onClick={async () => {
            const e = await control('options', { options: o }, base, true)
            if (e) fail('설정 범위와 다른 창의 변경을 확인하세요.')
            else close()
          }}
        >
          설정 저장
        </button>
      </footer>
    </Modal>
  )
}
export function Studio({ data, db, memo }: Props & { db: Catalog; memo: () => void }) {
  const f = data.focus,
    s = f.session,
    o = f.options
  const [target, pick] = useState('')
  const [options, configure] = useState(false)
  const [selected, select] = useState<string>()
  const targetItem = db.byId.get(target)?.value
  const id = linked(targetItem, targetItem && db.parent(targetItem))
  const studyId = selected ?? (active(data.study, id) ? id : '')
  useFocusKeys(data, target, true, studyId)
  const items = [...db.tasks, ...db.events].filter((i) => db.source(i).status === 'open')
  const task = db.byId.get(s?.record.task || target)?.value
  const change = (patch: Partial<Options>) => control('options', { options: { ...o, ...patch } })
  return (
    <section className="studio">
      <div className="timerMode">
        {(['pomodoro', 'watch', 'countdown'] as const).map((mode) => (
          <button key={mode} disabled={!!s} aria-pressed={mode === o.mode} onClick={() => change({ mode })}>
            {mode === 'watch' && data.display.studyHidden ? '스톱워치' : modes[mode]}
          </button>
        ))}
        <button title="타이머 설정" onClick={() => configure(true)}>
          <Settings2 size={18} />
        </button>
      </div>
      {o.mode === 'pomodoro' && !s && (
        <div className="presets">
          {[
            [25, 5],
            [50, 10],
            [90, 20],
          ].map(([minutes, short]) => (
            <button
              key={minutes}
              aria-pressed={minutes === o.minutes && short === o.short}
              onClick={() => change({ minutes, short })}
            >
              {minutes} / {short}
            </button>
          ))}
          <button onClick={() => configure(true)}>직접 설정</button>
        </div>
      )}
      {s ? (
        <h2>{s.record.title}</h2>
      ) : (
        <select
          aria-label="집중할 작업"
          value={target}
          onChange={(e) => {
            pick(e.target.value)
            select(undefined)
          }}
        >
          <option value="">계획 없이 바로 집중</option>
          {items.map((i) => (
            <option key={i.id} value={i.id}>
              {i.kind === 'task' ? '할 일' : i.start.replace('T', ' ')} · {db.label(i)}
            </option>
          ))}
        </select>
      )}
      {!data.display.studyHidden &&
        o.mode !== 'countdown' &&
        (!s ? (
          <StudyPicker data={data} id={studyId} set={select} />
        ) : (
          s.record.studyName && <small>{s.record.studyName}</small>
        ))}
      {task && <Progress data={data} item={task} />}
      <span>
        {phaseName(f)}
        {o.mode === 'countdown' ? ' · 집중 집계 제외' : ''}
      </span>
      <ClockFace focus={f} ring />
      <Controls data={data} target={target} studyId={studyId} />
      <div className="row">
        <button className="small" onClick={memo}>
          <NotebookPen size={16} />
          메모 쓰기
        </button>
        <button className="small" onClick={() => editor.openMini('timer')}>
          <PictureInPicture2 size={16} />
          미니 창
        </button>
      </div>
      <small>
        오늘 집중 {elapsed(actual(data.records, today()), data.display.timeFormat)}
        {!data.display.studyHidden &&
          ' · 순공 ' + elapsed(studyTime(data.records, today()), data.display.timeFormat)}
        　·　
        {!s ? 'F 시작' : 'P 정지·재개　 E 마치기'}
      </small>
      {options && <TimerOptions data={data} close={() => configure(false)} />}
    </section>
  )
}

export function RecordDialog({
  data,
  db,
  initial,
  close,
  session = false,
}: Props & { db: Catalog; initial: Log; close: () => void; session?: boolean }) {
  const [base] = useState(data)
  const [r, set] = useState(() => ({
    ...initial,
    spans: initial.spans.some((i) => i.ms) ? initial.spans.filter((i) => i.ms) : initial.spans,
  }))
  const [error, fail] = useState('')
  const [confirm, ask] = useState(false)
  const [editing, times] = useState(!session)
  const change = (patch: Partial<Log>) => {
    set({ ...r, ...patch })
    fail('')
  }
  const s = base.focus.session
  const recovery = session && s?.phase === 'recovery'
  const existing = base.records.some((v) => v.id === r.id)
  const task = db.byId.get(r.task)?.value
  const hasQty = r.mode !== 'countdown'
  const [ranges, setRanges] = useState(() => rangeText(initial.ranges))
  const node = base.study.entries[r.studyId]
  const book = node?.kind === 'book' ? node : undefined
  const showStudy = hasQty && !base.display.studyHidden
  const selectStudy = (studyId: string) => {
    if (studyId === r.studyId) return
    const unit = base.study.entries[studyId]?.unit
    const sameUnit = !!book && unit === book.unit
    if (!sameUnit) setRanges('')
    change({
      studyId,
      ...(!sameUnit ? { ranges: [], review: false, position: 0, resumeAt: 0 } : {}),
      unit: unit || r.unit || task?.unit || '',
      quantity: unit && unit !== r.unit ? 0 : r.quantity,
    })
  }
  const planned = task?.goal && task.unit === r.unit ? task.goal : 0
  const previous = task ? progress(base.records, { ...task, unit: r.unit }, r.id).amount : 0
  const amount = previous + r.quantity
  const left = Math.max(0, planned - amount)
  const suggest = r.quantity ? suggestion(amount, planned, r.unit) : ''
  const [customNext, override] = useState(!r.nextAuto && !!r.next)
  const next = customNext ? r.next : suggest
  const op = async (action: string, rest = false) => {
    const record = {
      ...r,
      title: r.title.trim(),
      next,
      nextAuto: !customNext && !!r.quantity && !!planned,
      unit: r.unit.trim(),
    }
    if (['save', 'edit'].includes(action)) {
      if (
        book &&
        (!parseRanges(ranges, book.size) ||
          !Number.isInteger(r.position) ||
          !Number.isInteger(r.resumeAt) ||
          r.position < 0 ||
          r.resumeAt < 0 ||
          Math.max(r.position, r.resumeAt) > (book.size || 99999999))
      )
        return fail('학습 범위와 위치를 확인하세요.')
      if (!record.title) return fail('제목을 입력하세요.')
      if (!r.spans.length || r.spans.some((i) => !(i.ms > 0)))
        return fail('종료 시각을 시작 이후로 설정하세요.')
      if (!Number.isInteger(r.quantity) || r.quantity < 0 || r.quantity > 99999999)
        return fail('수행량을 0 이상의 정수로 입력하세요.')
      if (r.quantity && !record.unit) return fail('수행량의 단위를 선택하세요.')
    }
    const msg = await control(
      action,
      ['save', 'edit', 'delete'].includes(action) ? { record, rest } : {},
      base,
      true,
    )
    if (msg) fail(msg)
    else close()
  }
  const timeField = (span: Span, index: number, end: boolean) => {
    const label = (end ? '종료' : '시작') + ' ' + (index + 1)
    return (
      <label>
        {label}
        <input
          type="datetime-local"
          step="1"
          value={localStamp(span, end)}
          onChange={(e) => {
            const value = Date.parse(e.target.value + 'Z') - span.offset * 60000
            if (!Number.isFinite(value)) return
            const changed = end
              ? { ...span, ms: value - span.start }
              : { ...span, start: value, ms: span.start + span.ms - value }
            change({ spans: r.spans.map((v, i) => (i === index ? changed : v)) })
          }}
        />
      </label>
    )
  }
  const title = recovery
    ? '중단된 집중 복구'
    : session
      ? '집중 마치기'
      : existing
        ? '기록 수정'
        : '수동 기록 추가'
  return (
    <Modal label={title} close={close}>
      {recovery && (
        <div className="notice bad">
          {s?.reason} · 마지막으로 확인된 구간만 남겼습니다. 확인되지 않은 시간은 제외했습니다.
        </div>
      )}
      <div className="resultSummary">
        <div>
          <small>
            {r.mode === 'watch' && !r.studyCredit ? '스톱워치' : modes[r.mode]}
            {!hasQty && ' · 집중 제외'} · {r.spans.length}개 구간
          </small>
          <h3>{r.title || '새 기록'}</h3>
        </div>
        <strong>{digits(Math.max(0, total(r.spans)))}</strong>
      </div>
      {r.restMs > 0 && <small>휴식 {duration(r.restMs)} 제외</small>}
      {r.pauses.length > 0 && <small>일시정지 {duration(total(r.pauses))} 제외</small>}
      <div className="fields">
        <label>
          기록 제목
          <input maxLength={500} value={r.title} onChange={(e) => change({ title: e.target.value })} />
        </label>
        <label>
          연결한 할 일
          <select
            aria-label="연결한 할 일"
            value={r.task}
            onChange={(e) => {
              const i = db.byId.get(e.target.value)?.value
              change({
                task: e.target.value,
                ...(!r.studyId && showStudy && !existing && i?.studyId && active(base.study, i.studyId)
                  ? { studyId: i.studyId, unit: base.study.entries[i.studyId].unit || i.unit }
                  : { unit: book?.unit || i?.unit || r.unit }),
                block: '',
                title: i?.title || r.title,
                category: i?.category || r.category,
              })
            }}
          >
            <option value="">연결 없음</option>
            {task?.deleted && <option value={task.id}>휴지통 · {task.title}</option>}
            {db.tasks.map((i) => (
              <option value={i.id} key={i.id}>
                {i.title}
                {i.start && ' · ' + i.start.slice(0, 10)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {showStudy && <StudyPicker data={base} id={r.studyId} set={selectStudy} />}
      {showStudy && existing && r.studyId === initial.studyId && !!initial.studyName && (
        <small>기록 당시 · {initial.studyName}</small>
      )}
      {showStudy && initial.studyId !== r.studyId && !!initial.ranges.length && !r.ranges.length && (
        <small role="alert">
          다른 단위나 분류로 옮기면 이전 교재의 범위와 위치가 지워집니다. 원본을 유지하려면 취소하세요.
        </small>
      )}
      {showStudy && book && (
        <RangeFields
          book={book}
          r={r}
          logs={base.records}
          text={ranges}
          setText={setRanges}
          change={change}
        />
      )}
      {hasQty && (
        <>
          <div className="fields">
            <label>
              이번 수행량
              <input
                data-first
                aria-label="이번 수행량"
                type="number"
                value={r.quantity || ''}
                placeholder="선택 사항"
                min={0}
                max={99999999}
                onChange={(e) => change({ quantity: Number(e.target.value) })}
              />
            </label>
            {book ? (
              <label>
                단위
                <input value={r.unit} readOnly />
              </label>
            ) : (
              <Unit key={r.task} value={r.unit} set={(unit) => change({ unit })} />
            )}
          </div>
          {!!task?.goal && r.unit !== task.unit && (
            <small>할 일의 단위({task.unit})와 달라 할 일 분량에는 더하지 않습니다.</small>
          )}
          {planned > 0 && (
            <div className="resultProgress">
              <header>
                <b>
                  {amount}/{planned}
                  {r.unit} · {Math.floor((amount / planned) * 100)}%
                </b>
                <span>
                  남은 {left}
                  {r.unit}
                </span>
              </header>
              <progress value={amount} max={planned} />
              <small>{left ? '진행 중' : '목표 도달'} · 할 일 완료는 별도로 표시합니다.</small>
            </div>
          )}
        </>
      )}
      <div className="fields">
        <label>
          한 줄 메모
          <input
            maxLength={1000}
            value={r.memo}
            placeholder="이번에 한 일"
            onChange={(e) => change({ memo: e.target.value })}
          />
        </label>
        <label>
          다음 시작점
          <input
            maxLength={500}
            value={next}
            placeholder="이어서 할 내용"
            onChange={(e) => {
              override(true)
              change({ next: e.target.value })
            }}
          />
        </label>
      </div>
      <details open={editing} onToggle={(e) => times(e.currentTarget.open)}>
        <summary>시간 구간과 분류 편집</summary>
        {r.spans.map((span, i) => (
          <div className="fields timeFields" key={i}>
            {timeField(span, i, false)}
            {timeField(span, i, true)}
          </div>
        ))}
        <label>
          활동 분류
          <input value={r.category} maxLength={60} onChange={(e) => change({ category: e.target.value })} />
        </label>
      </details>
      {error && (
        <p role="alert" className="warning">
          {error}
        </p>
      )}
      {confirm ? (
        <footer>
          <b>{session ? '이 집중을 폐기할까요?' : '이 기록을 삭제할까요?'}</b>
          <button className="button" onClick={() => ask(false)}>
            취소
          </button>
          <button className="button warning" onClick={() => op(session ? 'discard' : 'delete')}>
            확인
          </button>
        </footer>
      ) : (
        <footer>
          {(session || existing) && (
            <button className="small warning" onClick={() => ask(true)}>
              <Trash2 size={15} />
              {session ? '폐기' : '삭제'}
            </button>
          )}
          {session && s && (!s.limit || s.elapsed < s.limit) && (
            <button className="button" onClick={() => op('resume')}>
              이어서 시작
            </button>
          )}
          {!session && (
            <button className="button" onClick={close}>
              취소
            </button>
          )}
          <button
            className={'button ' + (!session || r.mode !== 'pomodoro' ? 'primary' : '')}
            onClick={() => op(session ? 'save' : 'edit')}
          >
            기록 저장
          </button>
          {session && r.mode === 'pomodoro' && (
            <button className="button primary" onClick={() => op('save', true)}>
              저장 후 휴식
            </button>
          )}
        </footer>
      )}
    </Modal>
  )
}
export function Result({ data, db }: Props & { db: Catalog }) {
  const s = data.focus.session
  const [dismissed, hide] = useState('')
  const key = data.epoch + '-' + s?.record.id + '-' + s?.phase + '-' + data.focus.revision
  useEffect(() => {
    const open = () => hide('')
    window.addEventListener('pop-result', open)
    return () => window.removeEventListener('pop-result', open)
  }, [])
  if (!s || !['finish', 'recovery'].includes(s.phase) || dismissed === key) return null
  return <RecordDialog key={key} data={data} db={db} initial={s.record} close={() => hide(key)} session />
}
export function Records({
  data,
  db,
  day,
  move,
}: Props & { db: Catalog; day: string; move: (d: string) => void }) {
  const [record, edit] = useState<Log>()
  const [deleted, trash] = useState(false)
  const logs = data.records
    .filter((r) => (deleted ? r.deleted : !r.deleted && onDate(r, day) > 0))
    .sort((a, b) => b.spans[0].start - a.spans[0].start)
  const saved = actual(data.records, day)
  const { plan } = compare(db, data.history, data.records, [day])
  const fmt = (ms: number) => elapsed(ms, data.display.timeFormat)
  const disabled = !!data.focus.session
  return (
    <section className="records">
      <header>
        <div className="row">
          <button title="전날" onClick={() => move(shift(day, -1))}>
            <ChevronLeft size={16} />
          </button>
          <input
            type="date"
            aria-label="기록 날짜"
            value={day}
            onChange={(e) => e.target.value && move(e.target.value)}
          />
          <button title="다음 날" onClick={() => move(shift(day, 1))}>
            <ChevronRight size={16} />
          </button>
          <button className="small" onClick={() => move(today())}>
            오늘
          </button>
        </div>
        <div className="row">
          <button className="small" onClick={() => trash(!deleted)}>
            {deleted ? '기록으로 돌아가기' : '삭제한 기록'}
          </button>
          <button className="button primary" disabled={disabled} onClick={() => edit(manual(day))}>
            <Plus size={16} />
            수동 기록 추가
          </button>
        </div>
      </header>
      <div className="compare">
        {(
          [
            ['계획 시간', plan],
            ['실제 집중', saved],
            ...(!data.display.studyHidden ? [['순공', studyTime(data.records, day)] as const] : []),
          ] as const
        ).map(([label, value]) => (
          <div key={label}>
            <span>{label}</span>
            <progress max={Math.max(plan, saved, 1)} value={value} />
            <b>{fmt(value)}</b>
          </div>
        ))}
        <small>
          조정 후 집중 계획과 저장한 집중 구간을 비교합니다. 일시정지·휴식·일반 카운트다운은 제외합니다.
        </small>
      </div>
      {disabled && <div className="notice">현재 세션을 종료한 후 기록을 추가하거나 수정할 수 있습니다.</div>}
      <h2>
        {deleted ? '삭제한 기록 · 전체 날짜' : '실제 기록'} <small>{logs.length}건</small>
      </h2>
      {!logs.length && <p className="nothing">표시할 기록이 없습니다.</p>}
      {logs.map((r) => {
        const t = db.byId.get(r.task)?.value
        const b = db.byId.get(r.block)?.value
        const a = localStamp(r.spans[0]),
          z = localStamp(r.spans.at(-1)!, true)
        return (
          <article key={r.id}>
            <div>
              <b>
                {a.slice(11, 16)} – {z.slice(11, 16)}
              </b>
              <small>
                {a.slice(0, 10) !== z.slice(0, 10)
                  ? '자정 통과 · 원본 ' + duration(total(r.spans))
                  : deleted
                    ? a.slice(0, 10)
                    : r.mode === 'watch' && !r.studyCredit
                      ? '스톱워치'
                      : modes[r.mode]}
              </small>
            </div>
            <div>
              <b>{r.title}</b>
              <small>
                {[
                  !data.display.studyHidden && r.studyName,
                  !data.display.studyHidden && r.review && '복습',
                  !data.display.studyHidden && r.ranges.length > 0 && rangeText(r.ranges) + r.unit,
                  r.category,
                  b && !b.allDay && '연결 계획 ' + b.start.slice(11) + ' – ' + b.end.slice(11),
                  r.quantity > 0 && '이번 ' + r.quantity + r.unit,
                  !counted(r) && !r.deleted && '집중 제외',
                ]
                  .filter(Boolean)
                  .join(' · ') || '시간표 외 기록'}
              </small>
              {r.memo && <small>{r.memo}</small>}
              <RelatedNotes data={data} kind="session" id={r.id} />
              {t?.goal ? <Progress data={data} item={t} /> : r.next && <small>다음 {r.next}</small>}
            </div>
            <b>
              {fmt(
                deleted
                  ? total(r.spans)
                  : counted(r)
                    ? (daily(data.records, day)?.byRecord.get(r.id) ?? 0)
                    : onDate(r, day),
              )}
            </b>
            <button
              className="button"
              disabled={disabled}
              onClick={() => (deleted ? control('restore', { record: r }) : edit(r))}
            >
              {deleted ? (
                <>
                  <RotateCcw size={15} />
                  복구
                </>
              ) : (
                '수정'
              )}
            </button>
          </article>
        )
      })}
      {record && <RecordDialog data={data} db={db} initial={record} close={() => edit(undefined)} />}
    </section>
  )
}
