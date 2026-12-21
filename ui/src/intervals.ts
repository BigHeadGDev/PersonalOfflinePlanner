import type { Log } from './time'

export type Slice = { record: Log; day: string; hour: number; ms: number }
type Bucket = { slices: Slice[]; total: number; study: number; byRecord: Map<string, number> }
export const counted = (r: Log) => !r.deleted && r.mode !== 'countdown'
const cache = new WeakMap<Log[], ReturnType<typeof indexSpans>>()
const hourMs = 3600000

// Resolve overlaps on the absolute timeline before projecting each surviving
// interval into its recorded local hour. Ties are independent of DB row order.
function indexSpans(records: Log[]) {
  const days = new Map<string, Bucket>()
  const subjects = new Map<string, number>()
  const intervals = records.filter(counted).flatMap((record) => record.spans.map((s) => ({ ...s, record })))
  intervals.sort((a, b) => a.start - b.start || a.record.id.localeCompare(b.record.id))
  let through = 0
  for (const { start, ms, offset, record } of intervals) {
    const from = Math.max(start, through)
    through = Math.max(through, start + ms)
    if (from >= through) continue
    const id = record.subjectId
    if (id) subjects.set(id, (subjects.get(id) ?? 0) + through - from)
    for (let t = from + offset * 60000, end = through + offset * 60000; t < end; ) {
      const stop = Math.min(end, (Math.floor(t / hourMs) + 1) * hourMs)
      const stamp = new Date(t),
        day = stamp.toISOString().slice(0, 10)
      let bucket = days.get(day)
      if (!bucket) {
        bucket = { slices: [], total: 0, study: 0, byRecord: new Map() }
        days.set(day, bucket)
      }
      const length = stop - t
      bucket.slices.push({ record, day, hour: stamp.getUTCHours(), ms: length })
      bucket.total += length
      if (record.studyCredit) bucket.study += length
      bucket.byRecord.set(record.id, (bucket.byRecord.get(record.id) ?? 0) + length)
      t = stop
    }
  }
  return { days, subjects }
}

export function indexFor(records: Log[]) {
  let index = cache.get(records)
  if (!index) {
    index = indexSpans(records)
    cache.set(records, index)
  }
  return index
}
export const daily = (logs: Log[], day: string) => indexFor(logs).days.get(day)
export const actual = (logs: Log[], day: string) => daily(logs, day)?.total ?? 0
export const studyTime = (logs: Log[], day: string) => daily(logs, day)?.study ?? 0
