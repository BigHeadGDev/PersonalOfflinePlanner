import { useState, useEffect, useMemo, useRef, type ReactNode } from 'react'
import {
  BookOpen,
  CalendarRange,
  Sun,
  Moon,
  Settings2,
  Archive,
  NotebookPen,
  ChevronLeft,
  ChevronRight,
  PanelLeft,
  CalendarDays,
  CalendarPlus,
  Plus,
  Trash2,
  SquarePen,
  ArrowUpRight,
  Clock3,
  LockKeyhole,
  PictureInPicture2,
  Check,
  Bell,
  RotateCcw,
  ListChecks,
  Link2,
  HardDrive,
} from 'lucide-react'
import { Statistics } from './Statistics'
import { Play, Timer, ChartNoAxesColumn, History } from 'lucide-react'
import { QuickTimer, Progress, Records, Studio, startFocus, Result, useFocusKeys, ClockFace } from './Focus'
import { Study, Continuation } from './StudyPage'
import { studyTime } from './study'
import { actual, elapsed } from './time'
import { Notebook } from './Notebook'
import { QuickNote } from './NoteWriter'
import { info, noteTitle, refs } from './notes'
import { Brand } from './identity'
import { editor, type Snapshot } from './editor'
import { Composer, type Draft } from './Composer'
import {
  blank,
  grid,
  local,
  shift,
  dateKey,
  clock,
  kinds,
  statuses,
  dday,
  catalog,
  onDay,
  overlap,
  type Item,
  type Kind,
  type Display,
} from './plan'
import './workspace.css'
import { Timetable } from './Timetable'
import { planned, plus } from './plan'

const pages = [
  '오늘',
  '월간 캘린더',
  '할 일',
  '메모',
  '휴지통',
  '백업 및 복원',
  '설정',
  '주간 시간표',
  '집중 타이머',
  '실제 기록',
  '공부 관리',
  '통계와 회고',
] as const
const icons = [
  Sun,
  CalendarDays,
  ListChecks,
  NotebookPen,
  Trash2,
  Archive,
  Settings2,
  CalendarRange,
  Timer,
  History,
  BookOpen,
  ChartNoAxesColumn,
]
const weekdays = Array.from('월화수목금토일')
const monthName = (day: string) => day.slice(0, 4) + '년 ' + Number(day.slice(5, 7)) + '월'
const dateName = (day: string) =>
  monthName(day) + ' ' + Number(day.slice(8)) + '일 ' + weekdays[(local(day).getDay() + 6) % 7] + '요일'
