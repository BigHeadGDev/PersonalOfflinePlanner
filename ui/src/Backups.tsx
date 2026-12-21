import { useEffect, useState, useRef, useSyncExternalStore } from 'react'
import {
  Archive,
  FileCheck2,
  FolderOpen,
  HardDrive,
  ShieldCheck,
  FileUp,
  RotateCcw,
  FileDown,
  ChartNoAxesColumn,
  TriangleAlert,
} from 'lucide-react'
import { editor, issue, type Snapshot, type RestoreProof } from './editor'
import { ExportPanel } from './ExportPanel'
import './backups.css'

const labels: Record<string, string> = {
  manual: '수동 백업',
  auto: '자동 백업',
  migration: '버전 이전 전',
  restore: '복원 직전',
  import: '가져온 사본',
}
const kind = (name: string) => name.split('-')[3]?.split('.')[0]
const bytes = (n: number) => (n >= 1048576 ? (n / 1048576).toFixed(1) + ' MiB' : Math.ceil(n / 1024) + ' KiB')
const when = (name: string) => {
  const [d, t] = name.split('-')
  return (
    d.slice(0, 4) +
    '. ' +
    d.slice(4, 6) +
    '. ' +
    d.slice(6) +
    '　' +
    t.slice(0, 2) +
    ':' +
    t.slice(2, 4) +
    ':' +
    t.slice(4)
  )
}
type Props = { data: Snapshot }
type Inspection = RestoreProof & {
  format: number
  app: string
  created: string
  schema: number
  size: number
  counts: Record<string, number>
  active: boolean
}

export function BackupStatus({ data }: Props) {
  const { busy } = useSyncExternalStore(editor.subscribe, editor.get)
  const info = data.backupInfo
  const { autoBackup, autoKeep } = data.display
  const total = Object.values(info.sizes).reduce((v, n) => v + n, 0)
  const last = info.last && data.backups.includes(info.last) ? info.last : ''
  async function update(change: Partial<Snapshot['display']>) {
    const error = await editor.update('display', {
      epoch: data.epoch,
      revision: data.serial,
      display: { ...data.display, ...change },
    })
    if (error) editor.report(error)
  }
  return (
    <div className="backupStatus">
      <div className="vaultStats">
        <div>
          <span>마지막 성공 백업</span>
          <strong>{last ? when(last) : '성공 기록 없음'}</strong>
          <small>
            {last ? labels[kind(last)] + ' · ' + bytes(info.sizes[last]) : '새 백업을 만들어 확인하세요'}
          </small>
        </div>
        <div>
          <span>보관 중인 사본</span>
          <strong>
            {data.backups.length}개 · {bytes(total)}
          </strong>
          <small>자동 {data.backups.filter((n) => kind(n) === 'auto').length}개 포함</small>
        </div>
        <div>
          <span>현재 데이터</span>
          <strong>{bytes(info.dbSize)}</strong>
          <small>
            SQLite v{info.schema} · POP {data.version}
          </small>
        </div>
      </div>
      {info.failure && (
        <div className="notice bad">
          <TriangleAlert />
          <span>백업 상태 확인 필요 · {issue(info.failure)}</span>
          <button className="button" disabled={busy} onClick={() => editor.action('backup')}>
            수동 백업 재시도
          </button>
        </div>
      )}
      <div className="automatic">
        <label>
          <input
            type="checkbox"
            checked={autoBackup}
            disabled={busy}
            onChange={(e) => update({ autoBackup: e.target.checked })}
          />
          변경된 날 하루 한 번 자동 백업
        </label>
        <label>
          자동 사본 보관
          <select
            aria-label="자동 사본 보관"
            value={autoKeep}
            disabled={!autoBackup || busy}
            onChange={(e) => update({ autoKeep: Number(e.target.value) })}
          >
            {[...new Set([7, 14, 30, 60, 90, autoKeep])]
              .sort((a, b) => a - b)
              .map((n) => (
                <option key={n} value={n}>
                  최근 {n}개
                </option>
              ))}
          </select>
        </label>
      </div>
      <small>
        새 자동 백업이 성공하면 오래된 자동 사본만 정리합니다. 수동·이전·복원 직전·가져온 사본은 유지합니다.
      </small>
    </div>
  )
}

