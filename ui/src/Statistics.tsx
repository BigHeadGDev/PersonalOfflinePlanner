import { useState, useMemo, useCallback } from 'react'
import { ChevronLeft, ChevronRight, NotebookPen, Sunset } from 'lucide-react'
import { editor, type Snapshot } from './editor'
import { shift, monday, statuses, type Catalog } from './plan'
import { elapsed, localStamp, type Log } from './time'
import { achieved, goalsFor } from './study'
import { compare, dates, sum, groups, type Period, type Report } from './metrics'
import { Modal, RecordDialog } from './Focus'
import { Bars, Distribution, Hours, Heatmap, short, weekday, type Drill, type Format } from './Charts'
import { Weekly, CloseDay } from './ReviewDialogs'
import './statistics.css'

type Props = {
  data: Snapshot
  db: Catalog
  day: string
  today: string
  move: (d: string) => void
  records: (d: string) => void
}
type Detail = Parameters<Drill>
const pct = (x: number, base: number) => Math.floor((100 * x) / base) + '%'
const stamp = (s: string) => s.slice(5).replace('T', ' ')

function Evidence({
  detail,
  fmt,
  close,
  open,
  records,
  db,
  data,
}: { detail: Detail; fmt: Format; close: () => void; open: (r: Log) => void } & Pick<
  Props,
  'db' | 'data' | 'records'
>) {
  const [version] = useState(() => ({ epoch: data.epoch, revision: data.focus.revision }))
  const [title, slices, day] = detail
  const items = [...groups(slices, (s) => s.record).entries()].reverse()
  const [limit, extend] = useState(40)
  if (version.epoch !== data.epoch || version.revision !== data.focus.revision)
    return (
      <Modal label="기록 변경됨" close={close}>
        최신 통계에서 기록을 다시 선택하세요.
      </Modal>
    )
  const row = day && compare(db, data.history, data.records, [day]).rows[0]
  return (
    <Modal label="집중 기록 상세" close={close}>
      <div className="resultSummary">
        {title}
        <p>
          <b>선택 합계 {fmt(sum(slices))}</b>　·　원본 {items.length}건
        </p>
      </div>
      {row && !!row.plans.size && (
        <details open>
          <summary>
            조정 후 계획 {fmt(row.plan)} · 인정 {fmt(row.credited)}
          </summary>
          {Array.from(row.plans, ([key, length]) => {
            const block = db.byId.get(key)!.value
            const actual = sum(row.slices.filter((s) => s.record.block === key))
            return (
              <div className="closingLine" key={key}>
                <div>
                  {db.label(block)}
                  <small>
                    {stamp(block.start)} · 계획 {fmt(length)} · 전체 실적 {fmt(actual)}
                  </small>
                </div>
                <b>인정 {fmt(Math.min(length, actual))}</b>
              </div>
            )
          })}
        </details>
      )}
      {!items.length && <p>선택 조건에 해당하는 집중 기록이 없습니다.</p>}
      {items.slice(0, limit).map(([r, parts]) => (
        <button
          className="closingLine evidence"
          key={r.id}
          disabled={!!data.focus.session}
          onClick={() => open(r)}
        >
          <div>
            <b>{r.title}</b>
            <small>{stamp(localStamp(r.spans[0]).slice(0, 16))} 시작 · 원본 열기</small>
          </div>
          <b>{fmt(sum(parts))}</b>
        </button>
      ))}
      {items.length > limit && (
        <button className="small" onClick={() => extend(limit + 40)}>
          더 보기
        </button>
      )}
      {data.focus.session && <small>진행 중인 세션 종료 후 원본을 수정할 수 있습니다.</small>}
      {day && (
        <footer>
          <button className="button primary" onClick={() => records(day)}>
            이날 실제 기록으로 이동
          </button>
        </footer>
      )}
    </Modal>
  )
}

