import { useEffect, useRef, type ReactNode } from 'react'
import {
  BookOpen,
  Brain,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Coffee,
  GraduationCap,
  LockKeyhole,
  NotebookPen,
  X,
  Clock3,
  Languages,
} from 'lucide-react'
import { dayDate, dayTitle, wd, weekdays, range, palette, type Block, type Kind } from './data'

export function Brand() {
  return (
    <div className="brand">
      <svg viewBox="0 0 40 40" width="37" height="37" aria-hidden>
        <rect x="1" y="1" width="38" height="38" rx="12" fill="var(--solid)" />
        <path
          d="M12 29V11h10a6 6 0 010 12h-4"
          stroke="#fffef4"
          strokeWidth="4.3"
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
        <path
          d="M18 29l3 3 7-8"
          transform="translate(2 -1)"
          stroke="#c4e88a"
          strokeWidth="3.6"
          strokeLinecap="round"
          fill="none"
        />
      </svg>
      <b>POP</b>
    </div>
  )
}

export function Hills() {
  const trees = (x: number, y: number, n: number, color: string, size: number) =>
    Array.from({ length: n }, (_, i) => {
      const h = (0.4 + (0.55 * ((i * 13 + 3) % 19)) / 19) * size
      return (
        <path
          key={i}
          fill={color}
          transform={
            'translate(' + (x + i * 5) + ' ' + (y - i * 1.1 + Math.sin(i * 0.52) * 3) + ') scale(' + h + ')'
          }
          d="M0 -1L-.12 -.68H-.075L-.18 -.44H-.11L-.24 -.15H-.05V0H.05V-.15H.24L.11 -.44H.18L.075 -.68H.12Z"
        />
      )
    })
  return (
    <svg className="hills" viewBox="0 0 400 210" preserveAspectRatio="none" aria-hidden>
      <circle cx="308" cy="83" r="31" fill="var(--sun)" />
      <g stroke="var(--fir)" strokeWidth="1.4" opacity=".8" fill="none" strokeLinecap="round">
        <path d="M232 63q6 -1 9 4q1 -5 7 -6M255 51q4 -1 6 3q2 -4 6 -4M264 72q4 -1 6 3q2 -4 6 -4" />
      </g>
      <path d="M60 199Q145 141 192 139T302 106T400 84V210H60Z" fill="var(--far)" />
      <path d="M135 210Q195 152 256 145C318 139 328 120 357 115L400 101V210Z" fill="var(--mid)" />
      <path d="M40 175Q125 145 204 163T400 172V210H40Z" fill="var(--low)" />
      {trees(201, 199, 45, 'var(--pine)', 34)}
      <path d="M130 210Q184 195 245 184T400 148V210Z" fill="var(--pine)" />
      {trees(284, 211, 30, 'var(--fir)', 65)}
      <path d="M235 210Q315 203 400 170V210Z" fill="var(--fir)" />
    </svg>
  )
}
export function SymbolMark({ kind }: { kind: Kind }) {
  const Icon = {
    NCS: Brain,
    영어: Languages,
    전공: BookOpen,
    생활: Coffee,
    약속: CalendarDays,
    미분류: GraduationCap,
  }[kind]
  return (
    <span className={'symbol ' + palette[kind]}>
      <Icon size={20} />
    </span>
  )
}
export function monthGrid(day: number) {
  const date = dayDate(day)
  const first = day - date.getUTCDate() + 1
  const days = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + 1, 0)).getUTCDate()
  return Array.from({ length: Math.ceil((wd(first) + days) / 7) * 7 }, (_, i) => first - wd(first) + i)
}
export function stepMonth(day: number, n: number) {
  const d = dayDate(day)
  d.setUTCDate(1)
  d.setUTCMonth(d.getUTCMonth() + n)
  return day + (d.getTime() - dayDate(day).getTime()) / 86400000
}
export function Calendar({
  day,
  go,
  list,
  small = false,
}: {
  day: number
  go: (day: number, pick?: boolean) => void
  list: Block[]
  small?: boolean
}) {
  const days = monthGrid(day)
  return (
    <div className={small ? 'smallCal' : 'largeCal'}>
      {small && (
        <header>
          <b>
            {dayDate(day).getUTCFullYear()}년 {dayDate(day).getUTCMonth() + 1}월
          </b>
          <div className="row">
            <button title="이전 달" onClick={() => go(stepMonth(day, -1))}>
              <ChevronLeft />
            </button>
            <button title="다음 달" onClick={() => go(stepMonth(day, 1))}>
              <ChevronRight />
            </button>
          </div>
        </header>
      )}
      <div className="monthGrid">
        {weekdays.map((w) => (
          <span className="dow" key={w}>
            {w}
          </span>
        ))}
        {days.map((d) => {
          const bs = list.filter((b) => b.day === d).sort((a, b) => a.start - b.start)
          return (
            <button
              className={
                (d === 0 ? 'today ' : '') +
                (d === day ? 'selected ' : '') +
                (dayDate(d).getUTCMonth() !== dayDate(day).getUTCMonth() ? 'other' : '')
              }
              key={d}
              onClick={() => go(d, true)}
              aria-label={dayTitle(d) + ' 일정 ' + bs.length + '개'}
            >
              <span className="dateNo">{dayDate(d).getUTCDate()}</span>
              {small
                ? !!bs.length && <i />
                : bs.slice(0, 3).map((b) => (
                    <span
                      key={b.id}
                      className={'monthBlock ' + palette[b.kind]}
                      title={range(b) + ' ' + b.title}
                    >
                      {b.fixed && <LockKeyhole size={11} />} {b.title}
                    </span>
                  ))}
              {!small && bs.length > 3 && <small>+{bs.length - 3}개 더 보기</small>}
            </button>
          )
        })}
      </div>
    </div>
  )
}
export function Modal({ name, close, children }: { name: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current!
    d.showModal()
    d.querySelector<HTMLElement>('[data-first]')?.focus()
    return () => d.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-label={name}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <section>
        <header>
          <h2>{name}</h2>
          <button title="닫기" onClick={close}>
            <X />
          </button>
        </header>
        {children}
      </section>
    </dialog>
  )
}
export function Empty({
  text,
  action,
  open,
  clock = false,
}: {
  text: string
  action?: string
  open?: () => void
  clock?: boolean
}) {
  return (
    <div className="empty">
      {clock ? <Clock3 size={30} /> : <NotebookPen size={30} />}
      <p>{text}</p>
      {action && (
        <button className="outline" onClick={open}>
          {action}
        </button>
      )}
    </div>
  )
}