function Confirm({ data, check, close }: Props & { check: Inspection; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const node = ref.current!
    node.showModal()
    return () => node.close()
  }, [])
  const { name, serial, prefs_rev, revision, epoch, fingerprint, counts } = check
  const stale =
    epoch !== data.epoch ||
    serial !== data.serial ||
    prefs_rev !== data.prefs.revision ||
    revision !== data.memo.revision
  const active = !!data.focus.session
  return (
    <dialog className="vaultDialog" ref={ref} onCancel={close} aria-label="복원 확인">
      <header>
        <h2>
          <ShieldCheck />
          복원 전 검사 완료
        </h2>
        <small>사본 형식 v{check.format}</small>
      </header>
      <p>
        {check.created ? new Date(check.created).toLocaleString('ko-KR') : '생성 시각 정보 없음'} ·{' '}
        {bytes(check.size)}
      </p>
      <p>
        {check.app ? 'POP ' + check.app : '기존 POP 백업'} · SQLite v{check.schema}
        {check.schema < data.backupInfo.schema ? ' → v' + data.backupInfo.schema + ' 이전 검사 통과' : ''}
      </p>
      <div className="vaultCounts">
        {Object.entries({
          task: '할 일',
          event: '일정',
          focus: '집중 기록',
          note: '메모',
          reviews: '회고',
        }).map(([k, label]) => (
          <div key={k}>
            {label}
            <b>{counts[k] ?? 0}건</b>
          </div>
        ))}
      </div>
      <small>휴지통과 보관 항목을 포함한 원본 건수입니다. 무결성과 DB 구조를 확인했습니다.</small>
      <p className="vaultPath">
        <b>복원 대상</b>　{data.path}&#92;pop.sqlite3
      </p>
      <p>
        현재 기록과 앱 설정을 이 사본으로 교체합니다. 먼저 다른 창의 입력을 저장하세요. 교체 직전 백업을
        남기며 복원 후 다시 검사합니다.
      </p>
      {check.active && <p>사본에 종료되지 않은 세션이 있습니다. 확인되지 않은 시간을 추가하지 않습니다.</p>}
      {(active || stale) && (
        <p role="alert">
          {active
            ? '진행 중인 타이머를 정리한 뒤 다시 검사하세요.'
            : '검사 이후 기록이 바뀌었습니다. 다시 검사하세요.'}
        </p>
      )}
      <footer>
        <button className="button" autoFocus onClick={close}>
          취소
        </button>
        <button
          className="button primary"
          disabled={stale || active}
          onClick={() => {
            close()
            void editor.action('restore', { name, serial, prefs_rev, revision, epoch, fingerprint })
          }}
        >
          확인하고 복원
        </button>
      </footer>
    </dialog>
  )
}

function Vault({ data }: Props) {
  const { busy } = useSyncExternalStore(editor.subscribe, editor.get)
  const [check, show] = useState<Inspection>()
  const [limit, extend] = useState(12)
  const [filter, select] = useState('')
  const picker = useRef<HTMLInputElement>(null)
  async function inspect(value: string | File) {
    const result =
      typeof value === 'string'
        ? await editor.transfer<Inspection>('check-file', { name: value })
        : await editor.transfer<Inspection>('import-file', value)
    if (result) show(result)
  }
  const names = data.backups.filter((n) => !filter || kind(n) === filter)
  return (
    <>
      <header>
        <div>
          <h2>개인 복구용 전체 백업</h2>
          <p>모든 기록과 설정, 민감한 메모를 포함합니다. 암호화되지 않으므로 공유하지 마세요.</p>
        </div>
        <div className="row">
          <input
            ref={picker}
            hidden
            type="file"
            accept=".popbak"
            aria-label="백업 파일 선택"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) void inspect(file)
              e.target.value = ''
            }}
          />
          <button className="button" disabled={busy} onClick={() => picker.current?.click()}>
            <FileUp />
            가져오기
          </button>
          <button className="button primary" disabled={busy} onClick={() => editor.action('backup')}>
            <Archive />
            수동 백업
          </button>
        </div>
      </header>
      <BackupStatus data={data} />
      <div className="vaultFolder">
        <HardDrive />
        <div>
          <b>백업 위치</b>
          <p>{data.path}&#92;backups</p>
        </div>
        <button className="button" onClick={() => editor.command('backups')}>
          <FolderOpen />
          백업 폴더 열기
        </button>
      </div>
      <p>
        디스크 고장에 대비해 .popbak 파일을 다른 드라이브에도 복사하세요. 가져온 파일은 검증 후 이 폴더에
        추가되며 복원은 별도로 확인합니다.
      </p>
      <header className="vaultList">
        <h2>
          백업 기록 <small>{names.length}개</small>
        </h2>
        <select
          aria-label="백업 종류"
          value={filter}
          onChange={(e) => {
            select(e.target.value)
            extend(12)
          }}
        >
          <option value="">전체 종류</option>
          {Object.entries(labels).map(([v, n]) => (
            <option key={v} value={v}>
              {n}
            </option>
          ))}
        </select>
      </header>
      {!names.length && (
        <div className="empty">
          <Archive size={30} />
          <h3>표시할 백업이 없습니다.</h3>
          <p>수동 백업을 만들거나 다른 PC의 사본을 가져올 수 있습니다.</p>
        </div>
      )}
      {names.slice(0, limit).map((name) => (
        <div className="vaultRow" key={name}>
          <FileCheck2 />
          <b>{labels[kind(name)]}</b>
          <span>{when(name)}</span>
          <small>{bytes(data.backupInfo.sizes[name])}</small>
          <code title={name}>{name}</code>
          <button className="button" disabled={busy} onClick={() => inspect(name)}>
            <RotateCcw size={15} />
            검사 및 복원
          </button>
        </div>
      ))}
      {names.length > limit && (
        <button className="small" onClick={() => extend(limit + 12)}>
          더 보기
        </button>
      )}
      {check && <Confirm data={data} check={check} close={() => show(undefined)} />}
    </>
  )
}

export function Backups({ data }: Props) {
  const [tab, change] = useState(0)
  const { busy } = useSyncExternalStore(editor.subscribe, editor.get)
  return (
    <section className="vault">
      <div className="vaultTabs">
        {[ShieldCheck, FileDown, ChartNoAxesColumn].map((Icon, i) => (
          <button
            key={i}
            disabled={busy}
            aria-pressed={tab === i}
            onClick={() => {
              change(i)
              editor.dismiss()
            }}
          >
            <Icon />
            {['전체 백업', '선택 내보내기', 'AI용 주간 요약'][i]}
          </button>
        ))}
      </div>
      {tab === 0 ? <Vault data={data} /> : <ExportPanel key={tab} data={data} weekly={tab === 2} />}
    </section>
  )
}