type Props = {
  data: Snapshot
  dark: boolean
  environment: string
  backups: ReactNode
  settings: ReactNode
  alerts: ReactNode
  busy: boolean
  status: ReactNode
}
export async function display(data: Snapshot, v: Partial<Display>) {
  const error = await editor.update('display', {
    epoch: data.epoch,
    revision: data.serial,
    display: { ...data.display, ...v },
  })
  if (error) editor.report(error)
}
export function Workspace({ data, dark, environment, backups, settings, alerts, busy, status }: Props) {
  const [page, setPage] = useState(0)
  const [now, setNow] = useState(new Date())
  const [chosen, select] = useState('')
  const [browse, setBrowse] = useState('')
  const [daily, setDaily] = useState(false)
  const [includeHidden, setIncludeHidden] = useState(false)
  const [query, search] = useState('')
  const [cat, filter] = useState('')
  const [tab, choose] = useState('전체')
  const [draft, setDraft] = useState<Draft>()
  const [quick, type] = useState('')
  const composing = useRef(false)
  const quickEntry = useRef<ReturnType<typeof blank> | null>(null)
  const sending = useRef(false)
  const main = useRef<HTMLElement>(null)
  const db = useMemo(() => catalog(data.items), [data.items])
  const { label, source, events, notes, tasks, visible, byId } = db
  const today = dateKey(now),
    day = chosen || today,
    current = today + 'T' + clock(now)
  const isMonth = page === 1 && !daily
  const prefs = data.display
  const show = (entry: Draft['entry'], seed?: Item) => {
    if (busy) return
    editor.hasDraft = true
    setDraft({ entry, epoch: data.epoch, serial: data.serial, seed })
  }
  const [quickNote, showNote] = useState(false)
  const openNote = async (id = '') => {
    if (!id && page === 3) {
      window.dispatchEvent(new Event('pop-new-note'))
      return
    }
    if (await editor.choose(id)) showNote(true)
  }
  const edit = (i: Item) => {
    if (i.kind === 'note') void openNote(i.id)
    else show(byId.get(i.id)!)
  }
  const create = (kind: Kind, task?: Item) => {
    if (kind === 'note') {
      void openNote()
      return
    }
    const entry = blank(kind, day, task)
    if (task?.estimate && kind === 'event')
      entry.value.end = plus(entry.value.start, Math.max(15, task.estimate - planned(events, task.id)))
    show(entry)
  }
  useEffect(() => {
    if (page === 10 && data.display.studyHidden) setPage(0)
  }, [page, data.display.studyHidden])
  const hasRules = Object.keys(data.occurrences).length > 0
  useEffect(() => {
    if (hasRules) void editor.expand(day)
  }, [hasRules, day, data.epoch])
  useEffect(() => {
    if (hasRules && browse) void editor.expand(browse)
  }, [hasRules, browse])

  const go = (n: number, d = '', detail = false, group = '전체') => {
    if (busy || draft) return
    if (editor.get().stage !== 'saved' && page === 3 && n !== 3) {
      void editor.flush().then((ok) => {
        if (ok) go(n, d, detail, group)
      })
      return
    }
    editor.dismiss()
    setPage(n)
    select(d)
    setBrowse('')
    setDaily(detail)
    setIncludeHidden(false)
    search('')
    filter('')
    choose(group)
    main.current?.scrollTo(0, 0)
  }
  const move = (d: string) => {
    select(d)
    setBrowse('')
    main.current?.scrollTo(0, 0)
  }
  const save = async (i: Item, change: Partial<Item>, action = 'save') => {
    const entry = byId.get(i.id)!
    const error = await editor.update('item', {
      epoch: data.epoch,
      revision: entry.revision,
      request: crypto.randomUUID(),
      item: { ...i, ...change },
      action,
    })
    if (error) editor.report(error)
  }
  const toggle = (i: Item) => {
    const task = source(i)
    void save(task, { status: task.status === 'done' ? 'open' : 'done' })
  }
  useFocusKeys(data, '', page !== 8)
  useEffect(() => {
    const open = () => {
      go(8)
      window.dispatchEvent(new Event('pop-result'))
    }
    window.addEventListener('pop-focus', open)
    return () => window.removeEventListener('pop-focus', open)
  })
  const startButton = (i: Item) =>
    source(i).status === 'open' &&
    !data.focus.session && (
      <button className="startItem" title={label(i) + ' 집중 시작'} onClick={() => startFocus(i.id)}>
        <Play size={14} fill="currentColor" />
        {i.kind === 'event' && active(i) && '집중 시작'}
      </button>
    )
  const addQuick = async () => {
    if (sending.current || !quick.trim() || busy || composing.current) return
    sending.current = true
    const entry = quickEntry.current ?? blank('task', day)
    quickEntry.current = entry
    const err = await editor.update('item', {
      item: { ...entry.value, title: quick.trim() },
      epoch: data.epoch,
      revision: 0,
      request: entry.value.id,
    })
    if (err) editor.report(err)
    else {
      type('')
      quickEntry.current = null
      editor.hasDraft = false
    }
    sending.current = false
  }
  useEffect(() => {
    const tick = () => {
      if (!window.popHidden && !document.hidden) setNow(new Date())
    }
    const handle = setTimeout(tick, 60100 - (Date.now() % 60000))
    window.addEventListener('focus', tick)
    document.addEventListener('visibilitychange', tick)
    return () => {
      clearTimeout(handle)
      window.removeEventListener('focus', tick)
      document.removeEventListener('visibilitychange', tick)
    }
  }, [now])
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (
        e.isComposing ||
        e.keyCode === 229 ||
        e.repeat ||
        e.altKey ||
        e.metaKey ||
        e.ctrlKey ||
        document.querySelector('dialog[open]') ||
        (e.target as HTMLElement).matches('textarea,input,select')
      )
        return
      const k = e.key.toLowerCase()
      if (!['a', 'm', 'n'].includes(k)) return
      e.preventDefault()
      create(k === 'a' ? 'event' : k === 'm' ? 'note' : 'task')
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  })
  const matches = (i: Item) =>
    (!cat || cat === i.category) && label(i).toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())
  const inView = (i: Item) => page !== 1 || matches(i)
  const allCalendar = page === 1 && includeHidden
  const pool = allCalendar ? db.active : visible
  const list = pool
    .filter(
      (i) =>
        i.kind === 'event' &&
        (allCalendar || !['archive', 'cancel'].includes(i.status)) &&
        onDay(i, day) &&
        inView(i),
    )
    .sort((a, b) => a.start.localeCompare(b.start))
  const order = (i: Item) => list.find((e) => e.link === i.id)?.start || i.start || '~'
  const due = tasks
    .filter(
      (i) =>
        (allCalendar || !['archive', 'cancel'].includes(i.status)) &&
        inView(i) &&
        (onDay(i, day) || list.some((e) => e.link === i.id)),
    )
    .sort(
      (a, b) => Number(a.status === 'done') - Number(b.status === 'done') || order(a).localeCompare(order(b)),
    )
  const plannedIds = new Set(events.map((e) => e.link))
  const inbox = tasks.filter((i) => !i.start && !plannedIds.has(i.id) && i.status === 'open')
  const late = (i: Item) =>
    !!i.start && i.status === 'open' && i.start < (i.start.length === 10 ? today : current)
  const overdue = tasks.filter(late).filter((i) => !due.includes(i))
  const active = (i: Item) =>
    !i.allDay && i.start <= current && i.end > current && source(i).status === 'open'
  const live = events.find(active)
  const upcoming = events.filter((i) => i.start > current && source(i).status === 'open')
  const next = upcoming.find((i) => i.fixed && onDay(i, today)) ?? upcoming[0]
  const until = next?.start.includes('T')
    ? Math.ceil((new Date(next.start).getTime() - now.getTime()) / 60000)
    : 0
  const pins = visible
    .filter((i) => i.kind !== 'note' && i.pin && source(i).status === 'open')
    .sort((a, b) => a.start.localeCompare(b.start))
  const alarms = data.items.filter((e) => e.alarm === 'fired')
  const days = grid(day)
  const calendarItems = pool
    .filter((i) => i.start && i.kind !== 'note' && matches(i))
    .sort((a, b) => a.start.localeCompare(b.start))
  const arrows = (isSmall: boolean) => {
    const date = isSmall ? browse || day : day
    const change = (n: number) => (isSmall ? setBrowse(shift(date, n, true)) : move(shift(date, n, isMonth)))
    return (
      <div className="dateNav">
        <button title={isSmall || isMonth ? '이전 달' : '전날'} onClick={() => change(-1)}>
          <ChevronLeft size={16} />
        </button>
        <button
          title="오늘로 이동"
          onClick={() => {
            move('')
            setBrowse('')
          }}
        >
          {isSmall || isMonth ? monthName(date) : dateName(date)}
        </button>
        <button title={isSmall || isMonth ? '다음 달' : '다음 날'} onClick={() => change(1)}>
          <ChevronRight size={16} />
        </button>
      </div>
    )
  }
  const checkbox = (i: Item) => (
    <button
      className="check"
      role="checkbox"
      aria-label={label(i) + ' 완료'}
      aria-checked={source(i).status === 'done'}
      onClick={() => toggle(i)}
    >
      {source(i).status === 'done' && <Check size={14} />}
    </button>
  )
  const taskRow = (i: Item) => {
    const time = events.find((e) => e.link === i.id && onDay(e, day))
    return (
      <div className="taskRow" key={i.id}>
        {checkbox(i)}
        <button
          className={'itemTitle ' + (i.status === 'done' ? 'done' : '')}
          onClick={() => edit(i)}
          title={i.title}
        >
          <span>
            {i.priority === 'high' && <b className="warning">!　</b>}
            {i.title}
          </span>
          <small className={late(i) ? 'warning' : ''}>
            {[
              i.status !== 'open' && i.status !== 'done' && statuses[i.status],
              i.checks.length > 0 && i.checks.filter((v) => v.done).length + '/' + i.checks.length,
              i.estimate > 0 && i.estimate + '분',
              i.start && (late(i) ? '기한 지남 ' : '마감 ') + i.start.replace('T', ' '),
              page === 2 && i.category,
            ]
              .filter(Boolean)
              .join(' · ')}
          </small>
          <Progress data={data} item={i} />
        </button>
        {startButton(i)}
        {time ? (
          <button className="small" onClick={() => edit(time)}>
            {time.allDay ? '종일' : time.start.slice(11)}
          </button>
        ) : (
          i.status === 'open' && (
            <button title="일정에 배치" className="icon" onClick={() => create('event', i)}>
              <CalendarPlus size={17} />
            </button>
          )
        )}
      </div>
    )
  }
  const noteRow = (i: Item) => (
    <button className="noteRow" key={i.id} onClick={() => edit(i)}>
      <NotebookPen size={17} />
      <span>{noteTitle(i)}</span>
      {!!refs(i).length && <Link2 size={14} />}
    </button>
  )
  const filters = (values: Item[]) => (
    <div className="filters">
      <input
        type="search"
        aria-label="제목 검색"
        placeholder="제목 검색"
        value={query}
        onChange={(e) => search(e.target.value)}
      />
      <select aria-label="분류 필터" value={cat} onChange={(e) => filter(e.target.value)}>
        <option value="">전체 분류</option>
        {[...new Set(values.map((i) => i.category).filter(Boolean))].map((c) => (
          <option key={c}>{c}</option>
        ))}
      </select>
    </div>
  )
  const calendar = (
    <div className="calendar">
      {weekdays.map((w) => (
        <div className="weekday" key={w}>
          {w}
        </div>
      ))}
      {days.map((d, n) => {
        const entries = calendarItems.filter((i) => onDay(i, d))
        return (
          <button
            className={
              'cell ' + (d === day ? 'selected ' : '') + (d.slice(0, 7) !== day.slice(0, 7) ? 'other' : '')
            }
            key={n}
            aria-label={d}
            onClick={() => {
              move(d)
              setDaily(true)
            }}
          >
            <span className={d === today ? 'circle' : ''}>{Number(d.slice(-2))}</span>
            {entries.slice(0, 3).map((i) => (
              <span
                key={i.id}
                title={label(i)}
                className={'chip ' + i.color + (source(i).status === 'done' ? ' done' : '')}
              >
                {i.fixed && <LockKeyhole size={11} />}
                {['cancel', 'archive'].includes(source(i).status) && statuses[source(i).status] + ' · '}
                {i.kind === 'task' ? '마감 · ' : ''}
                {label(i)}
              </span>
            ))}
            {entries.length > 3 && <small>+{entries.length - 3}개 더 보기</small>}
          </button>
        )
      })}
    </div>
  )
  const heading =
    page === 1 && daily ? '일간 캘린더' : page === 0 && day !== today ? '하루 보기' : pages[page]
  const groups: Record<string, Item[]> = {
    전체: tasks,
    '날짜 없음': inbox,
    '기한 지남': tasks.filter(late),
    ...Object.fromEntries(Object.entries(statuses).map(([k, v]) => [v, tasks.filter((i) => i.status === k)])),
  }
  const taskList = groups[tab].filter(matches)
  const empty = (s: string) => <div className="nothing">{s}</div>
  const timeline = (
    <div className="timeline">
      <header>
        <h2>
          하루 일정 <small>{list.length}</small>
        </h2>
        <button className="small" onClick={() => create('event')}>
          <Plus size={16} />
          일정 추가
        </button>
      </header>
      {list.length === 0 &&
        empty(query || cat ? '조건에 맞는 일정이 없습니다.' : '이날은 아직 일정이 없습니다.')}
      {list.map((i) => {
        const state = source(i).status
        const clash = list.some((e) => overlap(i, e))
        return (
          <div className={'slot ' + i.color + (active(i) ? ' live' : '')} key={i.id}>
            <div className="time">
              {i.allDay ? '종일' : i.start.slice(0, 10) < day ? '전날' : i.start.slice(11)}
              <small>{i.allDay ? '' : i.end.slice(0, 10) > day ? '다음 날' : i.end.slice(11)}</small>
            </div>
            <div className="track">
              <i />
            </div>
            <div className="block">
              <button className="details" title={label(i)} onClick={() => edit(i)}>
                <span>
                  {i.fixed && (
                    <>
                      <LockKeyhole size={13} /> 고정 약속
                    </>
                  )}
                  {i.category || (!i.fixed && '일반 일정')}
                  {i.location && ' · ' + i.location}
                  {i.link && <Link2 size={14} />}
                  {data.occurrences[i.id] && <span>반복</span>}
                  {i.remind !== null && <Bell size={13} />}
                  {active(i) && <em>현재 일정</em>}
                  {clash && <em className="clash">겹침</em>}
                  {state !== 'open' && statuses[state]}
                </span>
                <strong className={state === 'done' ? 'done' : ''}>{label(i)}</strong>
              </button>
              {startButton(i)}
              {checkbox(i)}
            </div>
          </div>
        )
      })}
      <button className="small tail" onClick={() => create('event')}>
        <Plus size={16} />
        일정 추가
      </button>
    </div>
  )
  const agenda = (
    <>
      {page === 0 && day === today && (
        <div className="now">
          <Clock3 />
          {clock(now)}
          {live && (
            <button onClick={() => edit(live)}>
              현재 <b>{label(live)}</b>
            </button>
          )}
          {next ? (
            <button onClick={() => edit(next)}>
              {next.fixed ? '다음 약속' : '다음 일정'} <b>{label(next)}</b>
              {next.start.slice(0, 10) === today && until > 0
                ? [until >= 60 && Math.floor(until / 60) + '시간', until % 60 > 0 && (until % 60) + '분']
                    .filter(Boolean)
                    .join(' ') + ' 후'
                : next.start.replace('T', ' ')}
            </button>
          ) : (
            <span>다음 일정이 없습니다</span>
          )}
          <div className="right">
            <button className="small" onClick={() => go(9, day)}>
              오늘 집중 {elapsed(actual(data.records, day), prefs.timeFormat)}
              {!prefs.studyHidden && ' · 순공 ' + elapsed(studyTime(data.records, day), prefs.timeFormat)}
            </button>
            {status}
          </div>
        </div>
      )}
      <div className="today">
        {timeline}
        <div className="side">
          {page === 0 && <QuickTimer data={data} open={() => go(8)} />}
          {page === 0 && day === today && !prefs.studyHidden && (
            <Continuation data={data} db={db} open={() => go(8)} />
          )}
          {pins.length > 0 && page === 0 && (
            <div>
              {pins.map((i) => (
                <button className="noteRow" key={i.id} onClick={() => edit(i)}>
                  <b>{dday(i, today)}</b>
                  <span>{label(i)}</span>
                </button>
              ))}
            </div>
          )}
          <section className="summary">
            <header>
              <h2>
                할 일{' '}
                <small>
                  {due.filter((i) => i.status === 'done').length} / {due.length}
                </small>
              </h2>
              <button title="할 일 추가" className="icon" onClick={() => create('task')}>
                <Plus />
              </button>
            </header>
            {due.map(taskRow)}
            {!due.length && empty('이날 마감이거나 배치된 할 일이 없습니다.')}
            {page === 0 && (
              <>
                <div className="quick">
                  <Plus size={17} />
                  <input
                    aria-label="할 일 빠른 입력"
                    placeholder="할 일 추가"
                    maxLength={500}
                    value={quick}
                    readOnly={busy}
                    onCompositionStart={() => {
                      composing.current = true
                    }}
                    onCompositionEnd={() => {
                      composing.current = false
                    }}
                    onChange={(e) => {
                      type(e.target.value)
                      editor.hasDraft = !!e.target.value
                    }}
                    onKeyDown={(e) => {
                      if (
                        e.nativeEvent.isComposing ||
                        e.nativeEvent.keyCode === 229 ||
                        composing.current ||
                        e.repeat
                      )
                        return
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        void addQuick()
                      }
                      if (e.key === 'Escape') {
                        type('')
                        quickEntry.current = null
                        editor.hasDraft = false
                      }
                    }}
                  />
                  <button onClick={addQuick} title="날짜 없이 저장">
                    <kbd>Enter</kbd>
                  </button>
                </div>
                {inbox.length > 0 && (
                  <button className="small" onClick={() => go(2, '', false, '날짜 없음')}>
                    날짜 없음 {inbox.length}
                    <ChevronRight size={15} />
                  </button>
                )}
                {inbox.slice(0, 3).map(taskRow)}
              </>
            )}
          </section>
          {page === 0 && day === today && overdue.length > 0 && (
            <section className="summary">
              <header>
                <h2 className="warning">
                  기한 지남 <small>{overdue.length}</small>
                </h2>
                <button title="기한 지난 일 모두 보기" onClick={() => go(2, '', false, '기한 지남')}>
                  <ArrowUpRight />
                </button>
              </header>
              {overdue.slice(0, 3).map(taskRow)}
            </section>
          )}
          {page === 0 && (
            <section className="summary">
              <header>
                <h2>최근 메모</h2>
                <button className="icon" title="메모 모두 보기" onClick={() => go(3)}>
                  <ArrowUpRight />
                </button>
              </header>
              {notes
                .filter((n) => !info(n).sensitive)
                .slice(0, 3)
                .map(noteRow)}
              {!notes.some((n) => !info(n).sensitive) && (
                <button className="small" onClick={() => create('note')}>
                  <Plus size={16} />첫 메모 작성
                </button>
              )}
            </section>
          )}
        </div>
      </div>
    </>
  )
  return (
    <>
      <aside className={prefs.collapsed ? 'collapsed' : ''}>
        <div className="railTop">
          <Brand />
          <button
            className="fold"
            title={prefs.collapsed ? '사이드바 펼치기' : '사이드바 접기'}
            onClick={() => display(data, { collapsed: !prefs.collapsed })}
          >
            <PanelLeft size={18} />
          </button>
        </div>
        <nav>
          {[0, 7, 1, 2, 8, ...(prefs.studyHidden ? [] : [10]), 3, 9, 11, 4, 5, 6].map((n) => {
            const name = pages[n]
            const Icon = icons[n]
            return (
              <button
                key={name}
                disabled={busy}
                aria-label={name}
                title={name}
                aria-current={page === n ? 'page' : undefined}
                onClick={() => go(n, n === 7 || n === 1 || n === 11 || n === 9 ? day : '')}
              >
                <Icon />
                <span>{name}</span>
                {n === 8 && data.focus.session && !prefs.collapsed && <ClockFace focus={data.focus} />}
              </button>
            )
          })}
        </nav>
        <div className="miniCal">
          {arrows(true)}
          <div>
            {weekdays.map((w) => (
              <small key={w}>{w}</small>
            ))}
            {grid(browse || day).map((d, n) => (
              <button
                key={n}
                className={
                  (d === day ? 'circle ' : '') +
                  (d.slice(0, 7) !== (browse || day).slice(0, 7) ? 'other ' : '') +
                  (visible.some((i) => onDay(i, d)) ? 'marked' : '')
                }
                title={d}
                onClick={() => (page === 7 ? move(d) : go(0, d))}
              >
                {Number(d.slice(-2))}
              </button>
            ))}
          </div>
        </div>
        <div className="bottom">
          <div className="profile">
            <HardDrive />
            <span>{environment || '로컬 저장'}</span>
          </div>
          <button
            className="icon"
            title={dark ? '아이보리 테마' : '차콜 테마'}
            onClick={async () => {
              if (prefs.system) await display(data, { system: false })
              await editor.action('preferences', { theme: dark ? 'light' : 'dark' })
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
        </div>
      </aside>
      <main ref={main}>
        <div className="inside">
          <header className="title">
            <div className="row">
              <h1>{page === 7 ? (daily ? '일간 시간표' : '주간 시간표') : heading}</h1>
              {page < 2 && arrows(false)}
            </div>
            <div className="row">
              {page === 5 ? (
                status
              ) : page === 3 ? (
                <button className="button primary" onClick={() => create('note')}>
                  <Plus size={17} />새 메모<kbd aria-hidden>M</kbd>
                </button>
              ) : (
                <>
                  <button className="button" onClick={() => create('note')}>
                    <SquarePen size={17} />
                    빠른 메모<kbd aria-hidden>M</kbd>
                  </button>
                  <button className="button primary" onClick={() => create(page === 2 ? 'task' : 'event')}>
                    <Plus size={17} />
                    {page === 2 ? '할 일' : '일정'} 추가
                  </button>
                </>
              )}
            </div>
          </header>
          {alerts}
          {quick && page !== 0 && (
            <button className="notice" onClick={() => go(0)}>
              저장 전 할 일이 있습니다. 오늘에서 이어 쓰기
            </button>
          )}
          {alarms.length > 0 && (
            <div className="alarms">
              <h3>
                <Bell size={16} /> 확인할 알림 {alarms.length}건
              </h3>
              {alarms.map(({ value: i, due }) => (
                <div className="row" key={i.id}>
                  <button onClick={() => edit(i)}>
                    {label(i)} · {due.slice(0, 16).replace('T', ' ')}
                  </button>
                  <button onClick={() => save(i, {}, 'snooze')}>5분 후 다시</button>
                  <button onClick={() => save(i, {}, 'read')}>확인</button>
                </div>
              ))}
            </div>
          )}
          {page === 7 && (
            <Timetable
              data={data}
              db={db}
              day={day}
              now={now}
              daily={daily}
              setDaily={setDaily}
              move={move}
              show={show}
              busy={busy}
              setDisplay={(v) => display(data, v)}
            />
          )}
          {page === 0 && agenda}
          {page === 1 && (
            <>
              <div className="tools">
                {filters(db.active.filter((i) => i.kind !== 'note'))}
                <label className="tick">
                  <input
                    type="checkbox"
                    checked={includeHidden}
                    onChange={(e) => setIncludeHidden(e.target.checked)}
                  />
                  취소·보관 포함
                </label>
                <div className="row">
                  <button className="button" onClick={() => move('')}>
                    오늘
                  </button>
                  <div className="toggle">
                    <button aria-pressed={!daily} onClick={() => setDaily(false)}>
                      월간
                    </button>
                    <button aria-pressed={daily} onClick={() => setDaily(true)}>
                      일간
                    </button>
                  </div>
                </div>
              </div>
              {isMonth ? calendar : agenda}
            </>
          )}
          {page === 2 && (
            <>
              <div className="tools">
                {filters(tasks)}
                <select aria-label="할 일 상태" value={tab} onChange={(e) => choose(e.target.value)}>
                  {Object.keys(groups).map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </div>
              <h2>
                {tab} <small>{taskList.length}</small>
              </h2>
              {taskList.map(taskRow)}
              {!taskList.length && empty('표시할 할 일이 없습니다.')}
            </>
          )}
          {page === 3 && <Notebook data={data} />}
          {page === 4 && (
            <>
              <h2>최근 삭제한 항목</h2>
              {!data.items.some((e) => e.value.deleted && data.occurrences[e.value.id]?.mode !== 'retired') &&
                empty('휴지통이 비어 있습니다.')}
              {data.items
                .filter((e) => e.value.deleted && data.occurrences[e.value.id]?.mode !== 'retired')
                .map(({ value: i }) => (
                  <div className="backup" key={i.id}>
                    <div>
                      <b>{i.kind === 'note' ? noteTitle(i) : label(i)}</b>
                      <p>
                        {kinds[i.kind]}　{i.start.replace('T', ' ')}
                      </p>
                    </div>
                    <button className="button" onClick={() => save(i, { deleted: false })}>
                      <RotateCcw />
                      복구
                    </button>
                  </div>
                ))}
            </>
          )}
          {page === 8 && <Studio data={data} db={db} memo={() => create('note')} />}
          {page === 10 && !prefs.studyHidden && <Study data={data} db={db} open={() => go(8)} />}
          {page === 11 && (
            <Statistics data={data} db={db} day={day} today={today} move={move} records={(d) => go(9, d)} />
          )}
          {page === 9 && <Records data={data} db={db} day={day} move={move} />}
          {page === 5 && backups}
          {page === 6 && settings}
        </div>
      </main>
      {quickNote && <QuickNote close={() => showNote(false)} />}
      {!draft && !quickNote && <Result data={data} db={db} />}
      {draft && (
        <Composer
          draft={draft}
          data={data}
          day={day}
          busy={busy}
          db={db}
          close={() => {
            setDraft(undefined)
            editor.hasDraft = !!quick
          }}
        />
      )}
    </>
  )
}
