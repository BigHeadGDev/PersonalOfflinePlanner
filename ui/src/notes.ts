import { blank, type Item, type Entry, type NoteRef, type NoteInfo } from './plan'
import type { Snapshot } from './editor'
import { ancestors, label } from './study'
import { localStamp, type Log } from './time'

export const info = (n: Item): NoteInfo => n.note ?? { tags: [], refs: [], sensitive: false, excluded: false }
export const refs = (n: Item): NoteRef[] => [
  ...(n.link ? [{ kind: 'item' as const, id: n.link }] : []),
  ...info(n).refs,
]
export const isRef = (a: NoteRef, b: NoteRef) => a.kind === b.kind && a.id === b.id
export const related = (item: Item, ref: NoteRef) => refs(item).some((r) => isRef(r, ref))
export function noteTitle(n: Item) {
  if (info(n).sensitive) return '민감한 메모'
  if (n.title.trim()) return n.title.trim()
  for (const line of n.body.split(/\r?\n/)) {
    const plain = line
      .trim()
      .replace(/^#{1,6}\s+/, '')
      .replace(/^!\[([^\]]*)\]\([^)]*\)/, '$1')
    const text = plain
      .replace(/^[。!?.\s]+/, '')
      .split(/[。!?]|[.](?:\s|$)/, 1)[0]
      .trim()
    if (text) return text.slice(0, 100)
  }
  return '제목 없는 메모'
}
export const entry = (d: Snapshot, id: string) =>
  d.items.find((e) => e.value.kind === 'note' && e.value.id === id)
export function focusRefs(d: Snapshot) {
  const s = d.focus.session?.record
  if (!s) return []
  const list: NoteRef[] = [{ id: s.id, kind: 'session' }]
  for (const id of [s.task, s.block]) if (id) list.push({ kind: 'item', id })
  if (!d.display.studyHidden)
    for (const id of new Set([s.activityId, s.subjectId, s.studyId])) if (id) list.push({ kind: 'study', id })
  return list
}
export function newNote(d: Snapshot, initial = false) {
  const n = blank('note', '2000-01-01').value
  if (initial && !entry(d, d.memo.id)) n.id = d.memo.id
  n.note = { ...info(n), refs: focusRefs(d) }
  return n
}
export function defaultNote(d: Snapshot) {
  return (
    d.items.find((e) => e.value.kind === 'note' && !e.value.deleted && !info(e.value).sensitive)?.value ??
    newNote(d, true)
  )
}
export const notesOnly = (e: Entry) => e.value.kind === 'note' && !e.value.deleted
export const sessionName = (r: Log) =>
  localStamp(r.spans[0]).slice(0, 16).replace('T', ' ') + ' · ' + r.title + (r.deleted ? ' (삭제됨)' : '')
export function refName(data: Snapshot, r: NoteRef) {
  if (r.kind === 'item') {
    const i = data.items.find((e) => e.value.id === r.id)?.value
    const task = i?.kind === 'event' && i.link ? data.items.find((e) => e.value.id === i.link)?.value : null
    return i
      ? (i.kind === 'event' ? '일정 · ' : '할 일 · ') +
          (task?.title || i.title) +
          (i.deleted ? ' (삭제됨)' : i.status === 'archive' ? ' (보관)' : '')
      : '이전 항목'
  }
  if (r.kind === 'study') {
    const n = data.study.entries[r.id]
    return (n?.name || '이전 분류') + (ancestors(data.study, r.id).some((v) => v.archived) ? ' (보관)' : '')
  }
  const log = data.records.find((v) => v.id === r.id)
  return log
    ? '집중 · ' + sessionName(log)
    : data.focus.session?.record.id === r.id
      ? '현재 집중'
      : '저장하지 않은 집중'
}
export function targets(data: Snapshot) {
  const list: { name: string; ref: NoteRef; group: string }[] = []
  for (const { value: i } of data.items)
    if (!i.deleted && i.kind !== 'note') {
      const ref: NoteRef = { kind: 'item', id: i.id }
      list.push({
        ref,
        name: (i.start ? i.start.replace('T', ' ') + ' · ' : '') + refName(data, ref),
        group: i.kind === 'event' ? '일정' : '할 일',
      })
    }
  if (!data.display.studyHidden)
    for (const n of Object.values(data.study.entries)) {
      if (ancestors(data.study, n.id).some((p) => p.archived)) continue
      list.push({ name: label(data.study, n.id), ref: { kind: 'study', id: n.id }, group: '활동·과목·교재' })
    }
  for (const r of data.records)
    if (!r.deleted)
      list.push({ name: sessionName(r), ref: { kind: 'session', id: r.id }, group: '집중 기록' })
  return list
}
