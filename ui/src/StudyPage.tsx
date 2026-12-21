import { RelatedNotes } from './NoteWriter'
import { useState } from 'react'
import { BookOpen, BookMarked, Play, Plus, Pencil, ArrowLeft, ChevronRight } from 'lucide-react'
import type { Snapshot } from './editor'
import { RecordDialog, startFocus, control } from './Focus'
import { EntryDialog, GoalDialog, WeekButtons } from './StudyDialogs'
import { monday, type Catalog } from './plan'
import { indexFor } from './intervals'
import { elapsed, duration, total, today, localStamp, progress, type Log } from './time'
import {
  active,
  label,
  progressFor,
  rangeText,
  locationText,
  goalsFor,
  achieved,
  kinds,
  recent,
  newest,
  type NodeKind,
  type NodeInfo,
  type Goal,
} from './study'
import './study.css'

type Props = { data: Snapshot; db: Catalog; open: () => void }
function Start({
  data,
  open,
  node,
  task = '',
  compact = false,
}: Pick<Props, 'data' | 'open'> & { node: NodeInfo; task?: string; compact?: boolean }) {
  const countdown = data.focus.options.mode === 'countdown'
  const begin = async () => {
    if (countdown && (await control('options', { options: { ...data.focus.options, mode: 'pomodoro' } })))
      return
    if (!(await startFocus(task, node.id))) open()
  }
  return (
    <button
      className="button studyStart"
      disabled={!!data.focus.session}
      title={
        data.focus.session
          ? '진행 중인 세션을 먼저 마치세요'
          : node.name + (countdown ? ' 뽀모도로 시작' : ' 집중 시작')
      }
      onClick={begin}
    >
      <Play size={14} fill="currentColor" />
      {countdown ? '뽀모도로' : compact ? '시작' : '집중 시작'}
    </button>
  )
}
function marker(n: NodeInfo) {
  return (
    <span className="bookIcon" style={{ color: n.color }}>
      <BookMarked size={19} />
    </span>
  )
}
export function Continuation({ data, db, open }: Props) {
  const lib = data.study
  const rows = recent(lib, data.records)
    .filter((r) => lib.entries[r.studyId].kind !== 'activity')
    .slice(0, 2)
  if (!rows.length || data.focus.session) return null
  return (
    <section className="continueStudy">
      <h3>
        <BookOpen size={17} />
        이어서 공부
      </h3>
      {rows.map((r) => {
        const n = lib.entries[r.studyId]
        const t = db.byId.get(r.task)?.value
        const task = t && !t.deleted && t.status === 'open' ? t : undefined
        const book = n.kind === 'book' ? progressFor(data.records, n) : undefined
        const place =
          book && (book.covered.length || book.position || book.rows.some((v) => v.resumeAt)) ? book.next : 0
        const next = task ? progress(data.records, task).next : r.nextAuto ? '' : r.next
        const hint = [
          place && locationText(place, n.unit),
          next && !(place && r.nextAuto) && next !== (place && locationText(place, n.unit)) && next,
        ]
          .filter(Boolean)
          .join(' · ')
        return (
          <div key={n.id}>
            {marker(n)}
            <div>
              <b title={label(lib, n.id)}>{n.name}</b>
              <small>{hint ? '다음 ' + hint : task?.title || r.title}</small>
            </div>
            <Start data={data} open={open} node={n} task={task?.id} compact />
          </div>
        )
      })}
    </section>
  )
}

function Meter({ percent, color }: { percent: number | null; color: string }) {
  return (
    <div className="studyMeter">
      <div>
        <i style={{ width: Math.min(percent || 0, 100) + '%', background: color }} />
      </div>
      <b>{percent === null ? '미정' : percent + '%'}</b>
    </div>
  )
}

function History({ rows, edit, disabled }: { rows: Log[]; edit: (r: Log) => void; disabled: boolean }) {
  return (
    <div className="studyHistory">
      <h2>최근 학습 기록</h2>
      {!rows.length && <p>집중한 뒤 기록을 저장하면 이곳에서 다시 볼 수 있습니다.</p>}
      {rows.slice(0, 12).map((r) => (
        <button key={r.id} disabled={disabled} onClick={() => edit(r)}>
          <small>{localStamp(r.spans[0]).slice(0, 10)}</small>
          <span>
            <b>{r.title}</b>
            <small>{[r.studyName, r.memo].filter(Boolean).join(' · ')}</small>
          </span>
          <span>
            {r.review ? '복습' : r.ranges.length ? '신규' : ''}{' '}
            {r.ranges.length ? rangeText(r.ranges) + r.unit : ''}
            <small>{r.quantity ? '수행 ' + r.quantity + r.unit : ''}</small>
          </span>
          <b>{duration(total(r.spans))}</b>
          <Pencil size={14} />
        </button>
      ))}
    </div>
  )
}

