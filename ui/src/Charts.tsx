import { useState, useMemo, useRef } from 'react'
import type { Snapshot } from './editor'
import { daily, type Slice } from './intervals'
import { sum, groups, type Report, weekOf } from './metrics'
import { local, pad, shift } from './plan'
import { active, progressFor } from './study'
import { localStamp } from './time'

export type Drill = (label: string, rows: Slice[], day?: string) => void
export type Format = (ms: number) => string
type Chart = { fmt: Format; drill: Drill }
export const short = (day: string) => Number(day.slice(5, 7)) + '/' + Number(day.slice(-2))
const weekdays = '일월화수목금토'
export const weekday = (day: string) => weekdays[local(day).getDay()]
export function Bars({ report, fmt, drill }: Chart & { report: Report }) {
  const rows = report.rows
  const [selected, pick] = useState('')
  const current = rows.find((d) => d.day === selected)
  const peak = Math.max(1, ...rows.map((r) => Math.max(r.plan, r.total)))
  const caption = (r: (typeof rows)[number]) =>
    short(r.day) +
    ' ' +
    weekday(r.day) +
    '　계획 ' +
    fmt(r.plan) +
    ' · 집중 ' +
    fmt(r.total) +
    ' · 초과 ' +
    fmt(r.extra)
  return (
    <div className="barArea">
      <header>
        <h2>계획과 실제 집중</h2>
        <div className="barKey">
          <i />
          계획
          <i />
          실제
        </div>
      </header>
      <div className="chartScroll">
        <div className={'barGrid ' + (rows.length > 7 ? 'monthly' : '')}>
          {rows.map((r, i) => (
            <button
              key={r.day}
              aria-label={caption(r)}
              onFocus={() => pick(r.day)}
              onMouseEnter={() => pick(r.day)}
              onClick={() => drill(caption(r), r.slices, r.day)}
            >
              {rows.length <= 7 && <small>{r.total ? fmt(r.total) : '–'}</small>}
              <span>
                <i style={{ height: (100 * r.plan) / peak + '%' }} />
                <i style={{ height: (100 * r.total) / peak + '%' }} />
              </span>
              <small>{rows.length <= 7 ? short(r.day) + ' ' + weekday(r.day) : i % 2 ? '' : i + 1}</small>
            </button>
          ))}
        </div>
      </div>
      <div className="chartCaption">
        {current ? caption(current) : '막대를 선택하면 날짜별 계획과 집중 기록을 볼 수 있습니다.'}
      </div>
    </div>
  )
}

