import { useEffect, useRef, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { createPortal } from 'react-dom'
import {
  Sun,
  Moon,
  CalendarDays,
  CalendarRange,
  ChartColumn,
  Check,
  ChevronLeft,
  ChevronRight,
  Timer,
  BookOpen,
  NotebookPen,
  Plus,
  Play,
  Pause,
  Square,
  ArrowRight,
  LockKeyhole,
  Clock3,
  CalendarPlus,
  SquarePen,
  Pin,
  Search,
  RotateCcw,
  X,
  AlertTriangle,
  ArrowUpRight,
  FlaskConical,
  ArrowRightLeft,
  PictureInPicture2,
  Undo2,
  SkipForward,
  Maximize2,
  Menu,
  CircleCheck,
  MoveRight,
  ExternalLink,
} from 'lucide-react'
import {
  tasks as seedTasks,
  blocks as seedBlocks,
  notes as seedNotes,
  entries as seedEntries,
  types,
  now,
  wd,
  weekdays,
  dayDate,
  offset,
  dayTitle,
  dayISO,
  range,
  palette,
  hm,
  period,
  toMin,
  clash,
  shiftPlan,
  digits,
  type Kind,
  type Task,
  type Block,
  type Note,
  type Entry,
} from './data'
import { Brand, Calendar, Hills, Modal, SymbolMark, Empty, stepMonth } from './parts'
import './style.css'

const nav = ['오늘', '주간 시간표', '월간 캘린더', '집중 타이머', '공부 관리', '메모', '기록 및 통계']
const icons = [Sun, CalendarRange, CalendarDays, Timer, BookOpen, NotebookPen, ChartColumn]
const names = {
  guide: '시안 둘러보기',
  task: '할 일 추가',
  place: '시간표 배치',
  event: '일정 추가',
  detail: '일정 상세',
  memo: '빠른 메모',
  finish: '집중 마치기',
  shift: '남은 일정 재배치',
  read: '메모 보기',
  record: '공부 기록',
}
type Mode = keyof typeof names | ''
type Session = {
  id: number
  title: string
  kind: Kind
  task?: number
  day: number
  start: number | null
  acc: number
}
const newBlock = (day = 0): Block => ({
  title: '',
  id: Date.now(),
  day,
  kind: '약속',
  start: 780,
  end: 840,
  fixed: true,
})
const study = (kind: Kind) => ['영어', 'NCS', '전공'].includes(kind)
const sec = (s: Session) => Math.floor(s.acc + (s.start === null ? 0 : (performance.now() - s.start) / 1000))
const total = (list: Entry[]) => list.reduce((v, e) => v + e.seconds, 0)
const taskName = (t: Task) => (t.qty && !t.done ? t.title + ' · ' + (t.qty + 1) + '번부터' : t.title)
function App() {
  const [view, setView] = useState(0),
    [day, setDay] = useState(0),
    [month, setMonth] = useState(0)
  const [dark, setDark] = useState(false),
    [menu, setMenu] = useState(false)
  const [tasks, setTasks] = useState(seedTasks),
    [blocks, setBlocks] = useState(seedBlocks)
  const [notes, setNotes] = useState(seedNotes),
    [entries, setEntries] = useState(seedEntries)
  const [modal, show] = useState<Mode>(''),
    [msg, notify] = useState(''),
    [error, fail] = useState('')
  const [title, setTitle] = useState(''),
    [kind, setKind] = useState<Kind>('NCS'),
    [memo, setMemo] = useState('')
  const [b, setBlock] = useState<Block>(newBlock),
    [undo, setUndo] = useState<Block[] | null>(null)
  const [query, setQuery] = useState(''),
    [note, setNote] = useState<Note>(seedNotes[0]),
    [entry, setEntry] = useState<Entry>(seedEntries[0])
  const [session, update] = useState<Session | null>(null),
    [minutes, preset] = useState(25)
  const [qty, setQty] = useState(''),
    [done, complete] = useState(false),
    [next, setNext] = useState('')
  const [elapsed, tick] = useState(0),
    [mini, setMini] = useState(false),
    [simulate, simulateFail] = useState(false)
  const [popup, setPopup] = useState<Window | null>(null)
  const [scenario, guide] = useState(0),
    [filter, setFilter] = useState('전체')
  const [linked, link] = useState<number | undefined>()
  const quick = useRef<HTMLInputElement>(null),
    main = useRef<HTMLElement>(null)
  const active = session !== null,
    running = active && session.start !== null
  const finished = !!minutes && elapsed >= minutes * 60
  const seconds = minutes ? Math.max(0, minutes * 60 - elapsed) : elapsed
  const clock = digits(Math.floor(seconds / 60)) + ':' + digits(seconds % 60)
  const daily = blocks.filter((x) => x.day === day).sort((a, b) => a.start - b.start)
  const appointment = daily.find((x) => x.fixed && (day !== 0 || x.start >= now))
  const studied = entries.filter((e) => e.day === day && study(e.kind))
  const week = Array.from({ length: 7 }, (_, i) => day - wd(day) + i)
  const task = tasks.find((t) => t.id === session?.task)
  const remaining = task?.total ? task.total - (task.qty || 0) : 0
  const overlaps = blocks.filter((x) => clash(b, x))
  const proposed = shiftPlan(blocks, b)
  const pending = tasks.filter((t) => !t.done && !blocks.some((x) => x.task === t.id))
  const matched = notes.filter((n) => n.text.toLowerCase().includes(query.trim().toLowerCase()))
  const current = daily.find((x) => day === 0 && x.start <= now && x.end > now)
  const updateBlock = (obj: Partial<Block>) => setBlock({ ...b, ...obj })
  function close() {
    fail('')
    show('')
    simulateFail(false)
  }
  function popOut() {
    const win = window.open('', '_blank', 'popup,width=330,height=205')
    if (!win) {
      flash('팝업이 차단되어 앱 안에 미니 창을 유지합니다.')
      return
    }
    win.document.title = 'POP · 미니 타이머'
    win.document.documentElement.lang = 'ko'
    win.document.body.style.margin = '0'
    document.querySelectorAll('style').forEach((s) => win.document.head.appendChild(s.cloneNode(true)))
    win.addEventListener('pagehide', () => setPopup(null), { once: true })
    setPopup(win)
  }
  useEffect(() => {
    if (!popup) return
    if (!mini) {
      popup.close()
      setPopup(null)
      return
    }
    const cleanup = () => popup.close()
    window.addEventListener('pagehide', cleanup)
    return () => window.removeEventListener('pagehide', cleanup)
  }, [mini, popup])
  function mainAction(fn: () => void) {
    if (popup) window.focus()
    fn()
  }
  function go(page: number, d = day) {
    setView(page)
    setDay(d)
    setMonth(d)
    setMenu(false)
    close()
    main.current?.scrollTo(0, 0)
  }
  function flash(text: string) {
    notify(text)
  }
  useEffect(() => {
    if (!msg) return
    const t = setTimeout(() => notify(''), 4200)
    return () => clearTimeout(t)
  }, [msg])
  useEffect(() => {
    if (!session) {
      tick(0)
      return
    }
    const step = () => {
      const v = sec(session)
      tick(minutes ? Math.min(v, minutes * 60) : v)
      if (session.start !== null && minutes && v >= minutes * 60)
        update({ ...session, start: null, acc: minutes * 60 })
    }
    step()
    if (session.start === null) return
    const id = setInterval(step, 250)
    return () => clearInterval(id)
  }, [session, minutes])
  function inputTask(value = '') {
    setTitle(value)
    setKind('NCS')
    show('task')
  }
  function inputMemo() {
    setMemo('')
    show('memo')
  }
  function addEvent() {
    setBlock(newBlock(day))
    show('event')
  }
  function detail(block: Block) {
    setBlock(block)
    show('detail')
  }
  function place(t: Task, d = day) {
    const prev = blocks.find((x) => x.task === t.id && x.day === d)
    setBlock(
      prev || {
        ...newBlock(d),
        start: 540,
        end: 600,
        task: t.id,
        title: taskName(t),
        fixed: false,
        kind: t.kind,
      },
    )
    show('place')
  }
  function addTask(text: string, fromDialog = false) {
    const value = text.trim()
    if (!value) return
    const n = value.match(/(\d+)\s*문제/)
    const t: Task = {
      id: Date.now(),
      title: value,
      kind: /NCS/i.test(value) ? 'NCS' : fromDialog ? kind : '미분류',
      total: n ? Number(n[1]) : undefined,
      qty: 0,
    }
    setTasks([t, ...tasks])
    if (quick.current) quick.current.value = ''
    if (fromDialog) place(t)
    else flash('할 일을 추가했습니다. 달력 버튼으로 시간을 정하세요.')
  }
  function commitBlock() {
    fail('')
    if (!Number.isFinite(b.day) || b.start >= b.end) {
      fail('종료 시각을 시작보다 늦게 지정하세요.')
      return
    }
    if (overlaps.length) {
      fail('겹치는 일정이 있습니다. 다른 시간을 선택하세요.')
      return
    }
    const old = blocks.find((x) => x.id === b.id)
    setBlocks([
      ...blocks.filter((x) => x.id !== b.id),
      { ...b, title: b.title.trim(), original: old?.original ?? old?.start },
    ])
    setUndo(null)
    link(b.id)
    go(modal === 'place' ? 1 : 0, b.day)
    flash(
      modal === 'place'
        ? '시간표에 배치했습니다. 선택한 일정에서 집중을 시작하세요.'
        : '일정을 추가했습니다.',
    )
  }
  function start(block?: Block) {
    if (!session) {
      notify('')
      update({
        id: Date.now(),
        title: block?.title || '자유 집중',
        day: block?.day ?? day,
        kind: block?.kind || '미분류',
        task: block?.task,
        start: performance.now(),
        acc: 0,
      })
      tick(0)
    } else if (block) flash('진행 중인 집중을 먼저 마쳐 주세요.')
    go(3, session?.day ?? block?.day ?? day)
  }
  function pause() {
    if (!session || finished) return
    update({
      ...session,
      acc: session.acc + (running ? (performance.now() - session.start!) / 1000 : 0),
      start: running ? null : performance.now(),
    })
  }
  function finish() {
    if (!session) return
    if (popup) window.focus()
    if (running) pause()
    setTitle(session.title)
    setKind(session.kind === '미분류' ? '전공' : session.kind)
    setQty('')
    complete(false)
    setNext('')
    show('finish')
  }
  function saveFocus() {
    if (!session) return
    const n = Number(qty) || 0
    const left = remaining - n,
      partial = !!remaining && n > 0 && left > 0
    const resume = partial ? (task!.qty || 0) + n + 1 + '번부터' : next
    const result = {
      id: session.id,
      title: title.trim() || session.title,
      day: session.day,
      seconds: elapsed,
      kind,
      task: session.task,
      qty: n,
      next: resume,
    }
    setEntries([result, ...entries])
    if (task)
      setTasks(
        tasks.map((t) =>
          t.id !== task.id ? t : { ...t, qty: (t.qty || 0) + n, done: remaining ? left === 0 : done },
        ),
      )
    if (partial) {
      const d = session.day + 1,
        id = Date.now()
      const block = {
        id,
        day: d,
        start: 540,
        end: 600,
        task: task!.id,
        title: task!.title + ' · ' + resume,
        kind,
      }
      const free = !blocks.some((x) => clash(x, block))
      if (free) {
        setBlocks([...blocks, block])
        setUndo(null)
      }
      go(0, d)
      flash(
        n +
          '문제 기록 · ' +
          (free ? '내일 09:00에 ' + resume + ' 이어집니다.' : '내일 9시는 겹쳐서 공부 관리에만 남겼습니다.'),
      )
    } else {
      go(6, session.day)
      flash('집중 기록을 저장했습니다.')
    }
    update(null)
    setMini(false)
    guide(0)
  }
  function saveNote() {
    if (simulate) {
      simulateFail(false)
      fail('저장하지 못했습니다. 초안은 그대로 있습니다.')
      return
    }
    setNotes([
      { id: Date.now(), text: memo.trim(), day: session?.day ?? day, session: session?.id },
      ...notes,
    ])
    setQuery('')
    close()
    flash(session ? '집중에 메모를 연결했습니다.' : '메모를 저장했습니다.')
  }
  function shift() {
    setBlock({ ...newBlock(0), title: '오후 외출', start: 900, end: 1020 })
    show('shift')
  }
  function reset(mode: number) {
    const blank = mode === 4
    setTasks(blank ? [] : seedTasks.filter((t) => mode !== 1 || t.id !== 1))
    setBlocks(blank ? [] : seedBlocks.filter((x) => mode !== 1 || x.task !== 1))
    setNotes(blank ? [] : seedNotes)
    setEntries(blank ? [] : seedEntries)
    setUndo(null)
    link(undefined)
    update(null)
    setMini(false)
    setQuery('')
    simulateFail(false)
    preset(25)
    setFilter('전체')
    notify('')
    guide(mode)
    go(0, 0)
    if (mode === 1) inputTask('NCS 수리능력 20문제')
    if (mode === 2) shift()
    if (mode === 3) flash('바로 집중을 누른 뒤 빠른 메모를 남겨 보세요.')
    if (mode === 5) {
      setBlocks([
        ...seedBlocks,
        {
          ...newBlock(),
          start: 850,
          end: 930,
          title: '채용설명회 사전 등록 및 온라인 질의응답 준비 자료 검토와 제출 서류 최종 확인',
        },
      ])
    }
    if (mode === 6) {
      setMemo('다음 공부 시간에 15번부터 풀기')
      simulateFail(true)
      show('memo')
    }
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.isComposing || e.repeat || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return
      if (e.key === 'Escape' && !modal) {
        setMini(false)
        setMenu(false)
        return
      }
      if (modal || /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement)?.tagName)) return
      switch (e.key.toLowerCase()) {
        case 'n':
          inputTask()
          break
        case 'm':
          inputMemo()
          break
        case 'a':
          addEvent()
          break
        case 'f':
          start()
          break
        case '?':
          show('guide')
          break
        case ' ':
          if (!active || e.target instanceof HTMLButtonElement) return
          pause()
          break
        default:
          return
      }
      e.preventDefault()
    }
    document.addEventListener('keydown', key)
    return () => document.removeEventListener('keydown', key)
  })
  const startBtn = (x: Block, full = false) => (
    <button className={full ? 'solid' : 'play'} title={x.title + ' 집중 시작'} onClick={() => start(x)}>
      <Play size={15} fill="currentColor" />
      {full && '집중 시작'}
    </button>
  )
  const focusTools = (
    <div className="row">
      {active ? (
        <>
          {!finished && (
            <button className="solid" onClick={pause}>
              {running ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
              {running ? '일시정지' : '재개'}
            </button>
          )}
          <button className="outline" onClick={finish}>
            <Square size={13} fill="currentColor" />
            마치기
          </button>
        </>
      ) : (
        <button className="solid" onClick={() => start()}>
          <Play size={16} fill="currentColor" />
          바로 집중
        </button>
      )}
    </div>
  )
  const memoBtn = (
    <button className="outline quickNote" title="빠른 메모 (M)" onClick={inputMemo}>
      <SquarePen />
      빠른 메모<kbd>M</kbd>
    </button>
  )
  const timerPanel = (
    <div className="timerPanel">
      <Hills />
      <header>
        <button className="timerTitle" onClick={() => go(3)}>
          <Timer /> {active ? (finished ? '집중 완료' : running ? '집중 중' : '일시정지') : '집중 타이머'}
        </button>
        <button title="미니 창 열기" onClick={() => setMini(true)}>
          <PictureInPicture2 size={20} />
        </button>
      </header>
      <button className="digits" onClick={() => go(3)}>
        {clock}
      </button>
      {active && <span className="timerTask">{session.title}</span>}
      {focusTools}
    </div>
  )
  const taskPanel = (
    <section className="tasks">
      <header>
        <h2>
          할 일{' '}
          <small>
            {tasks.filter((t) => t.done).length} / {tasks.length}
          </small>
        </h2>
        <button title="할 일 추가 (N)" onClick={() => inputTask()}>
          <Plus size={21} />
        </button>
      </header>
      <div className="taskItems">
        {tasks.map((t) => {
          const planned = blocks.find((x) => x.task === t.id && x.day === day)
          return (
            <div key={t.id} className={'task ' + (t.done ? 'done' : '')}>
              <button
                className="check"
                role="checkbox"
                aria-checked={!!t.done}
                aria-label={t.title + ' 완료'}
                onClick={() => setTasks(tasks.map((x) => (x.id === t.id ? { ...t, done: !t.done } : x)))}
              >
                {t.done && <Check size={14} />}
              </button>
              <button
                className="taskName"
                title={taskName(t)}
                onClick={() => (planned ? detail(planned) : place(t))}
              >
                {taskName(t)}
              </button>
              {!t.done &&
                (planned ? (
                  <button className="planned" title="배치된 일정 열기" onClick={() => detail(planned)}>
                    {hm(planned.start)}
                  </button>
                ) : (
                  <button title={t.title + ' 시간표 배치'} onClick={() => place(t)}>
                    <CalendarPlus />
                  </button>
                ))}
            </div>
          )
        })}
      </div>
      <form
        className="inlineTask"
        onSubmit={(e) => {
          e.preventDefault()
          addTask(quick.current!.value)
        }}
      >
        <Plus />
        <input
          ref={quick}
          placeholder="할 일 추가"
          aria-label="할 일 빠른 입력"
          onKeyDown={(e) => {
            if (e.nativeEvent.isComposing && e.key === 'Enter') e.preventDefault()
          }}
        />
        <button title="할 일 저장">
          <kbd>Enter</kbd>
        </button>
      </form>
    </section>
  )
  const recent = (
    <section className="recent">
      <header>
        <h2>최근 메모</h2>
        <button title="메모 전체 보기" onClick={() => go(5)}>
          <ArrowUpRight />
        </button>
      </header>
      {notes.length ? (
        <button
          className="noteLine"
          onClick={() => {
            setNote(notes[0])
            show('read')
          }}
        >
          <NotebookPen />
          <span>{notes[0].text.split('\n')[0]}</span>
        </button>
      ) : (
        <button onClick={inputMemo}>첫 메모 작성</button>
      )}
    </section>
  )
  const right = (
    <aside className="right">
      {timerPanel}
      {taskPanel}
      {recent}
    </aside>
  )
  function schedule() {
    return (
      <div className="home">
        <div className="agenda">
          <header className="agendaHead">
            <h2>
              하루 일정 <small>{daily.length}</small>
            </h2>
            <button className="text addCompact" onClick={() => inputTask()}>
              <Plus />할 일
            </button>
            {day === 0 && daily.length > 0 && (
              <button
                className="text"
                onClick={
                  undo
                    ? () => {
                        setBlocks(undo)
                        setUndo(null)
                        flash('이전 배치로 돌아갔습니다.')
                      }
                    : shift
                }
              >
                {undo ? <Undo2 /> : <ArrowRightLeft />}
                {undo ? '재배치 취소' : '일정 재배치'}
              </button>
            )}
          </header>
          {day === 1 && tasks.some((t) => t.qty && !t.done) && (
            <div className="notice">
              <BookOpen />
              어제 {tasks.find((t) => t.qty && !t.done)?.qty}문제 완료 · 오늘{' '}
              {tasks.find((t) => t.qty && !t.done)!.qty! + 1}번부터 이어서 공부하세요.
            </div>
          )}
          {!daily.length ? (
            <Empty text="이날은 아직 일정이 없어요." action="일정 추가" open={addEvent} />
          ) : (
            daily.map((x) => {
              const inTime = x.id === current?.id,
                conflict = daily.some((y) => clash(x, y))
              const checked = tasks.find((t) => t.id === x.task)?.done
              const record = entries.find((e) => e.day === day && e.task && e.task === x.task)
              return (
                <div
                  key={x.id}
                  className={
                    'slot ' + palette[x.kind] + (inTime ? ' current' : '') + (checked ? ' checked' : '')
                  }
                >
                  <div className="time">
                    <b>{hm(x.start)}</b>
                    <small>{hm(x.end)}</small>
                  </div>
                  <div className="track">
                    <i />
                  </div>
                  <div className="event">
                    <button
                      className="eventInfo"
                      title={x.title + ' · ' + range(x)}
                      onClick={() => detail(x)}
                    >
                      <div className="eventTop">
                        {x.fixed ? (
                          <>
                            <LockKeyhole size={13} />
                            고정 약속
                          </>
                        ) : (
                          x.kind
                        )}
                        {inTime && (
                          <span className="now">
                            {running && session.task && session.task === x.task ? '집중 중' : '현재 일정'}
                          </span>
                        )}
                        {record && <span>· 집중 {period(record.seconds)}</span>}
                        {x.original !== undefined && x.original !== x.start && (
                          <span>· {hm(x.original)}에서 이동</span>
                        )}
                        {conflict && (
                          <span className="warn">
                            <AlertTriangle size={13} />
                            겹침
                          </span>
                        )}
                      </div>
                      <strong>{x.title}</strong>
                    </button>
                    {checked ? (
                      <span className="complete">
                        <CircleCheck size={17} /> 완료
                      </span>
                    ) : x.fixed ? (
                      <LockKeyhole className="endLock" />
                    ) : (
                      study(x.kind) && startBtn(x, inTime || !!(day === 1 && x.task))
                    )}
                  </div>
                </div>
              )
            })
          )}
          {!!daily.length && (
            <button className="slotAdd" onClick={addEvent}>
              <Plus />
              일정 추가
            </button>
          )}
        </div>
        {right}
      </div>
    )
  }

  function timetable() {
    const shown = blocks.filter((x) => week.includes(x.day))
    const selected = shown.find((x) => x.id === linked)
    const firstHour = Math.min(8, ...shown.map((x) => Math.floor(x.start / 60))),
      lastHour = Math.max(19, ...shown.map((x) => Math.ceil(x.end / 60)))
    const hours = Array.from({ length: lastHour - firstHour }, (_, i) => i + firstHour)
    return (
      <>
        <header className="viewHead">
          <h2>
            {dayTitle(week[0])} – {dayTitle(week[6])}
          </h2>
          <button className="outline" onClick={() => go(2)}>
            <CalendarDays />
            월간 보기
          </button>
        </header>
        <div className="unplanned">
          {selected ? (
            <>
              <span>선택한 일정</span>
              <b>{selected.title}</b>
              <span>{range(selected)}</span>
              {!selected.fixed && startBtn(selected, true)}
            </>
          ) : (
            <>
              <span>미배치 할 일</span>
              {pending.length
                ? pending.map((t) => (
                    <button key={t.id} className="outline" onClick={() => place(t)}>
                      <CalendarPlus />
                      {t.title}
                    </button>
                  ))
                : '없음'}
              <button onClick={() => inputTask()}>
                <Plus />할 일 추가
              </button>
            </>
          )}
        </div>
        <div className="weekScroll">
          <div className="week">
            <div className="axis">
              <div />
              {hours.map((h) => (
                <span key={h}>{hm(h * 60)}</span>
              ))}
            </div>
            {week.map((d) => (
              <div key={d} className={'column ' + (d === 0 ? 'today' : '')}>
                <button className="weekDay" onClick={() => go(0, d)}>
                  {weekdays[wd(d)]}
                  <b>{dayDate(d).getUTCDate()}</b>
                </button>
                <div className="cells" style={{ height: hours.length * 62 }}>
                  {shown
                    .filter((x) => x.day === d)
                    .map((x) => {
                      const others = shown
                        .filter((y) => clash(x, y))
                        .concat(x)
                        .sort((a, b) => a.start - b.start)
                      return (
                        <button
                          className={'weekBlock ' + palette[x.kind] + (x.id === linked ? ' linked' : '')}
                          key={x.id}
                          onClick={() => detail(x)}
                          title={x.title + ' ' + range(x)}
                          style={{
                            top: (x.start / 60 - firstHour) * 62,
                            height: ((x.end - x.start) / 60) * 62 - 3,
                            left: (others.indexOf(x) * 100) / others.length + '%',
                            width: 'calc(' + 100 / others.length + '% - 4px)',
                          }}
                        >
                          <b>
                            {x.fixed && <LockKeyhole size={11} />} {x.title}
                          </b>
                          <small>{range(x)}</small>
                        </button>
                      )
                    })}
                  {d === 0 && (
                    <div
                      className="redLine"
                      aria-label="현재 09:15"
                      style={{ top: (now / 60 - firstHour) * 62 }}
                    />
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </>
    )
  }
  function focus() {
    return (
      <div className="focusView">
        <div className="presets">
          {[25, 50, 90, 0].map((p) => (
            <button
              key={p}
              className={p === minutes ? 'chosen' : ''}
              disabled={active}
              onClick={() => preset(p)}
            >
              {p ? p + '분' : '스톱워치'}
            </button>
          ))}
        </div>
        <h2>{session?.title || '자유 집중'}</h2>
        <span className="muted">
          {active
            ? finished
              ? '목표 시간에 도달했어요'
              : running
                ? '집중 중'
                : '일시정지'
            : '계획 없이 바로 시작할 수 있어요'}
        </span>
        <div
          className="dial"
          style={{
            background:
              'conic-gradient(var(--accent) ' +
              (minutes ? (elapsed / (minutes * 60)) * 100 : ((elapsed % 60) / 60) * 100) +
              '%,var(--tint) 0)',
          }}
        >
          <div>
            <Timer size={26} />
            <b>{clock}</b>
            <span>{minutes ? '뽀모도로  ·  1세트' : '경과 시간'}</span>
          </div>
        </div>
        {focusTools}
        <div className="row focusLinks">
          <button onClick={inputMemo}>
            <SquarePen />
            빠른 메모
          </button>
          <button onClick={() => setMini(true)}>
            <PictureInPicture2 />
            미니 창
          </button>
        </div>
        {active && !finished && !!minutes && (
          <button className="muted" onClick={() => update({ ...session, acc: minutes * 60, start: null })}>
            <SkipForward size={15} />
            시안에서 {minutes}분 경과
          </button>
        )}
        {active &&
          notes
            .filter((n) => n.session === session.id)
            .map((n) => (
              <button
                className="noteLine"
                key={n.id}
                onClick={() => {
                  setNote(n)
                  show('read')
                }}
              >
                <NotebookPen />
                <span>{n.text}</span>
              </button>
            ))}
        {!active && current && !current.fixed && (
          <button className="outline" onClick={() => start(current)}>
            <Play />
            {current.title} 시작
          </button>
        )}
      </div>
    )
  }
  function studies() {
    return (
      <>
        <header className="viewHead">
          <h2>이어서 공부하기</h2>
          <button className="outline" onClick={() => inputTask()}>
            <Plus />
            공부 추가
          </button>
        </header>
        {tasks.some((t) => study(t.kind)) ? (
          tasks
            .filter((t) => study(t.kind))
            .map((t) => {
              const prev = entries.find((e) => e.task === t.id)
              const nextBlock = blocks
                .filter((x) => x.task === t.id && x.day >= day)
                .sort((a, b) => a.day - b.day)[0]
              return (
                <div className="studyRow" key={t.id}>
                  <SymbolMark kind={t.kind} />
                  <div className="grow">
                    <small>
                      {t.kind} {prev ? ' · 최근 ' + dayTitle(prev.day) + ' ' + period(prev.seconds) : ''}
                    </small>
                    <h3>{t.title}</h3>
                    {t.total && (
                      <div className="progress">
                        <i style={{ width: ((t.qty || 0) / t.total) * 100 + '%' }} />
                      </div>
                    )}
                  </div>
                  <span>
                    {t.done
                      ? '완료'
                      : t.total
                        ? (t.qty || 0) + ' / ' + t.total + '문제 · ' + ((t.qty || 0) + 1) + '번부터'
                        : nextBlock
                          ? dayTitle(nextBlock.day) + ' ' + hm(nextBlock.start)
                          : '미배치'}
                  </span>
                  {t.done ? (
                    <CircleCheck />
                  ) : (
                    <button
                      className="outline"
                      onClick={() =>
                        start(
                          nextBlock || {
                            ...newBlock(day),
                            title: taskName(t),
                            task: t.id,
                            kind: t.kind,
                            fixed: false,
                          },
                        )
                      }
                    >
                      <Play />
                      {prev ? '이어서 공부' : '집중 시작'}
                    </button>
                  )}
                </div>
              )
            })
        ) : (
          <Empty text="공부할 일을 추가하면 여기에 진도가 표시돼요." />
        )}
        <h2 className="spaced">최근 공부 기록</h2>
        {recordRows(entries.filter((e) => study(e.kind)).slice(0, 4))}
      </>
    )
  }
  function recordRows(list: Entry[]) {
    return list.length ? (
      <div className="records">
        {list.map((e) => (
          <button
            key={e.id}
            onClick={() => {
              setEntry(e)
              show('record')
            }}
          >
            <SymbolMark kind={e.kind} />
            <small>{dayTitle(e.day)}</small>
            <b className="grow">{e.title}</b>
            {!!e.qty && <span>{e.qty}문제</span>}
            <span>{period(e.seconds)}</span>
            <ChevronRight />
          </button>
        ))}
      </div>
    ) : (
      <Empty text="저장한 기록이 아직 없어요." clock action="바로 집중" open={() => start()} />
    )
  }
  function journal() {
    const plan = (d: number) =>
      blocks.filter((x) => x.day === d && study(x.kind)).reduce((v, x) => v + (x.end - x.start) * 60, 0)
    const actual = (d: number) => total(entries.filter((e) => e.day === d && study(e.kind)))
    const max = Math.max(3600, ...week.map(plan), ...week.map(actual))
    return (
      <>
        <div className="metrics">
          {[
            ['공부 계획', plan(day) ? period(plan(day)) : '계획 없음'],
            ['실제 순공', studied.length ? period(total(studied)) : '기록 없음'],
            ['이번 주 순공', period(week.reduce((v, d) => v + actual(d), 0))],
          ].map(([key, val]) => (
            <div key={key}>
              <span>{key}</span>
              <b>{val}</b>
            </div>
          ))}
        </div>
        <header className="viewHead">
          <h2>주간 공부 시간</h2>
          <span className="legend">
            <i />
            계획
            <i />
            실제
          </span>
        </header>
        <div className="chart">
          {week.map((d, i) => (
            <button
              key={d}
              className={d === day ? 'sel' : ''}
              title={dayTitle(d) + ' 계획 ' + period(plan(d)) + ' 실제 ' + period(actual(d))}
              onClick={() => go(6, d)}
            >
              <div>
                <i style={{ height: (plan(d) / max) * 100 + '%' }} />
                <i style={{ height: (actual(d) / max) * 100 + '%' }} />
              </div>
              {weekdays[i]} {dayDate(d).getUTCDate()}
            </button>
          ))}
        </div>
        <header className="viewHead">
          <h2>{dayTitle(day)} 집중 기록</h2>
          <span className="muted">전체 집중 {period(total(entries.filter((e) => e.day === day)))}</span>
        </header>
        {recordRows(entries.filter((e) => e.day === day))}
      </>
    )
  }
  function noteView() {
    return (
      <>
        <header className="viewHead">
          <label className="search">
            <Search />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="메모 검색"
              aria-label="메모 검색"
            />
          </label>
          <small>메모 {matched.length}개</small>
        </header>
        {matched.length ? (
          matched.map((n) => (
            <button
              className="noteRow"
              key={n.id}
              onClick={() => {
                setNote(n)
                show('read')
              }}
            >
              <div>
                <h3>
                  {n.pinned && <Pin size={16} />}
                  {n.text.split('\n')[0]}
                </h3>
                <p>{n.text.split('\n').slice(1).join(' ') || (n.session ? '집중 중 작성' : '빠른 메모')}</p>
              </div>
              <small>{dayTitle(n.day)}</small>
              <ChevronRight />
            </button>
          ))
        ) : (
          <Empty
            text={query ? '검색 결과가 없어요.' : '아직 메모가 없어요.'}
            action="메모 작성"
            open={inputMemo}
          />
        )}
      </>
    )
  }
  const dateFields = (
    <div className="fields">
      <label>
        날짜
        <input
          type="date"
          required
          value={Number.isFinite(b.day) ? dayISO(b.day) : ''}
          onChange={(e) => updateBlock({ day: offset(e.target.value) })}
        />
      </label>
      <label>
        시작
        <input
          type="time"
          required
          value={hm(b.start)}
          onChange={(e) => updateBlock({ start: toMin(e.target.value) })}
        />
      </label>
      <label>
        종료
        <input
          type="time"
          required
          value={hm(b.end)}
          onChange={(e) => updateBlock({ end: toMin(e.target.value) })}
        />
      </label>
    </div>
  )
  const classification = (
    <label>
      분류
      <select value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
        {types.map((k) => (
          <option key={k}>{k}</option>
        ))}
      </select>
    </label>
  )
  const warning = (text: string) => (
    <div className="warning" role="alert">
      <AlertTriangle />
      {text}
    </div>
  )
  const submit = (fn: () => void) => (e: FormEvent) => {
    e.preventDefault()
    fn()
  }
  const actions = (text: string, disabled = false) => (
    <footer>
      <button type="button" className="outline" onClick={close}>
        취소
      </button>
      <button disabled={disabled} className="solid">
        {text}
      </button>
    </footer>
  )
  function dialog() {
    switch (modal) {
      case 'guide':
        return (
          <>
            <p className="muted">
              2026년 12월 16일 09:15 기준 가상 데이터입니다. 시나리오 선택과 새로고침은 시안의 입력과 타이머를
              초기화합니다.
            </p>
            {[
              'NCS 20문제 계획과 이어서 공부',
              '오후 외출과 일정 재배치',
              '계획 없이 집중하고 메모 남기기',
            ].map((s, i) => (
              <button key={i} className="guideBtn" onClick={() => reset(i + 1)}>
                <b>0{i + 1}</b>
                <div className="grow">
                  {s}
                  <small>
                    {
                      [
                        '시간표 배치 → 집중 → 마치기 → 14문제 입력',
                        '치과 약속 유지 → 공부 2건 이동 → 취소',
                        '바로 집중 → 빠른 메모 → 공부 기록 저장',
                      ][i]
                    }
                  </small>
                </div>
                <ChevronRight />
              </button>
            ))}
            <h3 className="spaced">예외 상태</h3>
            <div className="row wrap">
              {['빈 화면', '긴 제목과 겹침', '저장 실패'].map((s, i) => (
                <button key={s} className="outline" onClick={() => reset(i + 4)}>
                  {s}
                </button>
              ))}
            </div>
            <p className="muted shortcuts">
              N 할 일　 A 일정　 F 바로 집중　 M 메모
              <br />
              Space 정지·재개　 ? 시안 안내　 Esc 닫기
            </p>
            <button className="text" onClick={() => reset(0)}>
              <RotateCcw />
              기본 시안으로 초기화
            </button>
          </>
        )
      case 'task':
        return (
          <form onSubmit={submit(() => addTask(title, true))}>
            <label>
              할 일
              <input
                data-first
                required
                value={title}
                placeholder="예) NCS 수리능력 20문제"
                onChange={(e) => setTitle(e.target.value)}
              />
            </label>
            {classification}
            <footer>
              <button
                type="button"
                className="outline"
                disabled={!title.trim()}
                onClick={() => {
                  addTask(title)
                  close()
                }}
              >
                목록에만 추가
              </button>
              <button className="solid" disabled={!title.trim()}>
                추가하고 배치 <ArrowRight />
              </button>
            </footer>
          </form>
        )
      case 'place':
      case 'event':
        return (
          <form onSubmit={submit(commitBlock)}>
            {modal === 'event' ? (
              <>
                <label>
                  일정 제목
                  <input
                    data-first
                    placeholder="일정 입력"
                    value={b.title}
                    onChange={(e) => updateBlock({ title: e.target.value })}
                  />
                </label>
                <label className="row">
                  <input
                    type="checkbox"
                    checked={b.fixed}
                    onChange={(e) =>
                      updateBlock({ fixed: e.target.checked, kind: e.target.checked ? '약속' : '생활' })
                    }
                  />
                  고정 약속으로 잠그기
                </label>
              </>
            ) : (
              <h3>{b.title}</h3>
            )}
            {dateFields}
            {!!overlaps.length && warning(overlaps.map((x) => x.title).join(', ') + ' 일정과 겹칩니다.')}
            {modal === 'event' &&
              b.fixed &&
              b.day === 0 &&
              b.start >= now &&
              b.start < b.end &&
              b.title.trim() &&
              overlaps.length > 0 && (
                <button type="button" className="text" onClick={() => show('shift')}>
                  남은 공부 재배치 미리보기 <ArrowRight />
                </button>
              )}
            {error && warning(error)}
            {actions(modal === 'event' ? '일정 추가' : '시간표에 배치', !b.title.trim() || !!overlaps.length)}
          </form>
        )
      case 'detail':
        return (
          <>
            <div className="row">
              <SymbolMark kind={b.kind} />
              <h3>{b.title}</h3>
            </div>
            <p>
              {dayTitle(b.day)}　{range(b)}　·　{b.fixed ? '고정 약속' : b.kind}
            </p>
            {b.original !== undefined && <p>최초 계획 {hm(b.original)}</p>}
            {!!overlaps.length && warning('다른 일정과 시간이 겹칩니다.')}
            <footer>
              {!b.fixed && (
                <>
                  <button className="outline" onClick={() => show('place')}>
                    시간 변경
                  </button>
                  {startBtn(b, true)}
                </>
              )}
              {b.fixed && (
                <button className="solid" onClick={close}>
                  <LockKeyhole />
                  확인
                </button>
              )}
            </footer>
          </>
        )
      case 'shift': {
        const changed =
          proposed?.filter((x) => blocks.some((y) => x.id === y.id && x.start !== y.start)) || []
        const locked = overlaps.some(
          (x) => x.fixed || x.start < now || x.kind === '생활' || (x.task && x.task === session?.task),
        )
        const liveMoved = changed.some(
          (x) => session && (x.task ? x.task === session.task : x.title === session.title),
        )
        return (
          <form
            onSubmit={submit(() => {
              if (proposed) {
                setUndo(blocks)
                setBlocks(proposed)
                link(undefined)
                guide(0)
                go(0, 0)
                flash('고정 약속을 유지하고 ' + changed.length + '건을 이동했습니다.')
              }
            })}
          >
            <label>
              새 고정 약속
              <input required value={b.title} onChange={(e) => updateBlock({ title: e.target.value })} />
            </label>
            {dateFields}
            {b.day !== 0 || b.start < now || b.end <= b.start ? (
              warning('시안은 오늘 09:15 이후의 외출만 지원합니다.')
            ) : locked || liveMoved ? (
              warning('고정 약속, 휴식 또는 진행 중인 일정은 옮길 수 없습니다.')
            ) : !proposed ? (
              warning('오늘 안에 배치할 시간이 부족합니다.')
            ) : (
              <>
                <small>변경 미리보기</small>
                {daily
                  .filter((x) => x.fixed)
                  .map((x) => (
                    <div className="shiftRow" key={x.id}>
                      <LockKeyhole />
                      {x.title}
                      <span>{range(x)} 유지</span>
                    </div>
                  ))}
                {changed.map((x) => (
                  <div className="shiftRow" key={x.id}>
                    {x.title}
                    <span>
                      {hm(blocks.find((y) => y.id === x.id)!.start)} <MoveRight /> {hm(x.start)}
                    </span>
                  </div>
                ))}
                {!changed.length && <p>겹쳐서 이동할 공부 일정이 없습니다.</p>}
              </>
            )}
            {actions(
              '외출 추가 및 적용',
              !proposed ||
                locked ||
                !!liveMoved ||
                b.day !== 0 ||
                b.start < now ||
                b.end <= b.start ||
                !b.title.trim(),
            )}
          </form>
        )
      }
      case 'memo':
        return (
          <form onSubmit={submit(saveNote)}>
            {active && (
              <small>
                {session.title} · {clock} · {running ? '집중 유지 중' : '일시정지'}
              </small>
            )}
            <textarea
              data-first
              rows={6}
              placeholder="기억할 내용을 적어 두세요."
              value={memo}
              onChange={(e) => setMemo(e.target.value)}
              onKeyDown={(e) => {
                if (e.ctrlKey && e.key === 'Enter' && !e.nativeEvent.isComposing && memo.trim()) {
                  e.preventDefault()
                  saveNote()
                }
              }}
            />
            {error ? warning(error) : <small>Ctrl + Enter로 저장</small>}
            {actions(error ? '다시 시도' : '메모 저장', !memo.trim())}
          </form>
        )
      case 'read':
        return (
          <>
            <small>
              {dayTitle(note.day)} {note.session ? '· 집중 중 작성' : ''}
            </small>
            <p className="bodyText">{note.text}</p>
            <footer>
              <button className="outline" onClick={() => inputTask(note.text.split('\n')[0])}>
                <Plus />할 일로 만들기
              </button>
            </footer>
          </>
        )
      case 'finish':
        return (
          <form onSubmit={submit(saveFocus)}>
            <div className="notice">
              <Timer />
              실제 집중 {period(elapsed)} · 휴식 제외
            </div>
            <label>
              기록 제목
              <input value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
            {classification}
            {remaining ? (
              <>
                <label>
                  이번에 푼 문제 수 (남은 {remaining}문제)
                  <input
                    data-first
                    type="number"
                    min="0"
                    max={remaining}
                    value={qty}
                    placeholder={scenario === 1 ? '14' : '0'}
                    onChange={(e) => setQty(e.target.value)}
                  />
                </label>
                {Number(qty) > 0 && Number(qty) < remaining && (
                  <p className="notice">
                    내일 {(task?.qty || 0) + Number(qty) + 1}번부터 · 남은 {remaining - Number(qty)}문제
                  </p>
                )}
              </>
            ) : (
              <>
                <label>
                  다음 시작점
                  <input
                    value={next}
                    onChange={(e) => setNext(e.target.value)}
                    placeholder="예) 4장 연습문제부터"
                  />
                </label>
                {task && (
                  <label className="row">
                    <input type="checkbox" checked={done} onChange={(e) => complete(e.target.checked)} />할 일
                    완료
                  </label>
                )}
              </>
            )}
            {actions(remaining && +qty > 0 && +qty < remaining ? '저장하고 내일 이어서' : '기록 저장')}
          </form>
        )
      case 'record':
        return (
          <>
            <h3>{entry.title}</h3>
            <p>
              {dayTitle(entry.day)} · {entry.kind} · {period(entry.seconds)}
            </p>
            {!!entry.qty && <p>{entry.qty}문제 완료</p>}
            {entry.next && <p>다음 시작점 · {entry.next}</p>}
            {notes
              .filter((n) => n.session === entry.id)
              .map((n) => (
                <p className="bodyText" key={n.id}>
                  {n.text}
                </p>
              ))}
          </>
        )
    }
  }

  const move = (n: number) => go(view, view === 1 ? day + 7 * n : view === 2 ? stepMonth(day, n) : day + n)
  const dateNav = [0, 1, 2, 6].includes(view)
  const pick = (d: number, chosen?: boolean) => (chosen ? go(0, d) : setMonth(d))
  const themeButton = (
    <button title={dark ? '라이트 테마' : '다크 테마'} onClick={() => setDark(!dark)}>
      {dark ? <Sun size={20} /> : <Moon size={19} />}
    </button>
  )
  const miniView = (
    <section className="mini" aria-label="미니 타이머">
      <header>
        <button
          onClick={() =>
            mainAction(() => {
              setMini(false)
              go(3)
            })
          }
        >
          <Maximize2 />
          POP · {session?.title || '집중'}
        </button>
        <div className="row">
          {!popup && (
            <button title="별도 창으로 분리" onClick={popOut}>
              <ExternalLink />
            </button>
          )}
          <button title="미니 창 닫기" onClick={() => setMini(false)}>
            <X />
          </button>
        </div>
      </header>
      <strong>{clock}</strong>
      <div className="row">
        {focusTools}
        <button title="미니 창 빠른 메모" onClick={() => mainAction(inputMemo)}>
          <SquarePen />
        </button>
      </div>
    </section>
  )
  return (
    <div className={'shell ' + (dark ? 'dark' : '') + (menu ? ' open' : '')}>
      {menu && <button className="scrim" title="메뉴 닫기" onClick={() => setMenu(false)} />}
      <aside className="sidebar">
        <Brand />
        <nav>
          {nav.map((label, i) => {
            const Icon = icons[i]
            return (
              <button
                key={i}
                title={label}
                className={view === i ? 'active' : ''}
                onClick={() => go(i, i === 0 ? 0 : day)}
              >
                <Icon size={20} />
                <span>{label}</span>
                {i === 3 && active && <small>{clock}</small>}
              </button>
            )
          })}
        </nav>
        <Calendar small day={month} go={pick} list={blocks} />
        <div className="bottom">
          <button
            className="guide"
            title="시안 둘러보기 (?)"
            onClick={() => {
              setMenu(false)
              show('guide')
            }}
          >
            <FlaskConical />
            <span>시안 둘러보기</span>
          </button>
          {themeButton}
        </div>
      </aside>
      <main ref={main}>
        <div className="inner">
          <header className="topbar">
            <div className="row">
              <button className="menuBtn" title="탐색 메뉴" onClick={() => setMenu(true)}>
                <Menu />
              </button>
              <h1>{view === 0 && day !== 0 ? '하루 일정' : nav[view]}</h1>
              {dateNav && (
                <div className="dateBar">
                  <button title="이전" onClick={() => move(-1)}>
                    <ChevronLeft />
                  </button>
                  <b>
                    {dayDate(day).getUTCFullYear()}년 {dayDate(day).getUTCMonth() + 1}월
                    {view !== 2 && ' ' + dayDate(day).getUTCDate() + '일 ' + weekdays[wd(day)] + '요일'}
                  </b>
                  <button title="다음" onClick={() => move(1)}>
                    <ChevronRight />
                  </button>
                  {day !== 0 && (
                    <button className="jump" onClick={() => go(view, 0)}>
                      오늘
                    </button>
                  )}
                </div>
              )}
            </div>
            <div className="row topActions">
              {active && view !== 3 && (
                <button className="live" onClick={() => go(3)}>
                  <Timer />
                  {clock}
                </button>
              )}
              {memoBtn}
              <button className="solid" title="일정 추가 (A)" onClick={addEvent}>
                <Plus />
                일정 추가
              </button>
            </div>
          </header>
          {view === 0 && (
            <div className="summary">
              <div className="row">
                <Clock3 />
                {day === 0 ? '09:15' : '일정 ' + daily.length + '개'}
                <i />
                {appointment ? (
                  <span>
                    다음 약속 <b>{appointment.title}</b>{' '}
                    {day === 0
                      ? period((appointment.start - now) * 60).trim() + ' 후'
                      : hm(appointment.start)}
                  </span>
                ) : (
                  '남은 고정 약속 없음'
                )}
              </div>
              <button onClick={() => go(6)}>
                <ChartColumn /> {day === 0 ? '오늘 ' : ''}순공{' '}
                <b>{studied.length ? period(total(studied)) : '기록 없음'}</b>
                <ChevronRight />
              </button>
            </div>
          )}
          {view === 0 && schedule()}
          {view === 1 && timetable()}
          {view === 2 && (
            <>
              <header className="viewHead">
                <select aria-label="분류 필터" value={filter} onChange={(e) => setFilter(e.target.value)}>
                  {['전체', ...types].map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
                <button className="outline" onClick={() => go(1)}>
                  <CalendarRange />
                  주간 보기
                </button>
              </header>
              <Calendar
                day={day}
                go={pick}
                list={blocks.filter((x) => filter === '전체' || x.kind === filter)}
              />
            </>
          )}
          {view === 3 && focus()}
          {view === 4 && studies()}
          {view === 5 && noteView()}
          {view === 6 && journal()}
        </div>
      </main>
      {mini &&
        (popup
          ? createPortal(
              <div className={'shell popout ' + (dark ? 'dark' : '')}>{miniView}</div>,
              popup.document.body,
            )
          : miniView)}
      {modal && (
        <Modal name={names[modal]} key={modal} close={close}>
          {dialog()}
        </Modal>
      )}
      {msg && !modal && (
        <div className="toast" role="status">
          {msg}
          <button title="알림 닫기" onClick={() => notify('')}>
            <X />
          </button>
        </div>
      )}
    </div>
  )
}
createRoot(document.querySelector('#root')!).render(<App />)
