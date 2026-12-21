import { local, shift, onDay, type Catalog, type Item, type Movement } from './plan'
import { daily, type Slice } from './intervals'
import type { Log } from './time'

export const weekOf = (d: string, start: number) => shift(d, -((local(d).getDay() - start + 7) % 7))
export type Period = '일간' | '주간' | '월간'
export function dates(anchor: string, period: Period, start: number) {
  const first =
    period === '월간' ? anchor.slice(0, 7) + '-01' : period === '주간' ? weekOf(anchor, start) : anchor
  const n = period === '주간' ? 7 : period === '월간' ? Number(shift(shift(first, 1, true), -1).slice(-2)) : 1
  return Array.from({ length: n }, (_, i) => shift(first, i))
}
export const sum = (rows: { ms: number }[]) => rows.reduce((v, s) => v + s.ms, 0)
export function groups<T>(rows: Slice[], key: (r: Slice) => T) {
  const out = new Map<T, Slice[]>()
  for (const s of rows) {
    const id = key(s)
    const list = out.get(id)
    if (list) list.push(s)
    else out.set(id, [s])
  }
  return out
}

function clip(start: string, end: string, day: string) {
  if (start.length !== 16 || start >= day + 'T24:00' || end <= day + 'T00:00') return 0
  const base = Date.parse(day + 'T00:00Z')
  return Math.max(
    0,
    Math.min(base + 86400000, Date.parse(end + 'Z')) - Math.max(base, Date.parse(start + 'Z')),
  )
}
// A standalone locked appointment has no focus budget unless explicitly
// connected to work. Before v8 the movement log only retained times.
function focusPlan(i: Item) {
  return !i.fixed || !!(i.link || i.studyId)
}
export function compare(db: Catalog, history: Record<string, Movement[]>, logs: Log[], days: string[]) {
  const begin = days[0],
    end = days.at(-1)!
  const within = (i: { start: string; end: string }) =>
    i.start.slice(0, 10) <= end && i.end.slice(0, 10) >= begin
  const eventsInRange = db.events.filter((i) => within(i) && !['cancel', 'archive'].includes(i.status))
  const due = db.tasks.filter((i) => i.start.slice(0, 10) >= begin && i.start.slice(0, 10) <= end)
  const eligible = eventsInRange.filter(
    (i) => focusPlan(i) && !i.allDay && db.source(i).status !== 'hold' && i.status !== 'hold',
  )
  const initial = Array.from(db.byId.values(), (e) => e.value)
    .filter((i) => i.kind === 'event' && (history[i.id]?.[0]?.budget ?? focusPlan(i)))
    .map((i) => history[i.id]?.[0] ?? i)
    .filter(within)
  const tasks = new Map<string, Item>()
  const rows = days.map((day) => {
    const bucket = daily(logs, day)
    const slices = bucket?.slices ?? []
    const plans = new Map<string, number>()
    for (const i of eligible) {
      const ms = clip(i.start, i.end, day)
      if (ms) plans.set(i.id, ms)
    }
    const linked = groups(slices, (s) => s.record.block)
    let credited = 0,
      extra = 0,
      plan = 0
    for (const [id, length] of plans) {
      plan += length
      const actual = sum(linked.get(id) ?? [])
      credited += Math.min(actual, length)
      extra += Math.max(0, actual - length)
    }
    const unplanned = slices.filter((s) => !plans.has(s.record.block))
    const original = initial.reduce((v, i) => v + clip(i.start, i.end, day), 0)
    const events = eventsInRange.filter((i) => onDay(i, day))
    for (const i of [...due.filter((t) => onDay(t, day)), ...events.map(db.source)]) {
      if (i.kind === 'task' && !['archive', 'cancel'].includes(i.status)) tasks.set(i.id, i)
    }
    return {
      day,
      plan,
      original,
      credited,
      extra,
      events,
      plans,
      slices,
      unplanned,
      total: bucket?.total ?? 0,
      study: bucket?.study ?? 0,
    }
  })
  const slices = rows.flatMap((d) => d.slices)
  const add = (key: 'plan' | 'original' | 'total' | 'study' | 'credited' | 'extra') =>
    rows.reduce((v, d) => v + d[key], 0)
  return {
    rows,
    tasks: [...tasks.values()],
    slices,
    plan: add('plan'),
    original: add('original'),
    total: add('total'),
    study: add('study'),
    credited: add('credited'),
    extra: add('extra'),
    unplanned: rows.flatMap((d) => d.unplanned),
    unclassified: slices.filter((s) => !s.record.activityId),
  }
}
export type Report = ReturnType<typeof compare>