export function Distribution({ data, report, fmt, drill }: Chart & { data: Snapshot; report: Report }) {
  const [group, change] = useState<'subjectId' | 'activityId' | 'studyId'>('subjectId')
  const by = data.display.studyHidden ? 'activityId' : group
  const books = by === 'studyId'
  const lib = data.study
  const parts = useMemo(() => {
    const slices = books
      ? report.slices.filter((s) => lib.entries[s.record.studyId]?.kind === 'book')
      : report.slices
    return Array.from(
      groups(slices, (s) => s.record[by] || s.record.activityId),
      ([id, rows]) => {
        const node = lib.entries[id]
        const name = node ? node.name + (!active(lib, id) ? ' (보관)' : '') : '미분류'
        return { name, rows, id, ms: sum(rows), color: node?.color || '#949b97', node }
      },
    ).sort((a, b) => b.ms - a.ms)
  }, [report, lib, by, books])
  const total = parts.reduce((s, r) => s + r.ms, 0)
  let offset = 0
  return (
    <div className="statPanel">
      <header>
        <h2>집중 비중</h2>
        {!data.display.studyHidden && (
          <div className="toggle">
            {(['subjectId', 'activityId', 'studyId'] as const).map((key, i) => (
              <button key={key} aria-pressed={group === key} onClick={() => change(key)}>
                {['과목', '활동', '교재'][i]}
              </button>
            ))}
          </div>
        )}
      </header>
      <div className="ringGroup">
        <div className="statRing">
          <svg viewBox="0 0 120 120" aria-hidden="true">
            <circle cx="60" cy="60" r="50" fill="none" stroke="var(--sub)" strokeWidth="15" />
            {parts.map((p) => {
              const pct = (p.ms / total) * 100
              const start = offset
              offset += pct
              return (
                <circle
                  key={p.id}
                  cx="60"
                  cy="60"
                  r="50"
                  pathLength="100"
                  transform="rotate(-90 60 60)"
                  fill="none"
                  stroke={p.color}
                  strokeWidth="15"
                  strokeDasharray={pct + ' ' + (100 - pct)}
                  strokeDashoffset={-start}
                  onClick={() => drill(p.name, p.rows)}
                />
              )
            })}
          </svg>
          <span>
            <small>{books ? '교재 집중' : '전체 집중'}</small>
            <b>{fmt(total)}</b>
          </span>
        </div>
        <div className="statLegend">
          {!parts.length && <small>이 기간에 집계할 기록이 없습니다.</small>}
          {parts.map((p) => {
            const progress =
              books &&
              progressFor(
                [
                  ...new Set(
                    p.rows
                      .filter((s) => s.day === localStamp(s.record.spans[0]).slice(0, 10))
                      .map((s) => s.record),
                  ),
                ],
                p.node,
              )
            return (
              <button key={p.id} onClick={() => drill(p.name, p.rows)}>
                <i style={{ background: p.color }} />
                <span>
                  {p.name}
                  {progress && (
                    <small>
                      고유 {progress.unique}
                      {p.node.unit} · 누적 {progress.amount}
                      {p.node.unit}
                    </small>
                  )}
                </span>
                <b>{fmt(p.ms)}</b>
                <small>{((100 * p.ms) / total).toFixed(1)}%</small>
              </button>
            )
          })}
        </div>
      </div>
      {by === 'subjectId' && <small>과목이 없는 기록은 활동 이름으로 표시합니다.</small>}
      {books && <small>수행량과 고유 범위는 기간 안에 시작한 원본 기록을 기준으로 합니다.</small>}
    </div>
  )
}

export function Hours({ report, fmt, drill }: Chart & { report: Report }) {
  const byHour = groups(report.slices, (s) => s.hour)
  const [hour, focus] = useState<number>()
  const values = Array.from({ length: 24 }, (_, i) => sum(byHour.get(i) ?? []))
  const max = Math.max(1, ...values)
  const desc = (i: number) => pad(i) + ':00 – ' + pad(i + 1) + ':00 · ' + fmt(values[i])
  return (
    <div className="statPanel">
      <header>
        <h2>시간대별 집중량</h2>
        <small>기록 당시 현지 시각</small>
      </header>
      <div className="chartScroll">
        <div className="barGrid hourly">
          {values.map((v, i) => (
            <button
              key={i}
              aria-label={desc(i)}
              onFocus={() => focus(i)}
              onMouseEnter={() => focus(i)}
              onClick={() => drill(desc(i), byHour.get(i) ?? [])}
            >
              <span>
                <i style={{ height: (100 * v) / max + '%' }} />
              </span>
              <small>{i % 3 === 0 ? pad(i) : ''}</small>
            </button>
          ))}
        </div>
      </div>
      <div className="chartCaption">
        {hour !== undefined
          ? desc(hour)
          : report.total
            ? '가장 많이 집중한 시간　' + desc(values.indexOf(max))
            : '집중 기록 없음'}
      </div>
    </div>
  )
}