export function Study({ data, db, open }: Props) {
  const [tab, show] = useState(0)
  const [entry, edit] = useState<NodeInfo>()
  const [week, move] = useState(monday(today()))
  const [goal, change] = useState<Goal>()
  const [current, view] = useState('')
  const [record, modify] = useState<Log>()
  const [archive, toggle] = useState(false)
  const lib = data.study,
    all = Object.values(lib.entries)
  const visible = all.filter((n) => active(lib, n.id))
  const subjects = visible
    .filter((n) => n.kind === 'subject')
    .sort((a, b) => a.group.localeCompare(b.group, 'ko'))
  const rowsByBook = new Map<string, Log[]>()
  const timeBySubject = indexFor(data.records).subjects
  const logs = newest(data.records)
  for (const r of logs) {
    if (lib.entries[r.studyId]?.kind === 'book') {
      const rows = rowsByBook.get(r.studyId) ?? []
      rows.push(r)
      rowsByBook.set(r.studyId, rows)
    }
  }
  const selected = lib.entries[current]
  const goals = goalsFor(lib, week)
  const create = (kind: NodeKind, parent = '') => {
    const owner =
      parent ||
      (kind === 'book'
        ? subjects[0]?.id
        : kind === 'subject'
          ? visible.find((n) => n.kind === 'activity')?.id
          : '') ||
      ''
    edit({
      id: crypto.randomUUID(),
      kind,
      parent: owner,
      group: '',
      name: '',
      archived: false,
      credit: false,
      size: 0,
      unit: kind === 'book' ? '쪽' : '',
      color: lib.entries[owner]?.color || '#397960',
    })
  }
  const pencil = (n: NodeInfo) => (
    <button className="editNode" title={n.name + ' 편집'} onClick={() => edit(n)}>
      <Pencil size={15} />
    </button>
  )
  const start = (n: NodeInfo) => <Start node={n} data={data} open={open} />
  const history = (logs: Log[]) => <History rows={logs} edit={modify} disabled={!!data.focus.session} />
  function bookRow(n: NodeInfo) {
    const p = progressFor(rowsByBook.get(n.id) ?? [], n)
    return (
      <div className="bookRow" key={n.id}>
        <button className="bookName" onClick={() => view(n.id)}>
          {marker(n)}
          <span>
            <b>
              {n.name}
              <ChevronRight size={14} />
            </b>
            <small>
              {p.next ? '다음 ' + locationText(p.next, n.unit) : '전체 완료'}
              {p.position ? ' · 마지막 ' + locationText(p.position, n.unit) : ''}
            </small>
          </span>
        </button>
        <div>
          <Meter percent={p.percent} color={n.color} />
          <small>
            고유 {p.unique}
            {n.size ? '/' + n.size : ''}
            {n.unit} · 누적 {p.amount}
            {n.unit}
          </small>
        </div>
        <div className="studyActions">
          {pencil(n)}
          {start(n)}
        </div>
      </div>
    )
  }
  function details(n: NodeInfo) {
    const p = progressFor(rowsByBook.get(n.id) ?? [], n)
    return (
      <>
        <div className="studyBar">
          <button className="small" onClick={() => view('')}>
            <ArrowLeft size={15} />
            교재 목록
          </button>
          <div className="studyActions">
            {pencil(n)}
            {active(lib, n.id) && start(n)}
          </div>
        </div>
        <div className="bookDetails">
          <small>{label(lib, n.parent)}</small>
          <h2>
            {marker(n)}
            {n.name}
          </h2>
          <Meter percent={p.percent} color={n.color} />
          <div className="bookNumbers">
            {[
              ['고유 완료', p.unique + (n.size ? '/' + n.size : '') + n.unit],
              ['누적 수행', p.amount + n.unit],
              ['마지막 위치', p.position ? locationText(p.position, n.unit) : '미입력'],
              ['다음 시작점', p.next ? locationText(p.next, n.unit) : '전체 완료'],
            ].map(([a, b]) => (
              <div key={a}>
                <small>{a}</small>
                <strong>{b}</strong>
              </div>
            ))}
          </div>
          <RelatedNotes data={data} kind="study" id={n.id} />
          <p>완료 범위　{p.covered.length ? rangeText(p.covered) + n.unit : '미입력'}</p>
          <small>
            신규 {p.amount - p.review}
            {n.unit} · 복습 {p.review}
            {n.unit}　겹치는 범위는 한 번만 계산합니다.
          </small>
        </div>
        {history(p.rows)}
      </>
    )
  }
  return (
    <section className="studyPage">
      <div className="studyBar">
        <div className="toggle">
          {['과목과 교재', '주간 목표', '분류 관리'].map((v, i) => (
            <button
              key={v}
              aria-pressed={tab === i}
              onClick={() => {
                show(i)
                view('')
              }}
            >
              {v}
            </button>
          ))}
        </div>
        <div className="studyActions">
          {tab === 1 ? (
            <button
              className="button primary"
              onClick={() => change({ kind: 'time', value: 0, unit: '', week, subject: '' })}
            >
              <Plus size={16} />
              목표 설정
            </button>
          ) : (
            <>
              {tab === 2 && (
                <button className="button" onClick={() => create('activity')}>
                  <Plus size={15} />
                  활동 등록
                </button>
              )}
              <button
                className="button"
                onClick={() => create('subject')}
                disabled={!visible.some((n) => n.kind === 'activity')}
              >
                <Plus size={15} />
                과목 등록
              </button>
              <button className="button primary" disabled={!subjects.length} onClick={() => create('book')}>
                <Plus size={15} />
                교재 등록
              </button>
            </>
          )}
        </div>
      </div>
      {tab === 0 &&
        (selected ? (
          details(selected)
        ) : (
          <>
            {!subjects.length && (
              <div className="studyEmpty">
                <BookOpen size={34} />
                <h2>첫 과목을 등록해 보세요</h2>
                <p>교재 없이 과목만 선택해도 집중 시간을 기록할 수 있습니다.</p>
              </div>
            )}
            {subjects.map((n) => {
              const books = visible.filter((b) => b.parent === n.id)
              return (
                <section className="subjectList" key={n.id}>
                  <div className="studyBar">
                    <h2>
                      <i style={{ background: n.color }} />
                      {n.name}
                      {pencil(n)}
                      <small>
                        {[
                          lib.entries[n.parent].name,
                          n.group,
                          timeBySubject.has(n.id) &&
                            '누적 ' + elapsed(timeBySubject.get(n.id)!, data.display.timeFormat),
                        ]
                          .filter(Boolean)
                          .join(' · ')}
                      </small>
                    </h2>
                    <div className="studyActions">
                      <button className="small" onClick={() => create('book', n.id)}>
                        <Plus size={14} />
                        교재 추가
                      </button>
                      {!books.length && start(n)}
                    </div>
                  </div>
                  <RelatedNotes data={data} kind="study" id={n.id} />
                  {books.map(bookRow)}
                </section>
              )
            })}
            {!!subjects.length && history(logs.filter((r) => !!r.subjectId).slice(0, 5))}
          </>
        ))}
      {tab === 1 && (
        <div className="weekStudy">
          <div className="studyBar">
            <WeekButtons week={week} move={move} />
            {data.display.weekStart !== 1 && <small>목표 기간 · 월요일부터 일요일까지</small>}
            <button className="small" onClick={() => move(monday(today()))}>
              이번 주
            </button>
          </div>
          {!goals.length && (
            <p className="studyEmpty">설정된 목표가 없습니다. 순공 시간이나 과목별 목표를 추가해 보세요.</p>
          )}
          {goals.map((g) => {
            const n = lib.entries[g.subject]
            const amount = achieved(g, week, data.records)
            const target = g.value * (g.kind === 'time' ? 60000 : 1)
            const fmt = (v: number) => (g.kind === 'time' ? elapsed(v, data.display.timeFormat) : v + g.unit)
            return (
              <div className="goalRow" key={JSON.stringify(g)}>
                <div>
                  <b>{n?.name || '전체 순공'}</b>
                  <small>
                    {g.kind === 'time' ? '시간' : '학습량'} · {g.week}부터
                  </small>
                </div>
                <div>
                  <Meter percent={Math.floor((100 * amount) / target)} color={n?.color || 'var(--accent)'} />
                  <small>
                    {fmt(amount)} / {fmt(target)}
                  </small>
                </div>
                <b>
                  {amount === target
                    ? '달성'
                    : amount > target
                      ? fmt(amount - target) + ' 초과'
                      : '남은 ' + fmt(target - amount)}
                </b>
                <button className="small" onClick={() => change({ ...g, week })}>
                  <Pencil size={15} />
                  변경
                </button>
              </div>
            )
          })}
          <small>
            전체 순공에는 순공에 포함한 활동만 더합니다. 과목별 학습량에는 같은 단위로 기록한 복습도
            포함됩니다.
          </small>
        </div>
      )}
      {tab === 2 && (
        <>
          <div className="studyBar">
            <h2>활동과 분류</h2>
            <button className="small" onClick={() => toggle(!archive)}>
              {archive ? '사용 중인 항목' : '보관한 항목'}
            </button>
          </div>
          {(['activity', 'subject', 'book'] as const).map((kind) => (
            <div key={kind} className="nodeList">
              <h3>{kinds[kind]}</h3>
              {all
                .filter((n) => n.kind === kind && n.archived === archive)
                .map((n) => (
                  <div key={n.id} className="studyBar">
                    <span>
                      <i style={{ background: n.color }} />
                      {n.name}
                    </span>
                    <small>
                      {kind === 'activity'
                        ? n.credit
                          ? '순공 포함'
                          : '일반 집중'
                        : [
                            label(lib, n.parent),
                            n.group,
                            n.unit,
                            !active(lib, n.parent) && '상위 분류 보관 중',
                          ]
                            .filter(Boolean)
                            .join(' · ')}
                    </small>
                    <RelatedNotes data={data} kind="study" id={n.id} />
                    {pencil(n)}
                  </div>
                ))}
            </div>
          ))}
        </>
      )}
      {entry && <EntryDialog data={data} initial={entry} close={() => edit(undefined)} />}
      {goal && <GoalDialog initial={goal} data={data} close={() => change(undefined)} move={move} />}
      {record && <RecordDialog data={data} db={db} initial={record} close={() => modify(undefined)} />}
    </section>
  )
}
