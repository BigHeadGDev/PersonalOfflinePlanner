import type { Snapshot } from './editor'
import { catalog, dateKey, shift, type Item } from './plan'
import { refs, info, noteTitle } from './notes'
import { counted, localStamp } from './time'
import { compare, dates, groups, sum } from './metrics'
import { goalsFor } from './study'

export const formats = {
  sessions: '집중 세션 CSV',
  tasks: '할 일 CSV',
  notes: '메모 Markdown',
  reviews: '회고 Markdown',
}
export type Kind = keyof typeof formats
export type Choice = { key: string; label: string; day: string }

export function choices(data: Snapshot, kind: Kind, from: string, to: string, subject: string): Choice[] {
  const inside = (day: string) => !!day && day >= from && day <= to
  if (kind === 'reviews')
    return Object.keys(data.reviews)
      .filter((week) => week <= to && shift(week, 6) >= from)
      .map((week) => ({ key: week, day: week, label: '주간 회고' }))
  if (kind === 'sessions')
    return data.records
      .filter((r) => counted(r) && (!subject || r.subjectId === subject))
      .map((r) => ({ key: r.id, label: r.title, day: localStamp(r.spans[0]).slice(0, 10) }))
      .filter((r) => inside(r.day))
      .sort((a, b) => b.day.localeCompare(a.day))
  const db = catalog(data.items)
  const belongs = (id: string) => id === subject || data.study.entries[id]?.parent === subject
  const linked = (i?: Item) => i && belongs(i.studyId || db.parent(i)?.studyId || '')
  const sessions = new Set(data.records.filter((r) => r.subjectId === subject).map((r) => r.id))
  const match = (i: Item) =>
    linked(i) ||
    refs(i).some((r) =>
      r.kind === 'study'
        ? belongs(r.id)
        : r.kind === 'item'
          ? linked(db.byId.get(r.id)?.value)
          : sessions.has(r.id),
    )
  const placed = new Map<string, string>()
  for (const i of db.events) {
    if (
      i.link &&
      i.start.slice(0, 10) <= to &&
      (i.allDay ? i.end >= from : i.end > from + 'T00:00') &&
      (!subject || linked(i)) &&
      !placed.has(i.link)
    )
      placed.set(i.link, i.start.slice(0, 10) < from ? from : i.start.slice(0, 10))
  }
  const out: Choice[] = []
  for (const e of data.items) {
    const i = e.value
    if (i.deleted) continue
    if (i.kind === 'note' && kind === 'notes') {
      const meta = info(i)
      if (meta.sensitive || meta.excluded || (subject && !match(i))) continue
      const day = dateKey(new Date(e.updated))
      if (inside(day)) out.push({ key: i.id, day, label: noteTitle(i) })
    } else if (i.kind === 'task' && kind === 'tasks') {
      if (subject && !linked(i) && !placed.has(i.id)) continue
      const due = i.start.slice(0, 10)
      const day = inside(due)
        ? due
        : placed.get(i.id) || (!due && e.created ? dateKey(new Date(e.created)) : '')
      if (inside(day)) out.push({ key: i.id, label: i.title, day })
    }
  }
  return out.sort((a, b) => b.day.localeCompare(a.day))
}

// The summary request carries no user names, IDs, free text or dates.
export function weeklyNumbers(data: Snapshot, week: string, classified: boolean, includeDays: boolean) {
  const report = compare(catalog(data.items), data.history, data.records, dates(week, '주간', 1))
  const goal = goalsFor(data.study, week).find((g) => !g.subject)
  return {
    plan: report.plan,
    credit: report.credited,
    focus: report.total,
    study: report.study,
    completed: report.tasks.filter((t) => t.status === 'done').length,
    tasks: report.tasks.length,
    goal: goal ? goal.value * 60000 : null,
    extra: report.extra,
    outside: sum(report.unplanned),
    groups: classified
      ? [...groups(report.slices, (s) => s.record.subjectId || s.record.activityId).values()].map(sum)
      : [],
    days: includeDays ? report.rows.map((r) => r.total) : [],
  }
}
