// Compile the product modules into .test/stats-js as shown in docs/STEP08.md.
const assert = require('node:assert/strict')
const { compare, dates, sum, groups } = require('../.test/stats-js/metrics')
const { catalog } = require('../.test/stats-js/plan')
const { daily, actual, studyTime, indexFor } = require('../.test/stats-js/intervals')
const { achieved, goalsFor } = require('../.test/stats-js/study')
const { elapsed } = require('../.test/stats-js/time')

const m = 60000
const mon = '2026-12-21'
const tue = '2026-12-22'
const start = Date.parse(mon + 'T00:00:00+09:00')
const span = (minute, length) => ({ start: start + minute * m, ms: length * m, offset: 540 })
const log = (id, spans, props = {}) => ({
  id,
  spans,
  mode: 'watch',
  studyCredit: true,
  activityId: 'a',
  subjectId: 's',
  ...props,
})
const logs = [
  log('a', [span(1430, 25)], { restMs: 20 * m, pauses: [span(1455, 5)] }),
  log('b', [span(1445, 20)], { studyCredit: false }),
  log('c', [span(1465, 15)], { mode: 'countdown' }),
  log('d', [span(1480, 30)], { deleted: true }),
  log('e', [span(1550, 20)], { studyCredit: false, activityId: '' }),
]
assert.equal(actual(logs, mon), 10 * m)
assert.equal(actual(logs, tue), 45 * m)
assert.equal(studyTime(logs, tue), 15 * m)
assert.equal(actual([...logs].reverse(), tue), 45 * m)
assert.equal(indexFor(logs), indexFor(logs))
assert.equal(indexFor(logs).subjects.get('s'), 55 * m)
const hours = groups(daily(logs, tue).slices, (s) => s.hour)
assert.deepEqual(
  [...hours.values()].map((g) => sum(g) / m),
  [25, 10, 10],
)
const goals = {
  goals: [
    { week: mon, kind: 'time', value: 20 },
    { week: '2026-12-28', kind: 'time', value: 100 },
  ],
}
assert.equal(goalsFor(goals, '2026-12-14').length, 0)
assert.equal(goalsFor(goals, mon)[0].value, 20)
assert.equal(achieved(goals.goals[0], mon, logs), 25 * m)
assert.equal(achieved(goals.goals[1], '2026-12-28', logs), 0)
assert.equal(dates(tue, '주간', 0)[0], '2026-12-20')
assert.equal(dates('2028-02-01', '월간', 0).length, 29)
const rounding = [log('f', [span(1, 0.4), span(3, 0.4), span(5, 0.8)])]
assert.equal(elapsed(actual(rounding, mon), 'units'), '2분')
assert.equal(elapsed(actual(rounding, mon), 'clock'), '00:02')

const task = (id, day, status) => ({ id, kind: 'task', start: day, status, title: '반복 할 일' })
const event = (id, link, day, extra = {}) => ({
  id,
  kind: 'event',
  link,
  start: day + 'T09:00',
  end: day + 'T10:00',
  status: 'open',
  ...extra,
})
const db = catalog(
  [
    task('first', mon, 'done'),
    task('second', tue, 'open'),
    event('p1', 'first', mon),
    event('p2', 'first', mon, { start: mon + 'T11:00', end: mon + 'T11:30' }),
    event('p3', 'second', tue),
    event('p4', '', mon, { status: 'cancel' }),
    event('p5', '', mon, { parked: true }),
    event('p6', '', mon, { fixed: true }),
    event('night', '', mon, { start: mon + 'T23:50', end: tue + 'T00:15' }),
  ].map((value) => ({ value })),
)
const history = { p3: [event('p3', 'second', mon)] }
const records = [
  log('r1', [span(710, 35), span(800, 45)], { block: 'p1' }),
  log('r2', [span(900, 30)], { block: 'p3' }),
  log('r3', [span(950, 20)], { block: 'p4' }),
  log('r4', [span(1430, 30)], { block: 'night' }),
]
const priorLocked = compare(db, { p6: [{ ...event('p6', '', mon), budget: true }] }, [], [mon])
assert.equal(priorLocked.original, 280 * m)
const result = compare(db, history, records, dates(mon, '주간', 1))
assert.equal(result.tasks.length, 2)
assert.equal(result.tasks.filter((t) => t.status === 'done').length, 1)
assert.deepEqual(
  result.rows.slice(0, 2).map((r) => [r.original / m, r.plan / m, r.credited / m, r.extra / m]),
  [
    [280, 100, 70, 20],
    [15, 75, 15, 5],
  ],
)
assert.equal(sum(result.unplanned), 50 * m)
assert.equal(result.total, result.credited + result.extra + sum(result.unplanned))
assert.equal(
  compare(db, {}, logs, [tue]).unclassified.reduce((s, v) => s + v.ms, 0),
  20 * m,
)
assert.equal(compare(db, {}, logs, dates('2026-12-28', '주간', 1)).total, 0)
console.log('H01–H06: time, overlap, midnight, hourly buckets, dates, rounding, goals and plan caps OK')
