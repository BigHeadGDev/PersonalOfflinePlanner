import type { Item } from './plan'
import { pad, clock, dateKey } from './plan'
import { counted } from './intervals'
export { actual, counted } from './intervals'
export type Options = {
  mode: 'pomodoro' | 'watch' | 'countdown'
  minutes: number
  short: number
  long: number
  every: number
  auto: boolean
  volume: number
  muted: boolean
  countdown: number
}
export type Span = { start: number; ms: number; offset: number }
export type Log = {
  id: string
  title: string
  task: string
  block: string
  mode: Options['mode'] | 'manual'
  spans: Span[]
  pauses: Span[]
  studyId: string
  subjectId: string
  activityId: string
  studyCredit: boolean
  studyName: string
  ranges: number[][]
  review: boolean
  position: number
  resumeAt: number
  category: string
  restMs: number
  quantity: number
  unit: string
  memo: string
  nextAuto: boolean
  next: string
  deleted: boolean
}
export type Session = {
  record: Log
  phase: 'running' | 'paused' | 'finish' | 'recovery' | 'rest' | 'restPaused' | 'ready'
  number: number
  limit: number
  elapsed: number
  reason: string
}
export type Focus = { options: Options; revision: number; session: Session | null; received: number }
export const modes = {
  pomodoro: '뽀모도로',
  watch: '순공 스톱워치',
  countdown: '카운트다운',
  manual: '수동 기록',
}
export const phases = {
  running: '집중 중',
  paused: '일시정지',
  finish: '종료',
  recovery: '복구 대기',
  rest: '휴식 중',
  restPaused: '휴식 정지',
  ready: '다음 세트',
}
export const units = ['문제', '페이지', '쪽', '강의', '단원', '단어', '개']
export const total = (spans: Span[]) => spans.reduce((n, s) => n + s.ms, 0)
export function duration(ms: number) {
  const m = Math.floor(ms / 60000),
    h = Math.floor(m / 60)
  if (!m && ms > 0) return Math.max(1, Math.floor(ms / 1000)) + '초'
  return [h && h + '시간', (!h || m % 60) && (m % 60) + '분'].filter(Boolean).join(' ')
}
export const minutes = (m: number) => duration(m * 60000)
export function digits(ms: number) {
  const n = Math.floor(ms / 1000)
  return (n >= 3600 ? pad(Math.floor(n / 3600)) + ':' : '') + pad(Math.floor(n / 60) % 60) + ':' + pad(n % 60)
}
export const localStamp = (s: Span, end = false) =>
  new Date(s.start + s.offset * 60000 + (end ? s.ms : 0)).toISOString().slice(0, 19)
export function onDate(record: Log, day: string) {
  const base = Date.parse(day + 'T00:00Z')
  return record.spans.reduce((acc, s) => {
    const a = s.start + s.offset * 60000
    return acc + Math.max(0, Math.min(base + 86400000, a + s.ms) - Math.max(a, base))
  }, 0)
}
export function elapsed(ms: number, format: 'units' | 'clock') {
  const min = Math.round(ms / 60000)
  if (ms > 0 && !min) return duration(ms)
  return format === 'clock' ? pad(Math.floor(min / 60)) + ':' + pad(min % 60) : minutes(min)
}
export function suggestion(amount: number, goal: number, unit: string) {
  if (!amount || amount >= goal) return ''
  return String(amount + 1) + (unit === '문제' ? '번 문제' : unit)
}
export function progress(records: Log[], i: Item, exclude = '') {
  const matches = records
    .filter((r) => counted(r) && r.id !== exclude && r.task === i.id && r.unit === i.unit)
    .sort((a, b) => b.spans[0].start - a.spans[0].start)
  const amount = matches.reduce((sum, r) => sum + r.quantity, 0)
  return {
    amount,
    next: matches[0]?.nextAuto ? suggestion(amount, i.goal, i.unit) : matches[0]?.next || '',
    remaining: Math.max(0, i.goal - amount),
    percent: i.goal ? Math.floor((100 * amount) / i.goal) : 0,
  }
}
export function manual(day: string): Log {
  const d = new Date()
  const end = new Date(day + 'T' + clock(d))
  const a = new Date(end.valueOf() - 1500000)
  return {
    id: crypto.randomUUID(),
    mode: 'manual',
    title: '',
    task: '',
    block: '',
    restMs: 0,
    quantity: 0,
    unit: '',
    memo: '',
    nextAuto: false,
    next: '',
    studyId: '',
    subjectId: '',
    activityId: '',
    studyCredit: false,
    studyName: '',
    ranges: [],
    review: false,
    position: 0,
    resumeAt: 0,
    category: '',
    spans: [{ start: a.valueOf(), ms: 1500000, offset: -a.getTimezoneOffset() }],
    pauses: [],
    deleted: false,
  }
}
export const today = () => dateKey(new Date())
