import { useState, useMemo } from 'react'
import { editor, type Snapshot, type Reflection } from './editor'
import { Modal } from './Focus'
import { type Catalog, type Preview, shift, statuses } from './plan'
import { compare, dates } from './metrics'
import { elapsed } from './time'
import { goalsFor } from './study'

type Props = { data: Snapshot; db: Catalog; day: string; close: () => void }
const fields = { good: '잘된 점', delayed: '계획이 밀린 이유', adjust: '다음 주에 조정할 사항' }
const blank = (week: string): Reflection => ({ week, good: '', delayed: '', adjust: '' })
export function Weekly({ data, db, day, close }: Props) {
  const [base] = useState(data)
  const [value, set] = useState(() => base.reviews[day]?.value ?? blank(day))
  const { week } = value
  const original = base.reviews[week]
  const [request, renew] = useState(() => crypto.randomUUID())
  const [error, fail] = useState('')
  const [pending, wait] = useState(false)
  const [discard, ask] = useState('')
  const dirty = Object.keys(fields).some(
    (k) => value[k as keyof Reflection] !== (original?.value[k as keyof Reflection] ?? ''),
  )
  function go(next: string, confirmed = false) {
    if (pending) return
    if (dirty && !confirmed) {
      ask(next)
      return
    }
    if (next === 'exit') return close()
    ask('')
    fail('')
    renew(crypto.randomUUID())
    set(base.reviews[next]?.value ?? blank(next))
  }
  async function save() {
    wait(true)
    const msg = await editor.update('review', {
      epoch: base.epoch,
      revision: original?.revision ?? 0,
      request,
      value,
    })
    wait(false)
    if (msg) fail(msg)
    else close()
  }
  const goal = goalsFor(data.study, week).find((g) => !g.subject)
  const report = useMemo(
    () => compare(db, data.history, data.records, dates(week, '주간', 1)),
    [db, data.history, data.records, week],
  )
  const fmt = (n: number) => elapsed(n, data.display.timeFormat)
  return (
    <Modal label="주간 회고" close={() => go('exit')}>
      <div className="reflectionNav">
        <button className="small" onClick={() => go(shift(week, -7))}>
          이전 주
        </button>
        <b>
          {week} – {shift(week, 6).slice(5)}
        </b>
        <button className="small" onClick={() => go(shift(week, 7))}>
          다음 주
        </button>
      </div>
      <select aria-label="저장된 회고" value={original ? week : ''} onChange={(e) => go(e.target.value)}>
        <option value="" disabled>
          저장된 회고 열기
        </option>
        {Object.keys(base.reviews).map((k) => (
          <option key={k} value={k}>
            {k} 주간 · 저장됨
          </option>
        ))}
      </select>
      <div className="resultSummary">
        계획 {fmt(report.plan)}　·　실제 집중 {fmt(report.total)}
        {!data.display.studyHidden && (
          <p>
            순공 {fmt(report.study)}　·　
            {goal
              ? '목표 ' +
                fmt(goal.value * 60000) +
                ' (' +
                Math.floor((100 * report.study) / (goal.value * 60000)) +
                '%)'
              : '목표 미설정'}
          </p>
        )}
      </div>
      {(Object.keys(fields) as (keyof typeof fields)[]).map((k) => (
        <label key={k}>
          {fields[k]}
          <textarea
            rows={3}
            placeholder="선택 입력"
            maxLength={5000}
            readOnly={pending}
            value={value[k]}
            onChange={(e) => {
              set({ ...value, [k]: e.target.value })
              renew(crypto.randomUUID())
              ask('')
            }}
          />
        </label>
      ))}
      {error && <p role="alert">{error}</p>}
      {discard ? (
        <footer>
          입력한 변경을 버릴까요?
          <button className="small" onClick={() => ask('')}>
            계속 작성
          </button>
          <button className="button" onClick={() => go(discard, true)}>
            버리기
          </button>
        </footer>
      ) : (
        <footer>
          <small>회고 기간 · 월요일부터 일요일까지</small>
          <button className="button primary" disabled={!dirty || pending} onClick={save}>
            회고 저장
          </button>
        </footer>
      )}
    </Modal>
  )
}