function Changes({
  report,
  data,
  db,
  fmt,
  drill,
}: Pick<Props, 'data' | 'db'> & { report: Report; fmt: Format; drill: Drill }) {
  const [expanded, setExpanded] = useState(false)
  return (
    <details className="planHistory" onToggle={(e) => setExpanded(e.currentTarget.open)}>
      <summary>
        날짜별 계획 변경과 실적　·　최초 {fmt(report.original)} → 조정 후 {fmt(report.plan)}
      </summary>
      {expanded && (
        <>
          <div className="historyScroller">
            <div>
              <b>날짜</b>
              <b>최초</b>
              <b>조정 후</b>
              <b>실제</b>
              <b>인정</b>
              <b>초과</b>
              <b>계획 외</b>
            </div>
            {report.rows.map((r) => (
              <button key={r.day} onClick={() => drill(r.day, r.slices, r.day)}>
                <b>
                  {short(r.day)} {weekday(r.day)}
                </b>
                {[r.original, r.plan, r.total, r.credited, r.extra, sum(r.unplanned)].map((v, i) => (
                  <span key={i}>{fmt(v)}</span>
                ))}
              </button>
            ))}
          </div>
          {Object.entries(data.history).map(([key, list]) => {
            const i = db.byId.get(key)?.value
            const first = list[0]
            if (
              !i ||
              !first ||
              i.kind !== 'event' ||
              !list.some(
                (e) =>
                  e.start.slice(0, 10) >= report.rows[0].day &&
                  e.start.slice(0, 10) <= report.rows.at(-1)!.day,
              )
            )
              return null
            const status = i.deleted
              ? '삭제'
              : i.parked
                ? '미배치'
                : statuses[i.status !== 'open' ? i.status : db.source(i).status]
            if (first.start === i.start && first.end === i.end && ['진행 중', '완료'].includes(status))
              return null
            return (
              <p key={key}>
                {db.label(i)}　{stamp(first.start)} – {stamp(first.end)} → {stamp(i.start)} – {stamp(i.end)} ·{' '}
                {status}
              </p>
            )
          })}
        </>
      )}
    </details>
  )
}

