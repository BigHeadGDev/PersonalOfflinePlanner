import { shift, type Item } from './plan'
import { counted, localStamp, type Log } from './time'
import { daily } from './intervals'
export { studyTime } from './intervals'
export const kinds = { activity: '활동', subject: '과목', book: '교재' }
export type NodeKind = keyof typeof kinds
export type NodeInfo = {
  id: string
  kind: NodeKind
  name: string
  parent: string
  group: string
  color: string
  archived: boolean
  credit: boolean
  unit: string
  size: number
}
export type Goal = { week: string; subject: string; kind: 'time' | 'amount'; unit: string; value: number }
export type Library = { entries: Record<string, NodeInfo>; goals: Goal[] }
export function ancestors(lib: Library, id: string) {
  const list: NodeInfo[] = []
  while (lib.entries[id]) {
    const n = lib.entries[id]
    list.unshift(n)
    id = n.parent
  }
  return list
}
export const active = (lib: Library, id: string) =>
  !!lib.entries[id] && ancestors(lib, id).every((n) => !n.archived)
export const label = (lib: Library, id: string) =>
  ancestors(lib, id)
    .map((n) => n.name)
    .join(' · ')
export function linked(item: Item | undefined, parent?: Item) {
  return item?.studyId || parent?.studyId || ''
}
export const newest = (logs: Log[]) =>
  logs.filter(counted).sort((a, b) => b.spans[0].start - a.spans[0].start)
export function recent(lib: Library, logs: Log[]) {
  const used = new Set<string>()
  return newest(logs).filter((r) => {
    if (!active(lib, r.studyId) || used.has(r.studyId)) return false
    used.add(r.studyId)
    return true
  })
}
export const locationText = (n: number, unit: string) => n + (unit === '문제' ? '번 문제' : unit)
export const rangeText = (ranges: number[][]) =>
  ranges.map(([a, b]) => (a === b ? String(a) : a + '–' + b)).join(', ')
export function parseRanges(text: string, max: number) {
  if (!text.trim()) return []
  const spans = text.split(',').map((part) =>
    part
      .trim()
      .split(/\s*[-–~～]\s*/)
      .map((v) => (/^\d+$/.test(v) ? Number(v) : 0)),
  )
  if (
    spans.length > 250 ||
    spans.some(([a, b = a, ...tail]) => tail.length || !a || b < a || b > (max || 99999999))
  )
    return null
  return spans.map(([a, b = a]) => [a, b])
}
// Merge inclusive intervals, never allocate a page-sized bitmap.
export function merge(spans: number[][]) {
  const out: number[][] = []
  for (const [a, b] of [...spans].sort((a, b) => a[0] - b[0])) {
    const last = out.at(-1)
    if (last && last[1] + 1 >= a) last[1] = Math.max(last[1], b)
    else out.push([a, b])
  }
  return out
}
export const lengthOf = (ranges: number[][]) => ranges.reduce((v, [a, b]) => v + b - a + 1, 0)
export function progressFor(logs: Log[], book: NodeInfo, exclude = '') {
  const rows = newest(logs.filter((r) => r.studyId === book.id && r.id !== exclude))
  const covered = merge(rows.flatMap((r) => r.ranges))
  const unique = lengthOf(covered)
  const point = rows.find((r) => r.position || r.ranges.length)
  const position = point?.position || point?.ranges.at(-1)?.[1] || 0
  const sequential = covered[0]?.[0] === 1 ? covered[0][1] + 1 : 1
  const latest = rows.find((r) => r.resumeAt || r.position || r.ranges.length)
  const next = latest?.resumeAt || (book.size && sequential > book.size ? 0 : sequential)
  const amount = rows.reduce((v, r) => v + r.quantity, 0)
  const review = rows.reduce((v, r) => v + (r.review ? r.quantity : 0), 0)
  return {
    rows,
    covered,
    unique,
    position,
    next,
    amount,
    review,
    percent: book.size ? Math.floor((100 * unique) / book.size) : null,
  }
}

export function goalsFor(lib: Library, week: string) {
  const effective = new Map<string, Goal>()
  for (const g of lib.goals) {
    const key = JSON.stringify([g.subject, g.kind, g.unit])
    if (g.week <= week && (!effective.has(key) || effective.get(key)!.week < g.week)) effective.set(key, g)
  }
  return [...effective.values()].filter((g) => g.value)
}
export function achieved(goal: Goal, week: string, logs: Log[]) {
  const days = Array.from({ length: 7 }, (_, i) => shift(week, i))
  if (goal.kind === 'time')
    return days.reduce((sum, d) => {
      const bucket = daily(logs, d)
      if (!bucket) return sum
      return (
        sum +
        (goal.subject
          ? bucket.slices.reduce((v, s) => (s.record.subjectId === goal.subject ? v + s.ms : v), 0)
          : bucket.study)
      )
    }, 0)
  return logs
    .filter((r) => counted(r) && (goal.subject ? r.subjectId === goal.subject : r.studyCredit))
    .reduce((sum, r) => {
      return (
        sum + (r.unit === goal.unit && days.includes(localStamp(r.spans[0]).slice(0, 10)) ? r.quantity : 0)
      )
    }, 0)
}