export function CloseDay({ data, db, day, close }: Props) {
  const [base] = useState(data)
  const [choices, select] = useState<Record<string, string>>({})
  const [preview, show] = useState<Preview[]>()
  const [error, fail] = useState('')
  const [pending, wait] = useState(false)
  const [request, renew] = useState(() => crypto.randomUUID())
  const report = useMemo(
    () => compare(db, data.history, data.records, [day]),
    [db, data.history, data.records, day],
  )
  const events = report.rows[0].events
  const linked = new Set(data.items.filter((e) => e.value.kind === 'event').map((e) => e.value.link))
  const list = [...events, ...report.tasks.filter((t) => !events.some((i) => i.link === t.id))]
  const fmt = (n: number) => elapsed(n, data.display.timeFormat)
  const ids = (kind: string) => Object.keys(choices).filter((k) => choices[k] === kind)
  const payload = {
    epoch: base.epoch,
    revision: base.serial,
    request,
    command: { kind: 'close', ids: ids('next'), defer: ids('hold') },
  }
  const stale =
    base.epoch !== data.epoch || base.serial !== data.serial || base.focus.revision !== data.focus.revision
  async function apply() {
    wait(true)
    fail('')
    try {
      if (!preview) show(await editor.preview(payload))
      else {
        const msg = await editor.update('batch', { ...payload, preview: false })
        if (msg) fail(msg)
        else close()
      }
    } catch {
      fail('변경안을 불러올 수 없습니다. 다시 열어 확인하세요.')
    } finally {
      wait(false)
    }
  }
  const current = data.focus.session?.record
  return (
    <Modal label="하루 마감" close={() => !pending && close()}>
      <div className="resultSummary">
        <b>{day}</b>　계획 {fmt(report.plan)}　·　실제 집중 {fmt(report.total)}
        <p>
          할 일 {report.tasks.length}개 중 {report.tasks.filter((t) => t.status === 'done').length}개 완료
        </p>
      </div>
      <small>
        유지한 항목은 바뀌지 않습니다. 일정 보류는 해당 블록만 미배치로 돌립니다. 일정이 없는 할 일은
        마감일이나 상태를 변경합니다.
      </small>
      {!list.length && <p>이날 마감하거나 배치한 항목이 없습니다.</p>}
      {list.map((i) => {
        const task = i.kind === 'task'
        const state = db.source(i).status
        const active = current && (i.id === current.block || i.id === current.task)
        const locked =
          i.fixed ||
          i.allDay ||
          state !== 'open' ||
          i.status !== 'open' ||
          active ||
          i.start.slice(0, 10) !== day ||
          (task && linked.has(i.id))
        return (
          <div key={i.id} className="closingLine">
            <div>
              <b>{db.label(i)}</b>
              <small>
                {task ? '마감' : i.allDay ? '종일' : i.start.slice(11) + ' – ' + i.end.slice(11)} ·{' '}
                {active ? '집중 중' : statuses[state]} {i.fixed ? '· 고정' : ''}
              </small>
            </div>
            {locked ? (
              <small>유지</small>
            ) : (
              <select
                disabled={pending || stale}
                aria-label={db.label(i) + ' 처리'}
                value={choices[i.id] ?? ''}
                onChange={(e) => {
                  show(undefined)
                  renew(crypto.randomUUID())
                  select({ ...choices, [i.id]: e.target.value })
                }}
              >
                <option value="">유지</option>
                <option value="next">{task ? '다음 날 마감' : '다음 날 이어서'}</option>
                <option value="hold">{task ? '보류' : '보류 · 미배치'}</option>
              </select>
            )}
          </div>
        )
      })}
      {preview && (
        <div className="resultSummary">
          <b>변경 미리보기</b>
          {preview.map((r, i) => (
            <p key={i}>
              {r.title} → {r.after.replace('T', ' ') || '보류'} {r.late && ' · 마감 초과'}{' '}
              {r.overlaps.length > 0 && ' · 겹침 ' + r.overlaps.join(', ')}
            </p>
          ))}
        </div>
      )}
      {(error || stale) && (
        <p role="alert">{stale ? '기록이 변경되었습니다. 닫고 다시 열어 주세요.' : error}</p>
      )}
      <footer>
        <button className="small" onClick={close} disabled={pending}>
          변경 없이 닫기
        </button>
        <button
          className="button primary"
          disabled={pending || stale || !Object.values(choices).some(Boolean)}
          onClick={apply}
        >
          {preview ? '선택 적용' : '변경 미리보기'}
        </button>
      </footer>
    </Modal>
  )
}