export function Heatmap({
  data,
  fmt,
  drill,
  anchor,
  today,
}: Chart & { data: Snapshot; anchor: string; today: string }) {
  const [pure, toggle] = useState(false)
  const study = pure && !data.display.studyHidden
  const start = data.display.weekStart
  const first = shift(anchor, -11, true)
  const last = shift(shift(anchor, 1, true), -1)
  const base = weekOf(first, start)
  const [hover, pick] = useState('')
  const [cursor, set] = useState('')
  const grid = useRef<HTMLDivElement>(null)
  const focus = cursor >= first && cursor <= last ? cursor : anchor
  const view = useMemo(() => {
    const cells = []
    for (let i = 0; i < 378; i++) {
      const day = shift(base, i)
      if (day > last) break
      const bucket = daily(data.records, day)
      const ms = (study ? bucket?.study : bucket?.total) ?? 0
      const level = ms >= 14400000 ? 4 : ms >= 7200000 ? 3 : ms >= 3600000 ? 2 : ms ? 1 : day > today ? -1 : 0
      cells.push({
        day,
        level,
        ms,
        desc:
          day +
          ' (' +
          weekday(day) +
          ') · ' +
          (level === -1 ? '미래' : !bucket ? '기록 없음' : (study ? '순공 ' : '전체 집중 ') + fmt(ms)),
      })
    }
    return cells
  }, [base, last, today, study, data.records, fmt])
  const selected = view.find((c) => c.day === hover) ?? view.find((c) => c.day === focus)
  const count = view.filter((c) => c.day >= first && c.ms).length
  return (
    <div className="statPanel year">
      <header>
        <h2>집중 달력</h2>
        {!data.display.studyHidden && (
          <div className="toggle">
            <button aria-pressed={!study} onClick={() => toggle(false)}>
              전체 집중
            </button>
            <button aria-pressed={study} onClick={() => toggle(true)}>
              순공
            </button>
          </div>
        )}
      </header>
      <div className="yearRange">
        {first} – {last}　·　집중한 날 <b>{count}일</b>
      </div>
      <div className="chartScroll">
        <div
          className="heatGrid"
          ref={grid}
          style={{ gridTemplateColumns: '1.6em repeat(' + Math.ceil(view.length / 7) + ',minmax(0,1fr))' }}
        >
          {Array.from({ length: 7 }, (_, i) => (
            <small key={i} style={{ gridColumn: 1, gridRow: i + 2 }}>
              {weekdays[(i + start) % 7]}
            </small>
          ))}
          {view.map(({ day, level, desc }, i) => {
            const col = 2 + Math.floor(i / 7)
            if (day < first) return null
            return (
              <div key={day} style={{ display: 'contents' }}>
                {day.endsWith('-01') && (
                  <small style={{ gridRow: 1, gridColumn: col }}>{Number(day.slice(5, 7))}월</small>
                )}
                <button
                  className={'heatCell level' + level}
                  style={{ gridRow: 2 + (i % 7), gridColumn: col }}
                  data-day={day}
                  aria-label={desc}
                  tabIndex={day === focus ? 0 : -1}
                  title={desc}
                  onMouseEnter={() => pick(day)}
                  onFocus={() => {
                    pick(day)
                    set(day)
                  }}
                  onKeyDown={(e) => {
                    const n = (
                      {
                        ArrowUp: -1,
                        ArrowDown: 1,
                        ArrowLeft: -7,
                        ArrowRight: 7,
                        Home: -i,
                        End: view.length - i - 1,
                      } as Record<string, number>
                    )[e.key]
                    if (n === undefined) return
                    e.preventDefault()
                    const target = e.key === 'Home' ? first : view[i + n]?.day
                    if (target)
                      grid.current?.querySelector<HTMLButtonElement>('[data-day="' + target + '"]')?.focus()
                  }}
                  onClick={() =>
                    drill(
                      desc,
                      (daily(data.records, day)?.slices ?? []).filter((s) => !study || s.record.studyCredit),
                      day,
                    )
                  }
                />
              </div>
            )
          })}
        </div>
      </div>
      <div className="yearLegend">
        {['미래', '0분', '1시간 미만', '1시간 이상', '2시간 이상', '4시간 이상'].map((v, i) => (
          <span key={v}>
            <i className={'heatCell level' + (i - 1)} />
            {v}
          </span>
        ))}
      </div>
      <div className="chartCaption" aria-live="polite">
        {selected?.desc}　·　방향키로 이동하고 Enter로 기록 확인
      </div>
    </div>
  )
}
