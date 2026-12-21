import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent as ReactPointer } from 'react'
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Copy,
  GripVertical,
  History,
  LockKeyhole,
  Minus,
  Plus,
  Repeat2,
  SlidersHorizontal,
  Undo2,
  X,
  ArrowRight,
  MoveRight,
} from 'lucide-react'
import { editor, type Snapshot } from './editor'
import {
  blank,
  clock,
  dateKey,
  local,
  shift,
  pad,
  onDay,
  plus,
  planned,
  exceeds,
  monday,
  lengthOf,
  type Item,
  type Catalog,
  type Entry,
  type Display,
  type Preview,
} from './plan'
import { minutes, duration, actual } from './time'
import './timetable.css'

type Props = {
  data: Snapshot
  db: Catalog
  day: string
  now: Date
  daily: boolean
  busy: boolean
  setDaily: (v: boolean) => void
  move: (d: string) => void
  show: (e: Entry, seed?: Item) => void
  setDisplay: (d: Partial<Display>) => Promise<void>
}
const labels = Array.from('월화수목금토일')
const minuteOf = (s: string) => Number(s.slice(11, 13)) * 60 + Number(s.slice(14, 16))
const at = (day: string, m: number) => plus(day + 'T00:00', m)
const short = (d: string) => Number(d.slice(5, 7)) + '월 ' + Number(d.slice(8, 10)) + '일'
const spanText = (s: string, e: string) =>
  s.slice(11) + ' – ' + (e.slice(0, 10) !== s.slice(0, 10) ? '익일 ' : '') + e.slice(11)
const stamp = (s: string) => s.slice(5).replace('T', ' ')
const within = (n: number, min: number, max: number) => Math.max(min, Math.min(max, n))

