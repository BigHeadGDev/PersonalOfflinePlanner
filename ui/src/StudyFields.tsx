import type { Snapshot } from './editor'
import {
  active,
  label,
  recent,
  rangeText,
  parseRanges,
  lengthOf,
  progressFor,
  merge,
  locationText,
  type NodeInfo,
} from './study'
import type { Log } from './time'

export function StudyPicker({
  data,
  id,
  inherited = '',
  set,
}: {
  data: Snapshot
  id: string
  inherited?: string
  set: (v: string) => void
}) {
  const lib = data.study
  const last = recent(lib, data.records).slice(0, 3)
  const nodes = Object.values(lib.entries)
    .filter((n) => active(lib, n.id))
    .sort((a, b) => label(lib, a.id).localeCompare(label(lib, b.id), 'ko'))
  return (
    <select
      className="studyPicker"
      aria-label="활동·과목·교재"
      value={id}
      onChange={(e) => set(e.target.value)}
    >
      <option value="">
        {active(lib, inherited)
          ? '할 일에서 연결 · ' + label(lib, inherited)
          : '활동 · 과목 · 교재 선택 안 함'}
      </option>
      {id && !active(lib, id) && <option value={id}>보관 · {label(lib, id)}</option>}
      {last.length > 0 && (
        <optgroup label="최근 사용">
          {last.map((r) => (
            <option value={r.studyId} key={r.studyId}>
              {label(lib, r.studyId)}
            </option>
          ))}
        </optgroup>
      )}
      <optgroup label="전체">
        {nodes.map((n) => (
          <option key={n.id} value={n.id}>
            {label(lib, n.id)}
            {n.group ? ' (' + n.group + ')' : ''}
          </option>
        ))}
      </optgroup>
    </select>
  )
}

export function RangeFields({
  book,
  r,
  logs,
  text,
  setText,
  change,
}: {
  book: NodeInfo
  r: Log
  logs: Log[]
  text: string
  setText: (s: string) => void
  change: (p: Partial<Log>) => void
}) {
  const before = progressFor(logs, book, r.id)
  const parsed = parseRanges(text, book.size)
  const after = progressFor([...logs.filter((l) => l.id !== r.id), r], book)
  const edit = (v: string) => {
    setText(v)
    const ranges = parseRanges(v, book.size)
    if (ranges) change({ ranges, quantity: lengthOf(ranges) })
  }
  const start = before.next
  const end = start + r.quantity - 1
  return (
    <div className="rangeEntry">
      <div className="studyBar">
        <b>{book.name}</b>
        <label className="tick">
          <input type="checkbox" checked={r.review} onChange={(e) => change({ review: e.target.checked })} />
          복습
        </label>
      </div>
      <div className="rangeLine">
        <label>
          학습 범위 ({book.unit})
          <input
            aria-label="학습 범위"
            placeholder="예) 1-10, 15, 20-25"
            value={text}
            onChange={(e) => edit(e.target.value)}
          />
        </label>
        <button
          type="button"
          className="button"
          disabled={!start || !r.quantity || !!(book.size && end > book.size)}
          onClick={() => edit(rangeText([[start, end]]))}
        >
          순차 입력
        </button>
      </div>
      {!parsed ? (
        <small role="alert">1부터 {book.size || 99999999} 사이의 번호를 쉼표로 구분하세요.</small>
      ) : (
        <small>범위를 쓰면 수행량이 채워집니다. 수량만 쓸 때는 고유 진도가 바뀌지 않습니다.</small>
      )}
      <div className="fields">
        <label>
          마지막 위치
          <input
            type="number"
            min={1}
            max={book.size || 99999999}
            placeholder={String(r.ranges.at(-1)?.[1] || '자동')}
            value={r.position || ''}
            onChange={(e) => change({ position: Number(e.target.value) })}
          />
        </label>
        <label>
          교재 다음 위치
          <input
            type="number"
            min={1}
            max={book.size || 99999999}
            value={r.resumeAt || ''}
            placeholder="첫 미완료 위치"
            onChange={(e) => change({ resumeAt: Number(e.target.value) })}
          />
        </label>
      </div>
      <small>
        저장 후 고유 {after.unique}
        {book.unit} · {after.next ? '다음 ' + locationText(after.next, book.unit) : '전체 완료'}
        {lengthOf(merge(r.ranges)) < lengthOf(r.ranges) && ' · 겹친 범위 포함'}
      </small>
    </div>
  )
}
