import { useMemo, useState, useSyncExternalStore } from 'react'
import { Check, Eye, FileDown, FolderOpen, LockKeyhole, ChevronLeft, ChevronRight } from 'lucide-react'
import { editor, type Snapshot } from './editor'
import { formats, choices, weeklyNumbers, type Kind } from './exportRows'
import { today } from './time'
import { shift, monday } from './plan'
import { active, label } from './study'

type Preview = { text: string; count: number; digest: string; size: number; payload: Payload }
type Payload = {
  serial: number
  epoch: string
  kind: Kind | 'weekly'
  summary?: ReturnType<typeof weeklyNumbers>
  titles?: boolean
  details?: boolean
  keys?: string[]
}
const descriptions = {
  sessions:
    '기록 당시 시작일 기준입니다. 자정을 넘긴 집중은 원본 한 건으로 담고 삭제·카운트다운 기록은 제외합니다.',
  tasks:
    '마감일 또는 배치일 기준입니다. 날짜가 없는 할 일은 생성일도 확인하며 같은 할 일은 한 번만 담습니다.',
  notes:
    '마지막 수정일 기준입니다. 선택한 메모 본문이 포함됩니다. 민감·공유 제외·삭제 메모는 표시하거나 저장하지 않습니다.',
  reviews:
    '기간이 겹치는 주간 회고 원문을 담습니다. 회고는 과목과 연결되지 않아 전체 과목 기준으로 선택합니다.',
}
export function ExportPanel({ data, weekly }: { data: Snapshot; weekly: boolean }) {
  const [kind, choose] = useState<Kind>('sessions')
  const [from, start] = useState(shift(today(), -29))
  const [to, end] = useState(today())
  const [subject, select] = useState('')
  const [titles, include] = useState(false)
  const [details, body] = useState(false)
  const [week, move] = useState(monday(today()))
  const [classified, group] = useState(true)
  const [days, split] = useState(false)
  const [excluded, omit] = useState(new Set<string>())
  const [limit, more] = useState(40)
  const [result, view] = useState<Preview>()
  const [file, saved] = useState('')
  const { busy } = useSyncExternalStore(editor.subscribe, editor.get)
  const valid = !!from && !!to && from <= to
  const rows = useMemo(
    () => (weekly || !valid ? [] : choices(data, kind, from, to, subject)),
    [weekly, valid, data, kind, from, to, subject],
  )
  const n = rows.filter((r) => !excluded.has(r.key)).length
  const stale = result && (result.payload.epoch !== data.epoch || result.payload.serial !== data.serial)
  const preview = stale ? undefined : result
  const reset = (all = false) => {
    view(undefined)
    saved('')
    editor.dismiss()
    if (all) {
      omit(new Set())
      more(40)
    }
  }
  async function show() {
    const base = { epoch: data.epoch, serial: data.serial }
    const payload: Payload = weekly
      ? { ...base, kind: 'weekly', summary: weeklyNumbers(data, week, classified, days) }
      : { ...base, kind, titles, details, keys: rows.filter((r) => !excluded.has(r.key)).map((r) => r.key) }
    const report = await editor.transfer<Omit<Preview, 'payload'>>('export', payload)
    if (report) {
      view({ ...report, payload })
      saved('')
    }
  }
  async function save() {
    if (!preview) return
    const output = await editor.transfer<{ name: string }>('export', {
      ...preview.payload,
      confirm: preview.digest,
    })
    if (output) saved(output.name)
  }
  const csv = kind === 'tasks' || kind === 'sessions'
  return (
    <>
      <header>
        <div>
          <h2>{weekly ? '주간 요약 만들기' : '개인 기록 내보내기'}</h2>
          <p>
            {weekly
              ? 'AI 도구에서 검토할 Markdown을 로컬에 만듭니다. 외부 서비스로 전송하지 않습니다.'
              : '선택한 기록을 다른 도구에서 열 수 있도록 저장합니다. 이 파일로 POP를 복원할 수 없습니다.'}
          </p>
        </div>
      </header>
      <div className="transferGrid">
        <fieldset disabled={busy}>
          {weekly ? (
            <>
              <h3>요약할 주간</h3>
              <div className="summaryWeek">
                <button
                  title="이전 주"
                  onClick={() => {
                    move(shift(week, -7))
                    reset()
                  }}
                >
                  <ChevronLeft />
                </button>
                <b>
                  {week} – {shift(week, 6).slice(5)}
                </b>
                <button
                  title="다음 주"
                  onClick={() => {
                    move(shift(week, 7))
                    reset()
                  }}
                >
                  <ChevronRight />
                </button>
              </div>
              <div className="row">
                <input
                  type="date"
                  aria-label="주간 기준일"
                  value={week}
                  onChange={(e) => {
                    if (e.target.value) {
                      move(monday(e.target.value))
                      reset()
                    }
                  }}
                />
                <button
                  className="small"
                  onClick={() => {
                    move(monday(today()))
                    reset()
                  }}
                >
                  이번 주
                </button>
              </div>
              <small>목표·회고와 같은 월요일 시작 기준입니다.</small>
              <h3>포함할 집계</h3>
              <label>
                <input type="checkbox" checked disabled />
                계획·집중·순공·할 일 합계와 목표 달성률
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={classified}
                  onChange={(e) => {
                    group(e.target.checked)
                    reset()
                  }}
                />
                익명 분류별 집중 시간
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={days}
                  onChange={(e) => {
                    split(e.target.checked)
                    reset()
                  }}
                />
                요일별 집중 시간
              </label>
              <div className="privacyHint">
                <LockKeyhole size={16} />
                날짜, 제목, 과목명, 메모, 회고 원문, URL 및 경로는 제외합니다. 분류명 대신 집중 시간이 긴
                순서로 번호를 매깁니다.
              </div>
            </>
          ) : (
            <>
              <h3>자료 선택</h3>
              <div className="formatGrid">
                {(Object.keys(formats) as Kind[]).map((k) => (
                  <button
                    key={k}
                    aria-pressed={k === kind}
                    onClick={() => {
                      reset(true)
                      choose(k)
                      include(false)
                      body(false)
                      select('')
                    }}
                  >
                    {formats[k]}
                  </button>
                ))}
              </div>
              <div className="rangeLine">
                <label>
                  시작일
                  <input
                    aria-label="시작일"
                    type="date"
                    value={from}
                    onChange={(e) => {
                      start(e.target.value)
                      reset(true)
                    }}
                  />
                </label>
                <label>
                  종료일
                  <input
                    aria-label="종료일"
                    type="date"
                    value={to}
                    onChange={(e) => {
                      end(e.target.value)
                      reset(true)
                    }}
                  />
                </label>
              </div>
              {!valid && <small role="alert">시작일과 종료일을 확인하세요.</small>}
              {kind !== 'reviews' && (
                <>
                  {!data.display.studyHidden && (
                    <select
                      aria-label="과목 필터"
                      value={subject}
                      onChange={(e) => {
                        select(e.target.value)
                        reset(true)
                      }}
                    >
                      <option value="">모든 과목과 미분류</option>
                      {Object.values(data.study.entries)
                        .filter((r) => r.kind === 'subject')
                        .map((r) => (
                          <option value={r.id} key={r.id}>
                            {label(data.study, r.id)}
                            {active(data.study, r.id) ? '' : ' (보관)'}
                          </option>
                        ))}
                    </select>
                  )}
                  <label>
                    <input
                      type="checkbox"
                      checked={titles}
                      onChange={(e) => {
                        include(e.target.checked)
                        reset()
                      }}
                    />
                    {csv ? '제목과 분류명 포함' : '메모 제목 포함'}
                  </label>
                  {csv && (
                    <label>
                      <input
                        type="checkbox"
                        checked={details}
                        onChange={(e) => {
                          body(e.target.checked)
                          reset()
                        }}
                      />
                      {kind === 'tasks' ? '할 일 본문 포함' : '한 줄 메모와 다음 할 일 포함'}
                    </label>
                  )}
                </>
              )}
              <small>{descriptions[kind]}</small>
              <div className="selectionTop">
                <b>
                  {n} / {rows.length}건 선택
                </b>
                <button
                  className="small"
                  disabled={!rows.length}
                  onClick={() => {
                    omit(n === rows.length ? new Set(rows.map((r) => r.key)) : new Set())
                    reset()
                  }}
                >
                  {n === rows.length ? '전체 해제' : '전체 선택'}
                </button>
              </div>
              <div className="selectRows">
                {!rows.length && <p>조건에 맞는 기록이 없습니다.</p>}
                {rows.slice(0, limit).map((r) => (
                  <label key={r.key}>
                    <input
                      type="checkbox"
                      checked={!excluded.has(r.key)}
                      onChange={(e) => {
                        const next = new Set(excluded)
                        if (e.target.checked) next.delete(r.key)
                        else next.add(r.key)
                        omit(next)
                        reset()
                      }}
                    />
                    <span title={r.label}>{r.label}</span>
                    <small>{r.day}</small>
                  </label>
                ))}
                {rows.length > limit && (
                  <button className="small" onClick={() => more(limit + 40)}>
                    더 보기
                  </button>
                )}
              </div>
            </>
          )}
          <button className="button primary" onClick={show} disabled={!weekly && !n}>
            <Eye />
            출력 미리보기
          </button>
        </fieldset>
        <div className="exportPreview">
          <header>
            <h3>파일 미리보기</h3>
            <small>{weekly || !csv ? 'Markdown · UTF-8' : 'CSV · UTF-8 BOM'}</small>
          </header>
          {preview ? (
            <>
              <pre tabIndex={0}>{preview.text}</pre>
              <small>
                {weekly ? '주간 요약' : preview.count + '건'} · {preview.size.toLocaleString()}바이트 ·{' '}
                {weekly
                  ? '요약 수치와 공유 범위를 확인하세요.'
                  : '개인 내용과 외부 링크가 포함되어 있는지 확인하세요.'}
              </small>
            </>
          ) : (
            <div className="placeholder">
              <Eye size={30} />
              {stale
                ? '기록이 변경되었습니다. 다시 미리 보세요.'
                : '미리보기에서 실제 파일 내용을 확인한 뒤 저장하세요.'}
            </div>
          )}
          {file ? (
            <div className="savedFile" role="status">
              <Check />
              {file}
              <button className="button" onClick={() => editor.command('exports')}>
                <FolderOpen />
                폴더 열기
              </button>
            </div>
          ) : (
            <footer>
              <small>데이터 폴더 안의 exports에 저장합니다.</small>
              <button className="button" disabled={busy || !preview?.count} onClick={save}>
                <FileDown />
                파일 저장
              </button>
            </footer>
          )}
        </div>
      </div>
    </>
  )
}