// Partition each connected overlap group into reusable columns. Touching edges do not overlap.
function layout(events: Item[], day: string, from: number, to: number) {
  const segments = events
    .filter((i) => !i.allDay && onDay(i, day))
    .map((i) => ({
      item: i,
      a: Math.max(from, i.start.slice(0, 10) < day ? 0 : minuteOf(i.start)),
      b: Math.min(to, i.end.slice(0, 10) > day ? 1440 : minuteOf(i.end)),
      lane: 0,
      width: 1,
    }))
    .filter((v) => v.a < v.b)
    .sort((x, y) => x.a - y.a || y.b - x.b)
  let group = 0,
    end = 0,
    free: number[] = []
  function finish(n: number) {
    for (let j = group; j < n; j++) segments[j].width = free.length
  }
  segments.forEach((v, n) => {
    if (v.a >= end) {
      finish(n)
      group = n
      free = []
    }
    const index = free.findIndex((t) => t <= v.a)
    v.lane = index < 0 ? free.length : index
    free[v.lane] = v.b
    end = Math.max(end, v.b)
  })
  finish(segments.length)
  return segments
}
type Gesture = {
  x: number
  y: number
  kind: 'new' | 'move' | 'resize' | 'task' | 'parked'
  item?: Item
  revision?: number
  epoch: string
  day: string
  origin: number
  offset: number
  minutes: number
  active: boolean
  pointer: number
}
type Hint = { day: string; start: string; end: string; title: string; warning: string }
type Panel = 'push' | 'copy' | 'undo' | 'history' | 'range'
export function Timetable(props: Props) {
  const { data, db, day, daily, move, show, setDaily, now, busy, setDisplay } = props
  const { events, tasks, byId, label, source, parent } = db
  const { hourHeight: h, firstHour, lastHour, trayHidden } = data.display
  const today = dateKey(now),
    week = monday(day)
  const days = daily ? [day] : Array.from({ length: 7 }, (_, n) => shift(week, n))
  const from = firstHour * 60,
    to = lastHour * 60
  const height = (lastHour - firstHour) * h
  const [tip, tooltip] = useState<{ text: string; left: number; top: number }>()
  const [panel, open] = useState<Panel>()
  const [hint, paint] = useState<Hint>()
  const scroll = useRef<HTMLDivElement>(null)
  const board = useRef<HTMLDivElement>(null)
  const gesture = useRef<Gesture | undefined>(undefined)
  const [jump, jumpToNow] = useState(false)
  const visible = events.filter((i) => days.some((d) => onDay(i, d)))
  const timed = visible.filter((i) => !i.allDay)
  const lanes = days.map((d) => layout(timed, d, from, to))
  const outside = timed.filter((i) => !lanes.some((a) => a.some((v) => v.item.id === i.id)))
  const allDay = visible.filter((i) => i.allDay)
  const parked = data.items
    .map((e) => e.value)
    .filter((i) => i.parked && !i.deleted && source(i).status === 'open')
  // A parked block already has a draggable chip. Offer only the unallocated remainder separately.
  const allocations = [...events, ...parked]
  const unused = tasks
    .filter((i) => i.status === 'open' && (!data.occurrences[i.id] || days.includes(i.start.slice(0, 10))))
    .map((i) => ({ i, used: planned(allocations, i.id) }))
    .filter(({ i, used }) => (i.estimate ? used < i.estimate : used === 0))
  const periodStart = days[0] + 'T00:00'
  const periodEnd = shift(days[days.length - 1], 1) + 'T00:00'
  const totals = timed.reduce(
    (sum, i) =>
      sum +
      lengthOf({
        ...i,
        start: i.start < periodStart ? periodStart : i.start,
        end: i.end > periodEnd ? periodEnd : i.end,
      }),
    0,
  )
  function jumpNow() {
    const hr = now.getHours()
    if (hr < firstHour || hr >= lastHour)
      void setDisplay({ firstHour: Math.min(firstHour, hr), lastHour: Math.max(lastHour, hr + 1) })
    move(today)
    jumpToNow(true)
  }
  useLayoutEffect(() => {
    if (!scroll.current || !board.current) return
    const target = scroll.current
    const col = board.current.querySelector<HTMLElement>('[data-date="' + day + '"]')
    if (col) {
      const left = col.getBoundingClientRect().left - target.getBoundingClientRect().left + target.scrollLeft
      if (left < target.scrollLeft + 48 || left + col.offsetWidth > target.scrollLeft + target.clientWidth)
        target.scrollLeft = left - target.clientWidth / 2 + col.offsetWidth / 2
    }
    if (jump && day === today && firstHour <= now.getHours() && lastHour > now.getHours()) {
      target.scrollTop = (now.getHours() + now.getMinutes() / 60 - firstHour) * h - target.clientHeight / 3
      jumpToNow(false)
    }
  }, [day, daily, firstHour, lastHour, jump, h])
  function zoom(delta: number) {
    const next = within(h + delta, 44, 144)
    const old = scroll.current!
    const center = (old.scrollTop + old.clientHeight / 2) / h
    void setDisplay({ hourHeight: next }).then(() =>
      requestAnimationFrame(() => {
        old.scrollTop = center * next - old.clientHeight / 2
      }),
    )
  }
  const cancel = () => {
    gesture.current = undefined
    paint(undefined)
  }
  useEffect(() => {
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') cancel()
    }
    window.addEventListener('keydown', escape)
    window.addEventListener('blur', cancel)
    return () => {
      window.removeEventListener('keydown', escape)
      window.removeEventListener('blur', cancel)
    }
  }, [])
  const column = (x: number) =>
    Array.from(board.current!.querySelectorAll<HTMLElement>('[data-date]')).find((el) => {
      const rect = el.getBoundingClientRect()
      return x >= rect.left && x < rect.right
    })
  const pos = (y: number, round = false) =>
    within(
      (round ? Math.round : Math.floor)(((y - board.current!.getBoundingClientRect().top) * 4) / h) * 15 +
        from,
      from,
      to - (round ? 0 : 15),
    )
  function start(e: ReactPointer, kind: Gesture['kind'], d: string, item?: Item) {
    if (busy || e.button !== 0 || !e.isPrimary || gesture.current || item?.fixed) return
    e.stopPropagation()
    const el = e.currentTarget as HTMLElement
    el.setPointerCapture(e.pointerId)
    const origin = pos(e.clientY)
    let minutes = 60
    if (item)
      minutes =
        kind === 'task' ? Math.max(1, (item.estimate || 60) - planned(allocations, item.id)) : lengthOf(item)
    const offset =
      kind === 'move' && item
        ? Math.round((Date.parse(at(d, origin) + 'Z') - Date.parse(item.start + 'Z')) / 60000)
        : 0
    gesture.current = {
      x: e.clientX,
      y: e.clientY,
      kind,
      day: d,
      item,
      epoch: data.epoch,
      revision: item && byId.get(item.id)?.revision,
      origin,
      offset,
      minutes,
      active: false,
      pointer: e.pointerId,
    }
  }
  function track(e: ReactPointer) {
    const g = gesture.current
    if (!g || g.pointer !== e.pointerId) return
    if (!g.active && Math.hypot(e.clientX - g.x, e.clientY - g.y) < 5) return
    g.active = true
    const col = column(e.clientX),
      rect = board.current!.getBoundingClientRect()
    if (!col || e.clientY < rect.top || e.clientY > rect.bottom) {
      paint(undefined)
      return
    }
    const d = col.dataset.date!
    let start = plus(at(d, pos(e.clientY)), -g.offset)
    let end = plus(start, g.minutes)
    if (g.kind === 'new') {
      const b = pos(e.clientY, true)
      start = at(g.day, Math.min(b, g.origin))
      end = at(g.day, b > g.origin ? b : g.origin + 15)
    }
    if (g.kind === 'resize') {
      start = g.item!.start
      end = at(d, pos(e.clientY, true))
      if (end <= start) end = plus(start, 15)
    }
    const task = g.kind === 'task' ? g.item : g.item && parent(g.item)
    const clash = events.some((i) => i.id !== g.item?.id && !i.allDay && i.start < end && i.end > start)
    const warning = [
      clash && '겹침',
      task?.start && end > (task.start.length === 10 ? task.start + 'T23:59' : task.start) && '마감 초과',
    ]
      .filter(Boolean)
      .join(' · ')
    const result = { day: d, start, end, title: g.item ? label(g.item) : '새 일정', warning }
    paint(result)
    return result
  }
  function place(i: Item, d: string, start?: string, end?: string) {
    if (i.parked) {
      const entry = byId.get(i.id)!
      const a = start ?? d + i.start.slice(10)
      show(entry, { ...i, parked: false, start: a, end: end ?? plus(a, lengthOf(i)) })
    } else {
      const entry = blank('event', d, i)
      const a = start ?? entry.value.start
      const left = i.estimate ? i.estimate - planned(allocations, i.id) : 60
      show({ ...entry, value: { ...entry.value, start: a, end: end ?? plus(a, Math.max(1, left)) } })
    }
  }
  function finish(e: ReactPointer) {
    const g = gesture.current
    if (!g || g.pointer !== e.pointerId) return
    const result = track(e)
    cancel()
    if (g.epoch !== data.epoch || (g.item && byId.get(g.item.id)?.revision !== g.revision)) {
      editor.report('일정이 변경되었습니다. 다시 선택하세요.')
      return
    }
    if (!g.active) {
      if (g.kind === 'new') {
        const entry = blank('event', g.day)
        const start = at(g.day, g.origin)
        show({ ...entry, value: { ...entry.value, start, end: plus(start, 60) } })
      } else if (g.item) {
        if (g.kind === 'task' || g.kind === 'parked') place(g.item, day)
        else show(byId.get(g.item.id)!)
      }
      return
    }
    if (!result) return
    const { start, end } = result
    if (g.kind === 'new') {
      const entry = blank('event', g.day)
      show({ ...entry, value: { ...entry.value, start, end } })
    } else if (g.kind === 'task' || g.kind === 'parked') place(g.item!, result.day, start, end)
    else {
      const i = g.item!
      const entry = byId.get(i.id)!
      if (i.start === start && i.end === end) return
      const item = { ...i, start, end }
      if (result.warning || data.occurrences[i.id]) show(entry, item)
      else
        void editor
          .update('item', { epoch: data.epoch, revision: entry.revision, item, request: crypto.randomUUID() })
          .then((msg) => {
            if (msg) editor.report(msg)
          })
    }
  }
  const freeChip = (i: Item, used = 0) => (
    <button
      key={i.id}
      className="loose"
      title={label(i)}
      onPointerDown={(e) => start(e, i.parked ? 'parked' : 'task', day, i)}
      onClick={(e) => {
        if (e.detail === 0) place(i, day)
      }}
    >
      <GripVertical size={14} />
      <span>
        {data.occurrences[i.id] && i.start.slice(5, 10) + ' · '}
        {label(i)}
      </span>
      <small>
        {i.parked
          ? '다시 배치 ' + lengthOf(i) + '분'
          : i.estimate
            ? (used ? '남은 ' : '') + (i.estimate - used) + '분'
            : '배치'}
      </small>
    </button>
  )
  const header = (d: string) => (
    <div className={'dayHead ' + (today === d ? 'currentDay' : '')} key={d}>
      <button
        onClick={() => {
          move(d)
          setDaily(true)
        }}
        title={d + ' 일간 보기'}
      >
        {labels[(local(d).getDay() + 6) % 7]}{' '}
        <b className={d === today ? 'circle' : ''}>{Number(d.slice(-2))}</b>
      </button>
      <button aria-label={d + ' 일정 추가'} onClick={() => show(blank('event', d))}>
        <Plus size={14} />
      </button>
      {allDay
        .filter((i) => onDay(i, d))
        .map((i) => (
          <button
            key={i.id}
            className={'chip ' + i.color}
            onClick={() => show(byId.get(i.id)!)}
            title={label(i)}
          >
            {i.fixed ? '고정 · ' : ''}
            {label(i)}
          </button>
        ))}
    </div>
  )
  const prev = (step: number) => move(shift(day, step * (daily ? 1 : 7)))
  const text = daily ? short(day) : short(week) + ' – ' + short(days[6])
  const line = now.getHours() * 60 + now.getMinutes()
  const minWidths = lanes.map((entries) => Math.max(115, ...entries.map((e) => e.width * 84)))
  const cols = '53px ' + minWidths.map((w) => 'minmax(' + w + 'px,1fr)').join(' ')
  const columns = { gridTemplateColumns: cols, minWidth: 53 + minWidths.reduce((a, b) => a + b, 0) }
  return (
    <section className="timetable" onPointerMove={track} onPointerUp={finish} onPointerCancel={cancel}>
      <header className="scheduleTools">
        <div className="dateNav">
          <button title={daily ? '전날' : '이전 주'} onClick={() => prev(-1)}>
            <ChevronLeft size={17} />
          </button>
          <b>{text}</b>
          <button title={daily ? '다음 날' : '다음 주'} onClick={() => prev(1)}>
            <ChevronRight size={17} />
          </button>
          <button className="nowBtn" title="현재 시각으로 이동" onClick={jumpNow}>
            <Clock3 size={16} />
            지금
          </button>
        </div>
        <div className="row">
          <div className="zoom">
            <button title="시간축 축소" disabled={busy || h <= 44} onClick={() => zoom(-12)}>
              <Minus size={15} />
            </button>
            <button title="표시 시간 설정" onClick={() => open('range')}>
              <SlidersHorizontal size={16} />
            </button>
            <button title="시간축 확대" disabled={busy || h >= 144} onClick={() => zoom(12)}>
              <Plus size={15} />
            </button>
          </div>
          <div className="toggle">
            <button aria-pressed={!daily} onClick={() => setDaily(false)}>
              주간
            </button>
            <button aria-pressed={daily} onClick={() => setDaily(true)}>
              일간
            </button>
          </div>
        </div>
      </header>
      <div className="looseRow">
        <button
          className="trayToggle"
          aria-expanded={!trayHidden}
          onClick={() => setDisplay({ trayHidden: !trayHidden })}
        >
          <ChevronDown size={16} />
          미배치 {unused.length + parked.length}
        </button>
        {!trayHidden && (
          <div className="looseList">
            {parked.map((i) => freeChip(i))}
            {unused.map(({ i, used }) => freeChip(i, used))}
            {!parked.length && !unused.length && <small>모두 배치했습니다.</small>}
            <button className="small" onClick={() => show(blank('task', day))}>
              <Plus size={15} />할 일 추가
            </button>
          </div>
        )}
        <button className="button shiftBtn" onClick={() => open('push')}>
          <MoveRight size={17} />
          일괄 이동
        </button>
        {data.undo && (
          <button className="undoBtn" onClick={() => open('undo')}>
            <Undo2 size={16} />
            이동 취소
          </button>
        )}
      </div>
      {outside.length > 0 && (
        <button className="small warning" onClick={() => setDisplay({ firstHour: 0, lastHour: 24 })}>
          표시 시간 밖 {outside.length}건 · 하루 전체 보기
        </button>
      )}
      {tip && (
        <div role="tooltip" className="tileTip" style={{ left: tip.left, top: tip.top }}>
          {tip.text}
        </div>
      )}
      <div ref={scroll} className="timeScroll" onScroll={() => tooltip(undefined)}>
        <div className="daysHeader" style={columns}>
          <small>{day.slice(0, 4)}</small>
          {days.map(header)}
        </div>
        <div
          ref={board}
          className="timeBoard"
          style={{ ...columns, height, '--hour': h + 'px' } as React.CSSProperties}
        >
          <div className="ticks">
            {Array.from({ length: lastHour - firstHour }, (_, n) => (
              <span key={n} style={{ top: n * h }}>
                {pad(n + firstHour)}:00
              </span>
            ))}
            {days.includes(today) && line >= from && line < to && (
              <b className="nowBadge" style={{ top: within(((line - from) * h) / 60, 9, height - 9) }}>
                {clock(now)}
              </b>
            )}
          </div>
          {days.map((d, n) => {
            const isToday = d === today
            const ghost = hint && hint.start < at(d, to) && hint.end > at(d, from)
            const top = ghost ? Math.max(from, hint.start.slice(0, 10) < d ? 0 : minuteOf(hint.start)) : from
            const bottom = ghost ? Math.min(to, hint.end.slice(0, 10) > d ? 1440 : minuteOf(hint.end)) : to
            return (
              <div
                key={d}
                data-date={d}
                className={'lane ' + (isToday ? 'currentDay' : '')}
                onPointerDown={(e) => start(e, 'new', d)}
              >
                {lanes[n].map(({ item: i, a, b, lane, width }) => {
                  const done = source(i).status === 'done'
                  const locked = i.fixed || done
                  const size = ((b - a) * h) / 60
                  const time = spanText(i.start, i.end)
                  const late = exceeds(i, parent(i))
                  const slot = data.occurrences[i.id]
                  return (
                    <div
                      key={i.id}
                      className={
                        'tile ' +
                        i.color +
                        (locked ? ' locked' : '') +
                        (done ? ' completed' : '') +
                        (size < 39 ? ' short' : '') +
                        (late ? ' pastDue' : '')
                      }
                      style={{
                        top: ((a - from) * h) / 60,
                        height: Math.max(10, size - 2),
                        left: (lane * 100) / width + '%',
                        width: 100 / width + '%',
                      }}
                      onPointerDown={(e) => e.stopPropagation()}
                    >
                      <button
                        className="tileBody"
                        onBlur={() => tooltip(undefined)}
                        onKeyDown={(e) => {
                          if (e.key === 'Escape') tooltip(undefined)
                        }}
                        onFocus={(e) => {
                          const el = e.currentTarget
                          if (!el.matches(':focus-visible')) return
                          const rect = el.getBoundingClientRect()
                          tooltip({
                            left: Math.max(10, Math.min(rect.left, window.innerWidth - 340)),
                            top: Math.max(5, Math.min(rect.bottom + 3, window.innerHeight - 160)),
                            text: label(i) + ' · ' + time,
                          })
                        }}
                        title={
                          label(i) +
                          ' · ' +
                          time +
                          (late ? ' · 마감 초과' : '') +
                          (width > 1 ? ' · 겹침' : '')
                        }
                        onPointerDown={(e) => {
                          if (!locked) start(e, 'move', d, i)
                        }}
                        onClick={(e) => {
                          if (locked || e.detail === 0) show(byId.get(i.id)!)
                        }}
                      >
                        <strong>
                          {i.fixed && <LockKeyhole size={12} />}
                          {slot && <Repeat2 size={12} />}
                          {late && '! '}
                          {label(i)}
                        </strong>
                        <span>
                          {size < 39 && !daily ? i.start.slice(11) : time}
                          {done ? ' · 완료' : ''}
                        </span>
                        {size >= 62 && (
                          <small>
                            {[i.location, late && '마감 초과', width > 1 && '겹침', daily && i.category]
                              .filter(Boolean)
                              .join(' · ')}
                          </small>
                        )}
                      </button>
                      {!locked && i.end <= at(d, to) && (
                        <div
                          className="sizeGrip"
                          title="종료 시각 조절"
                          onPointerDown={(e) => start(e, 'resize', d, i)}
                        />
                      )}
                    </div>
                  )
                })}
                {isToday && line >= from && line < to && (
                  <div className="nowLine" style={{ top: ((line - from) * h) / 60 }}></div>
                )}
                {ghost && (
                  <div
                    className={'ghost ' + (hint.warning ? 'conflicted' : '')}
                    style={{ top: ((top - from) * h) / 60, height: ((bottom - top) * h) / 60 }}
                  >
                    <b>
                      {spanText(hint.start, hint.end)} {hint.warning}
                    </b>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>
      <footer className="timeActions">
        <small>
          15분 간격 · 계획 {minutes(totals)} · 실제{' '}
          {duration(days.reduce((n, d) => n + actual(data.records, d), 0))}
        </small>
        <div className="row">
          <button onClick={() => open('history')}>
            <History size={16} />
            변경 이력
          </button>
          <button onClick={() => open('copy')}>
            <Copy size={16} />
            이전 주 복사
          </button>
        </div>
      </footer>
      {panel && <Actions {...props} panel={panel} close={() => open(undefined)} />}
    </section>
  )
}

const titles = {
  push: '남은 일정 이동',
  copy: '이전 주 복사',
  undo: '일괄 이동 취소',
  history: '계획 변경 이력',
  range: '표시 시간 설정',
}
function Actions({
  data,
  db,
  day,
  now,
  panel,
  close,
  busy,
  setDisplay,
}: Props & { panel: Panel; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [firstHour, setFirst] = useState(data.display.firstHour)
  const [lastHour, setLast] = useState(data.display.lastHour)
  const [date, pick] = useState(day)
  const [kind, choose] = useState<Panel | 'tomorrow' | 'park'>(panel)
  const [minutes, amount] = useState(30)
  const [error, fail] = useState('')
  const [request] = useState(() => crypto.randomUUID())
  const [rows, preview] = useState<Preview[]>()
  const { label, source, events } = db
  const options = (date: string) => events.filter((i) => !i.allDay && onDay(i, date))
  const canMove = (i: Item) => !i.fixed && source(i).status === 'open' && i.status === 'open'
  const initial = (date: string) =>
    options(date)
      .filter((i) => canMove(i) && (date !== dateKey(now) || i.end > date + 'T' + clock(now)))
      .map((i) => i.id)
  const [ids, check] = useState(() => initial(day))
  const [base] = useState(data)
  const week = monday(date)
  const stale = base.epoch !== data.epoch || base.serial !== data.serial
  const payload = JSON.stringify({
    request,
    epoch: base.epoch,
    revision: base.serial,
    command: { kind, ids, week, minutes, undo: base.undo },
  })
  useEffect(() => {
    const el = dialog.current!
    el.showModal()
    return () => el.close()
  }, [])
  useEffect(() => {
    if (panel === 'range' || panel === 'history' || stale) return
    let valid = true
    fail('')
    preview(undefined)
    if (!date || minutes < 1 || minutes > 10080 || !Number.isInteger(minutes)) return
    const timer = setTimeout(() => {
      void editor
        .preview(JSON.parse(payload))
        .then((result) => {
          if (valid) preview(result)
        })
        .catch(() => {
          if (valid) fail('미리보기를 만들 수 없습니다. 변경된 일정을 확인하세요.')
        })
    }, 90)
    return () => {
      clearTimeout(timer)
      valid = false
    }
  }, [payload, panel, date, minutes, stale])
  const apply = async () => {
    if (panel === 'range') {
      await setDisplay({ firstHour, lastHour })
      close()
      return
    }
    const msg = await editor.update('batch', { ...JSON.parse(payload), preview: false })
    if (msg) fail(msg)
    else close()
  }
  const warnings = rows?.filter((r) => r.overlaps.length || r.late).length ?? 0
  const histories = Object.entries(data.history).filter(
    ([key, moves]) => db.byId.has(key) && moves.some((m) => m.start.slice(0, 10) === date),
  )
  return (
    <dialog
      className="actions"
      ref={dialog}
      aria-label={titles[panel]}
      onCancel={(e) => {
        e.preventDefault()
        if (!busy) close()
      }}
    >
      <header>
        <h2>{titles[panel]}</h2>
        <button title="닫기" onClick={close} disabled={busy}>
          <X />
        </button>
      </header>
      {panel === 'range' ? (
        <>
          <div className="fields">
            <label>
              시작 시각
              <select value={firstHour} onChange={(e) => setFirst(Number(e.target.value))}>
                {Array.from({ length: 24 }, (_, n) => (
                  <option value={n} key={n}>
                    {pad(n)}:00
                  </option>
                ))}
              </select>
            </label>
            <label>
              종료 시각
              <select value={lastHour} onChange={(e) => setLast(Number(e.target.value))}>
                {Array.from({ length: 24 }, (_, n) => (
                  <option value={n + 1} key={n}>
                    {pad(n + 1)}:00
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p>주간과 일간 시간표에 함께 적용합니다.</p>
        </>
      ) : (
        <>
          {(panel === 'push' || panel === 'history') && (
            <input
              type="date"
              aria-label="대상 날짜"
              value={date}
              onChange={(e) => {
                if (e.target.value) {
                  pick(e.target.value)
                  check(initial(e.target.value))
                }
              }}
            />
          )}
          {panel === 'history' && (
            <>
              {!histories.length && <p>이날 배치한 계획이 없습니다.</p>}
              {histories.map(([key, moves]) => (
                <div className="trail" key={key}>
                  <h3>{label(db.byId.get(key)!.value)}</h3>
                  {moves.map((m) => (
                    <p key={m.seq}>
                      {m.reason} · {stamp(m.start)} – {stamp(m.end)}{' '}
                      <small>{new Date(m.stamp).toLocaleString('ko-KR')}</small>
                    </p>
                  ))}
                </div>
              ))}
            </>
          )}
          {panel === 'push' && (
            <>
              <div className="pickList">
                {options(date).map((i) => (
                  <label key={i.id}>
                    <input
                      type="checkbox"
                      checked={ids.includes(i.id)}
                      disabled={!canMove(i)}
                      onChange={(e) =>
                        check(e.target.checked ? [...ids, i.id] : ids.filter((id) => id !== i.id))
                      }
                    />
                    <small>{spanText(i.start, i.end)}</small>
                    <span>{label(i)}</span>
                    {i.fixed ? <LockKeyhole size={15} /> : !canMove(i) && <small>제외</small>}
                  </label>
                ))}
                {!options(date).length && <p>선택한 날짜에 시간 지정 일정이 없습니다.</p>}
              </div>
              <div className="batchOptions">
                <div className="toggle">
                  {(['push', 'tomorrow', 'park'] as const).map((k, n) => (
                    <button
                      key={k}
                      aria-pressed={kind === k}
                      onClick={() => {
                        choose(k)
                        amount(30)
                      }}
                    >
                      {['뒤로 밀기', '다음 날', '미배치로'][n]}
                    </button>
                  ))}
                </div>
                {kind === 'push' && (
                  <label>
                    <input
                      type="number"
                      aria-label="이동할 분"
                      min={1}
                      max={10080}
                      value={minutes || ''}
                      onChange={(e) => amount(Number(e.target.value))}
                    />{' '}
                    분
                  </label>
                )}
              </div>
              <p>고정·완료 일정은 유지합니다. 반복 일정은 선택한 회차만 바뀝니다.</p>
            </>
          )}
          {panel === 'copy' && (
            <>
              <h3>
                {short(shift(week, -7))} – {short(shift(week, -1))} → {short(week)} – {short(shift(week, 6))}
              </h3>
              <p>
                반복 회차와 이미 복사한 항목은 제외합니다. 연결된 할 일도 새로 만들고 완료·체크 상태는
                초기화합니다.
              </p>
            </>
          )}
          {panel === 'undo' && (
            <p>마지막 묶음의 계획 시간을 복원합니다. 이후에 편집한 항목은 덮어쓰지 않습니다.</p>
          )}
          {rows && (
            <div className="preview">
              <header>
                <h3>변경 미리보기 · {rows.length}건</h3>
                {warnings > 0 && <b className="warning">확인 필요 {warnings}건</b>}
              </header>
              {!rows.length && (
                <p>{kind === 'copy' ? '새로 복사할 일정이 없습니다.' : '이동할 일정을 선택하세요.'}</p>
              )}
              {rows.map((r, n) => (
                <div className="previewRow" key={n}>
                  <b>{r.title}</b>
                  <div>
                    {stamp(r.before)}
                    <ArrowRight size={15} />
                    {r.after ? stamp(r.after) + ' – ' + (r.finish.slice(11) || stamp(r.finish)) : '미배치'}
                  </div>
                  {!!r.overlaps.length && <small className="warning">겹침 · {r.overlaps.join(', ')}</small>}
                  {r.late && <small className="warning">마감 초과</small>}
                </div>
              ))}
            </div>
          )}
          {stale && <p className="warning">저장된 일정이 바뀌었습니다. 창을 다시 열어 확인하세요.</p>}
        </>
      )}
      {error && (
        <p className="warning" role="alert">
          {error}
        </p>
      )}
      <footer>
        <button className="button" disabled={busy} onClick={close}>
          {panel === 'history' ? '닫기' : '취소'}
        </button>
        {panel !== 'history' && (
          <button
            className="button primary"
            disabled={busy || stale || (panel === 'range' ? firstHour >= lastHour : !rows?.length)}
            onClick={apply}
          >
            {panel === 'undo' ? '이동 되돌리기' : warnings ? '경고 확인 후 적용' : '적용'}
          </button>
        )}
      </footer>
    </dialog>
  )
}
