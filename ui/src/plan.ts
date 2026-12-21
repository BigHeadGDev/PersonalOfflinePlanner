export const kinds = { task: '할 일', event: '일정', note: '메모' }
export const statuses = { open: '진행 중', done: '완료', hold: '보류', cancel: '취소', archive: '보관' }
export const colors = { green: '녹색', blue: '청색', purple: '보라', gold: '황토', red: '적갈색' }
export type Kind = keyof typeof kinds
export type Display = {
  autoBackup: boolean
  autoKeep: number
  weekStart: number
  timeFormat: 'units' | 'clock'
  studyHidden: boolean
  trayHidden: boolean
  hourHeight: number
  firstHour: number
  lastHour: number
  size: number
  system: boolean
  collapsed: boolean
  compact: boolean
}
export type NoteRef = { kind: 'item' | 'study' | 'session'; id: string }
export type NoteInfo = { tags: string[]; refs: NoteRef[]; sensitive: boolean; excluded: boolean }
export type Item = {
  note?: NoteInfo | null
  id: string
  kind: Kind
  title: string
  body: string
  studyId: string
  category: string
  status: keyof typeof statuses
  deleted: boolean
  start: string
  end: string
  allDay: boolean
  parked: boolean
  fixed: boolean
  pin: boolean
  color: keyof typeof colors
  location: string
  url: string
  link: string
  priority: 'high' | 'normal' | 'low'
  goal: number
  unit: string
  estimate: number
  checks: { text: string; done: boolean }[]
  remind: number | null
}
export type Entry = {
  created?: string
  request?: string
  value: Item
  revision: number
  alarm: 'off' | 'pending' | 'fired' | 'read'
  due: string
  updated: string
}
export const pad = (n: number) => String(n).padStart(2, '0')
export const dateKey = (d: Date) =>
  [String(d.getFullYear()).padStart(4, '0'), pad(d.getMonth() + 1), pad(d.getDate())].join('-')
export const clock = (d: Date) => pad(d.getHours()) + ':' + pad(d.getMinutes())
export const local = (day: string) => new Date(day + 'T12:00')
export function shift(day: string, n: number, month = false) {
  const d = local(day)
  if (month) {
    d.setDate(1)
    d.setMonth(d.getMonth() + n)
  } else d.setDate(d.getDate() + n)
  return d.getFullYear() < 1 || d.getFullYear() > 9999 ? day : dateKey(d)
}
export function grid(day: string) {
  const first = day.slice(0, 7) + '-01'
  const offset = (local(first).getDay() + 6) % 7
  const end = local(first)
  end.setMonth(end.getMonth() + 1, 0)
  return Array.from({ length: Math.ceil((offset + end.getDate()) / 7) * 7 }, (_, i) =>
    shift(first, i - offset),
  )
}
export function blank(kind: Kind, day: string, task?: Item): Entry {
  const now = new Date()
  const hour = day === dateKey(now) ? Math.min(23, now.getHours() + 1) : 9
  const start = day + 'T' + pad(hour) + ':00'
  const end = new Date(start)
  end.setMinutes(end.getMinutes() + (task?.estimate || 60))
  return {
    revision: 0,
    alarm: 'off',
    due: '',
    updated: '',
    value: {
      id: crypto.randomUUID(),
      kind,
      title: task?.title || '',
      body: '',
      studyId: '',
      category: task?.category || '',
      status: 'open',
      deleted: false,
      start: kind === 'event' ? start : '',
      end: kind === 'event' ? dateKey(end) + 'T' + clock(end) : '',
      allDay: false,
      fixed: false,
      parked: false,
      pin: false,
      color: 'green',
      location: '',
      url: '',
      link: task?.id || '',
      priority: 'normal',
      goal: 0,
      unit: '',
      estimate: 0,
      checks: [],
      remind: null,
    },
  }
}
export const onDay = (i: Item, d: string) =>
  i.kind === 'event'
    ? i.start.slice(0, 10) <= d && (i.allDay ? i.end >= d : i.end > d + 'T00:00')
    : i.start.slice(0, 10) === d
export function overlap(a: Item, b: Item) {
  return (
    a.id !== b.id &&
    a.kind === 'event' &&
    b.kind === 'event' &&
    !a.allDay &&
    !b.allDay &&
    a.start < b.end &&
    a.end > b.start
  )
}
export function dday(i: Item, today: string) {
  const n = Math.round((local(i.start.slice(0, 10)).getTime() - local(today).getTime()) / 86400000)
  return n === 0 ? 'D-Day' : n > 0 ? 'D-' + n : 'D+' + -n
}
export function catalog(items: Entry[]) {
  const byId = new Map(items.map((e) => [e.value.id, e]))
  const parent = (i: Item) => byId.get(i.link)?.value
  const source = (i: Item) => (i.kind === 'event' && parent(i) && !parent(i)!.deleted ? parent(i)! : i)
  const active = items.map((e) => e.value).filter((i) => !i.deleted && !i.parked)
  const visible = active.filter((i) => !['cancel', 'archive'].includes(source(i).status))
  const tasks = active.filter((i) => i.kind === 'task')
  const events = visible.filter((i) => i.kind === 'event').sort((a, b) => a.start.localeCompare(b.start))
  const notes = active.filter((i) => i.kind === 'note')
  const label = (i: Item) => source(i).title
  return { byId, parent, source, active, visible, tasks, events, notes, label }
}
export type Pattern = { weekdays: number[]; until: string }
export type Slot = {
  series: string
  original: string
  mode: 'normal' | 'exception' | 'retired'
  pattern: Pattern
}
export type Movement = {
  budget?: boolean
  seq: number
  stamp: string
  reason: string
  start: string
  end: string
}
export type Preview = {
  title: string
  before: string
  end: string
  after: string
  finish: string
  overlaps: string[]
  late: boolean
}

// Local wall-clock arithmetic without DST offsets. These are planned minutes only.
const wall = (s: string) => Date.parse(s + 'Z')
export const lengthOf = (i: Item) => (i.allDay ? 0 : (wall(i.end) - wall(i.start)) / 60000)
export const plus = (text: string, minutes: number) =>
  new Date(wall(text) + minutes * 60000).toISOString().slice(0, 16)
export const planned = (events: Item[], id: string, exclude = '') =>
  events
    .filter((e) => e.link === id && e.id !== exclude && !e.allDay)
    .reduce((sum, e) => sum + lengthOf(e), 0)
export const exceeds = (i: Item, task?: Item) =>
  !!task?.start && i.end > (task.start.length === 10 ? task.start + 'T23:59' : task.start)
export const monday = (d: string) => shift(d, -((local(d).getDay() + 6) % 7))
export type Catalog = ReturnType<typeof catalog>