export function Statistics({ data, db, day, today, move, records }: Props) {
  const [period, choose] = useState<Period>('주간')
  const [tab, select] = useState('요약')
  const [popup, show] = useState('')
  const [detail, inspect] = useState<Detail>()
  const [record, edit] = useState<Log>()
  const { weekStart, timeFormat, studyHidden } = data.display
  const fmt = useCallback((ms: number) => elapsed(ms, timeFormat), [timeFormat])
  const days = useMemo(() => dates(day, period, weekStart), [day, period, weekStart])
  const report = useMemo(
    () => compare(db, data.history, data.records, days),
    [days, db, data.history, data.records],
  )
  const week = monday(day)
  const chartWeek = dates(day, '주간', weekStart)
  const goal = goalsFor(data.study, week).find((g) => !g.subject)
  const achievedMs = goal ? achieved(goal, week, data.records) : 0
  const done = report.tasks.filter((i) => i.status === 'done').length
  const remaining = report.tasks.length - done
  const drill: Drill = (...args) => inspect(args)
  const close = () => show('')
  const step = (dir: number) => move(shift(day, period === '주간' ? 7 * dir : dir, period === '월간'))
  const charts = { fmt, drill, report, data }
  const hidden = studyHidden
  const [showMore, more] = useState(false)
  const original = report.original
  const plan = report.plan
  async function undo() {
    const msg = await editor.update('batch', {
      epoch: data.epoch,
      revision: data.serial,
      request: crypto.randomUUID(),
      command: { kind: 'undo', undo: data.undo },
      preview: false,
    })
    if (msg) editor.report(msg)
  }
  return (
    <section className="statistics">
      <header className="statsTools">
        <div className="row">
          <div className="toggle">
            {(['일간', '주간', '월간'] as const).map((p) => (
              <button key={p} aria-pressed={period === p} onClick={() => choose(p)}>
                {p}
              </button>
            ))}
          </div>
          <div className="row period">
            <button title="이전 기간" onClick={() => step(-1)}>
              <ChevronLeft size={16} />
            </button>
            <strong>
              {period === '월간'
                ? day.slice(0, 7)
                : days[0] + (period === '주간' ? ' – ' + days.at(-1)!.slice(5) : ' ' + weekday(day))}
            </strong>
            <button title="다음 기간" onClick={() => step(1)}>
              <ChevronRight size={16} />
            </button>
            <button className="small" onClick={() => move(today)}>
              오늘
            </button>
          </div>
        </div>
        <div className="row">
          <button className="button" onClick={() => show('day')}>
            <Sunset size={17} />
            하루 마감
          </button>
          <button className="button primary" onClick={() => show('week')}>
            <NotebookPen size={17} />
            주간 회고
          </button>
        </div>
      </header>
      {weekStart !== 1 && (
        <div className="weekScope">
          <span>
            통계 주간 · {'일월화수목금토'[weekStart]}요일 시작{' '}
            <b>
              {chartWeek[0]} – {chartWeek[6]}
            </b>
          </span>
          <span>
            {hidden ? '회고' : '목표·회고'} · 월요일 시작{' '}
            <b>
              {week} – {shift(week, 6)}
            </b>
          </span>
        </div>
      )}
      <div className="statsTabs">
        {['요약', '집중 분석', '집중 달력'].map((t) => (
          <button key={t} aria-pressed={tab === t} onClick={() => select(t)}>
            {t}
          </button>
        ))}
        <label>
          기준일
          <input
            type="date"
            aria-label="통계 기준일"
            value={day}
            onChange={(e) => e.target.value && move(e.target.value)}
          />
        </label>
      </div>
      <div className="statNumbers">
        <button onClick={() => drill('전체 집중', report.slices)}>
          <span>전체 집중</span>
          <strong>{fmt(report.total)}</strong>
          <small>
            {report.slices.length
              ? new Set(report.slices.map((s) => s.record.id)).size + '건의 집중 기록'
              : '집중 기록 없음'}
          </small>
        </button>
        {!hidden && (
          <button
            onClick={() =>
              drill(
                '순공',
                report.slices.filter((s) => s.record.studyCredit),
              )
            }
          >
            <span>순공</span>
            <strong>{fmt(report.study)}</strong>
            <small>
              {report.total ? '전체 집중의 ' + pct(report.study, report.total) : '공부 기록 없음'}
            </small>
          </button>
        )}
        <button onClick={() => more(!showMore)}>
          <span>계획 시간 이행률</span>
          <strong>{plan ? pct(report.credited, plan) : '계획 없음'}</strong>
          <small>
            인정 {fmt(report.credited)} / {fmt(plan)}
          </small>
        </button>
        {!hidden && (
          <button onClick={() => show('week')}>
            <span>주간 순공 목표</span>
            <strong>{goal ? pct(achievedMs, goal.value * 60000) : '목표 미설정'}</strong>
            <small>
              {short(week)} – {short(shift(week, 6))}{' '}
              {goal ? ' · ' + fmt(goal.value * 60000) : ' · 월요일 시작'}
            </small>
          </button>
        )}
        <button onClick={() => show('tasks')}>
          <span>할 일 완료</span>
          <strong>{report.tasks.length ? done + ' / ' + report.tasks.length : '할 일 없음'}</strong>
          <small>
            {report.tasks.length
              ? pct(done, report.tasks.length) + ' · 남은 일 ' + remaining + '개'
              : '마감 또는 배치 기준'}
          </small>
        </button>
      </div>
      {showMore && (
        <div className="statHint">
          같은 날짜에 연결된 집중만 블록 길이까지 인정합니다. 종일 일정, 할 일·공부 연결이 없는 고정 약속,
          취소·보류·미배치 항목은 제외합니다.
        </div>
      )}
      {tab === '요약' && (
        <>
          <div className="statsGrid overview">
            <Bars {...charts} />
            <div className="statPanel tally">
              <header>
                <h2>계획과 실적</h2>
              </header>
              <p>
                최초 계획<b>{fmt(original)}</b>
              </p>
              <p>
                조정 후 계획<b>{fmt(plan)}</b>
              </p>
              <button onClick={() => drill('실제 집중', report.slices)}>
                실제 집중<b>{fmt(report.total)}</b>
              </button>
              <p>
                블록별 초과<b>{fmt(report.extra)}</b>
              </p>
              <button onClick={() => drill('계획 외 집중', report.unplanned)}>
                계획 외 집중<b>{fmt(sum(report.unplanned))}</b>
              </button>
              <button onClick={() => drill('미분류 집중', report.unclassified)}>
                미분류 집중<b>{fmt(sum(report.unclassified))}</b>
              </button>
            </div>
          </div>
          <Changes {...charts} db={db} />
        </>
      )}
      {tab === '집중 달력' && <Heatmap {...charts} anchor={day} today={today} />}
      {tab !== '집중 달력' && (
        <div className="statsGrid analysis">
          <Distribution {...charts} />
          <Hours {...charts} />
        </div>
      )}
      {tab === '집중 분석' && <Changes {...charts} db={db} />}
      {data.undo && (
        <button className="small" onClick={undo}>
          최근 마감·일괄 이동 실행 취소
        </button>
      )}
      {detail && (
        <Evidence
          data={data}
          db={db}
          detail={detail}
          fmt={fmt}
          records={records}
          close={() => inspect(undefined)}
          open={(r) => {
            inspect(undefined)
            edit(r)
          }}
        />
      )}
      {record && <RecordDialog data={data} db={db} initial={record} close={() => edit(undefined)} />}
      {popup === 'week' && <Weekly data={data} db={db} day={week} close={close} />}
      {popup === 'day' && <CloseDay data={data} db={db} day={day} close={close} />}
      {popup === 'tasks' && (
        <Modal label="기간 내 할 일" close={close}>
          <small>마감하거나 배치한 고유 할 일과 반복 회차를 한 번씩 셉니다.</small>
          {!report.tasks.length && <p>해당하는 할 일이 없습니다.</p>}
          {report.tasks.map((i) => (
            <div className="closingLine" key={i.id}>
              <div>{i.title}</div>
              <b>{statuses[i.status]}</b>
            </div>
          ))}
        </Modal>
      )}
    </section>
  )
}
