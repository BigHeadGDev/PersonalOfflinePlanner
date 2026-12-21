import { useState } from 'react'
import { Archive, RotateCcw, ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import { Modal, Unit } from './Focus'
import { editor, type Snapshot } from './editor'
import { kinds, label, active, type Goal, type NodeInfo } from './study'
import { monday, shift } from './plan'
import { minutes } from './time'

type Props = { data: Snapshot; close: () => void }
function useSave(data: Snapshot, close: () => void) {
  const [base] = useState(data)
  const [error, fail] = useState('')
  const save = async (edit: { entry: NodeInfo } | { goal: Goal }) => {
    const msg = await editor.update('study', {
      epoch: base.epoch,
      revision: base.serial,
      request: crypto.randomUUID(),
      edit,
    })
    if (msg) {
      fail(msg)
      return false
    }
    close()
    return true
  }
  return { error, fail, save }
}
export function EntryDialog({ data, close, initial }: Props & { initial: NodeInfo }) {
  const [n, set] = useState(initial)
  const { save, error, fail } = useSave(data, close)
  const edit = (p: Partial<NodeInfo>) => set({ ...n, ...p })
  const name = kinds[n.kind],
    book = n.kind === 'book',
    subject = n.kind === 'subject'
  const lib = data.study,
    list = Object.values(lib.entries)
  const existing = !!lib.entries[n.id]
  const used =
    existing && (data.records.some((r) => r.studyId === n.id) || data.focus.session?.record.studyId === n.id)
  const submit = () => {
    if (!n.name.trim()) return fail('이름을 입력하세요.')
    if ((book || subject) && !n.parent) return fail('상위 분류를 선택하세요.')
    if (book && (!n.unit.trim() || !Number.isInteger(n.size) || n.size < 0 || n.size > 99999999))
      return fail('단위와 전체 학습량을 확인하세요.')
    return save({ entry: { ...n, name: n.name.trim(), group: n.group.trim(), unit: n.unit.trim() } })
  }
  return (
    <Modal close={close} label={name + (existing ? ' 편집' : ' 등록')}>
      <label>
        {name} 이름
        <input
          data-first
          value={n.name}
          maxLength={80}
          onChange={(e) => edit({ name: e.target.value })}
          placeholder={book ? '예) 자료해석 기본서' : subject ? '예) NCS 자료해석' : '예) 개인 프로젝트'}
        />
      </label>
      {n.kind !== 'activity' && (
        <label>
          {book ? '소속 과목' : '소속 활동'}
          <select value={n.parent} onChange={(e) => edit({ parent: e.target.value })}>
            <option value="">선택하세요</option>
            {list
              .filter(
                (v) => v.kind === (book ? 'subject' : 'activity') && (active(lib, v.id) || v.id === n.parent),
              )
              .map((v) => (
                <option key={v.id} value={v.id}>
                  {label(lib, v.id)}
                </option>
              ))}
          </select>
        </label>
      )}
      {subject && (
        <label>
          그룹 (선택)
          <input
            list="studyGroups"
            aria-label="그룹 (선택)"
            value={n.group}
            onChange={(e) => edit({ group: e.target.value })}
            maxLength={60}
            placeholder="예) 공기업 준비"
          />
          <datalist id="studyGroups">
            {[...new Set(list.map((v) => v.group).filter(Boolean))].map((g) => (
              <option key={g}>{g}</option>
            ))}
          </datalist>
        </label>
      )}
      {book && (
        <div className="fields">
          <label>
            전체 학습량
            <input
              min={1}
              max={99999999}
              type="number"
              placeholder="미정이면 비워 두기"
              value={n.size || ''}
              onChange={(e) => edit({ size: Number(e.target.value) })}
            />
          </label>
          {used ? (
            <label>
              단위
              <input value={n.unit} readOnly title="기록이 있는 교재는 단위를 유지합니다." />
            </label>
          ) : (
            <Unit value={n.unit} set={(unit) => edit({ unit })} />
          )}
        </div>
      )}
      {n.kind === 'activity' && (
        <label className="tick">
          <input type="checkbox" checked={n.credit} onChange={(e) => edit({ credit: e.target.checked })} />
          순공 시간에 포함
        </label>
      )}
      <div className="bookColors">
        <span>표시 색상</span>
        {['#397960', '#4c77ae', '#8371af', '#bf793a', '#b95664', '#34888d'].map((color) => (
          <button
            key={color}
            aria-label={color}
            style={{ background: color }}
            aria-pressed={n.color === color}
            onClick={() => edit({ color })}
          />
        ))}
        <input
          aria-label="직접 색상 선택"
          type="color"
          value={n.color}
          onChange={(e) => edit({ color: e.target.value })}
        />
      </div>
      {existing && (
        <small>
          이름이나 소속을 바꿔도 기록 당시의 분류를 유지합니다. 보관하면 하위 항목도 새 선택 목록에서
          숨겨집니다.
        </small>
      )}
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      <footer>
        {existing && (
          <button
            className="small"
            onClick={() => save({ entry: { ...initial, archived: !initial.archived } })}
          >
            {initial.archived ? <RotateCcw size={16} /> : <Archive size={16} />}
            {initial.archived ? '보관 해제' : '보관'}
          </button>
        )}
        <button className="button" onClick={close}>
          취소
        </button>
        <button className="button primary" onClick={submit}>
          {existing ? '저장' : '등록'}
        </button>
      </footer>
    </Modal>
  )
}

export function WeekButtons({ week, move }: { week: string; move: (day: string) => void }) {
  return (
    <div className="weekButtons">
      <button title="이전 주" onClick={() => move(shift(week, -7))}>
        <ChevronLeft size={16} />
      </button>
      <b>
        {week.replaceAll('-', '.')} – {shift(week, 6).slice(5).replace('-', '.')}
      </b>
      <button title="다음 주" onClick={() => move(shift(week, 7))}>
        <ChevronRight size={16} />
      </button>
    </div>
  )
}

export function GoalDialog({
  data,
  close,
  initial,
  move,
}: Props & { initial: Goal; move: (week: string) => void }) {
  const [g, set] = useState(initial)
  const { save, error, fail } = useSave(data, close)
  const timed = g.kind === 'time'
  const locked = !!initial.value
  const edit = (p: Partial<Goal>) => set({ ...g, ...p })
  const saveValue = async (value: number) => {
    if (!g.week || !Number.isInteger(value) || value < 0 || value > 99999999 || (!timed && !g.unit.trim()))
      return fail('적용 주간, 단위와 목표량을 확인하세요.')
    if (await save({ goal: { ...g, unit: g.unit.trim(), value } })) move(g.week)
  }
  const subjects = Object.values(data.study.entries).filter(
    (n) => n.kind === 'subject' && (active(data.study, n.id) || g.subject === n.id),
  )
  return (
    <Modal label={locked ? '목표 변경' : '주간 목표 설정'} close={close}>
      <label>
        적용 시작 주간
        <input
          type="date"
          value={g.week}
          onChange={(e) => {
            if (e.target.value) edit({ week: monday(e.target.value) })
          }}
        />
      </label>
      <WeekButtons week={g.week} move={(week) => edit({ week })} />
      <small>
        선택한 주 월요일부터 다음 변경 전까지 적용합니다. 같은 주에 저장한 같은 목표는 교체됩니다.
      </small>
      <label>
        목표 대상
        <select
          disabled={locked}
          value={g.subject}
          onChange={(e) => edit({ subject: e.target.value, kind: 'time', unit: '', value: 0 })}
        >
          <option value="">전체 순공</option>
          {subjects.map((n) => (
            <option key={n.id} value={n.id}>
              {label(data.study, n.id)}
            </option>
          ))}
        </select>
      </label>
      {g.subject && !locked && (
        <div className="toggle">
          <button aria-pressed={timed} onClick={() => edit({ kind: 'time', unit: '', value: 0 })}>
            시간
          </button>
          <button
            aria-pressed={!timed}
            onClick={() =>
              edit({
                kind: 'amount',
                unit: Object.values(data.study.entries).find((n) => n.parent === g.subject)?.unit || '문제',
                value: 0,
              })
            }
          >
            학습량
          </button>
        </div>
      )}
      <div className="fields">
        <label>
          {timed ? '목표 시간 (분)' : '목표 학습량'}
          <input
            type="number"
            min={1}
            max={99999999}
            value={g.value || ''}
            onChange={(e) => edit({ value: Number(e.target.value) })}
          />
        </label>
        {timed ? (
          <b className="targetValue">{minutes(g.value)}</b>
        ) : locked ? (
          <b className="targetValue">{g.unit}</b>
        ) : (
          <Unit value={g.unit} set={(unit) => edit({ unit })} />
        )}
      </div>
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      <footer>
        {locked && (
          <button className="small" onClick={() => saveValue(0)}>
            이 주부터 해제
          </button>
        )}
        <button className="button" onClick={close}>
          취소
        </button>
        <button disabled={!g.value} className="button primary" onClick={() => saveValue(g.value)}>
          <Plus size={15} />
          목표 저장
        </button>
      </footer>
    </Modal>
  )
}
