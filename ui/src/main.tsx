import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Sun,
  Moon,
  Settings2,
  Archive,
  FolderOpen,
  NotebookPen,
  Check,
  HardDrive,
  ShieldCheck,
  PictureInPicture2,
  TriangleAlert,
  LoaderCircle,
  Save,
  RotateCcw,
  Power,
  X,
  Maximize2,
  ChevronRight,
  ArrowLeft,
  CircleCheck,
  RefreshCw,
  Monitor,
  FileCheck2,
} from 'lucide-react'
import { editor, type Snapshot } from './editor'
import { Brand, Hills } from './identity'
import './theme.css'
import './styles.css'

const mini = new URLSearchParams(location.search).has('mini')
const labels = ['오늘', '백업 및 복원', '설정']
const icons = [Sun, Archive, Settings2]
const dateText = (date: Date) =>
  date.toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })
const stamp = (s: string) =>
  new Date(s).toLocaleString('ko-KR', { month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit' })
function describe(name: string) {
  const [date, time, , kind] = name.split('-')
  return {
    at:
      date.slice(0, 4) +
      '. ' +
      date.slice(4, 6) +
      '. ' +
      date.slice(6) +
      '　' +
      time.slice(0, 2) +
      ':' +
      time.slice(2, 4) +
      ':' +
      time.slice(4),
    label: kind.startsWith('manual')
      ? '수동 백업'
      : kind.startsWith('restore')
        ? '복원 직전'
        : '버전 이전 전',
  }
}
function useEditor() {
  return useSyncExternalStore(editor.subscribe, editor.get)
}
function Status() {
  const { stage, busy } = useEditor()
  return (
    <span className={'status ' + stage}>
      {stage === 'failed' || stage === 'conflict' ? (
        <TriangleAlert />
      ) : stage === 'saved' && !busy ? (
        <CircleCheck />
      ) : (
        <LoaderCircle />
      )}
      {busy
        ? '처리 중'
        : {
            loading: '연결 중',
            saved: '저장됨',
            dirty: '저장 대기',
            saving: '저장 중',
            failed: '저장 실패',
            conflict: '변경 충돌',
          }[stage]}
    </span>
  )
}
function Memo() {
  const { data, draft, stage, locked, busy } = useEditor()
  const input = useRef<HTMLTextAreaElement>(null)
  return (
    <section className="memo">
      <header>
        <h2>
          <NotebookPen />
          메모
        </h2>
        <div className="row">
          <Status />
          {!mini && (
            <button className="icon" title="미니 창 열기" onClick={() => editor.command('mini')}>
              <PictureInPicture2 />
            </button>
          )}
        </div>
      </header>
      <div className="paper">
        <textarea
          ref={input}
          aria-label="메모 내용"
          value={draft}
          placeholder="지금 떠오른 생각을 적어 두세요."
          maxLength={100000}
          spellCheck={false}
          onCompositionStart={() => editor.composition(true)}
          onCompositionEnd={() => editor.composition(false)}
          onChange={(e) => editor.edit(e.target.value)}
          readOnly={locked || busy}
          onKeyDown={(e) => {
            if (e.key === 's' && e.ctrlKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              void editor.flush()
            }
          }}
        />
        <footer>
          <span>{draft.length.toLocaleString()}자</span>
          <span>
            {data?.memo.revision ? '최근 저장 ' + stamp(data.memo.updated) : '입력하면 자동 저장됩니다'}
          </span>
        </footer>
      </div>
      {stage === 'failed' && (
        <div className="problem" role="alert">
          <p>
            저장하지 못했습니다. 창을 닫지 말고 폴더 권한과 남은 공간을 확인하세요. 입력은 이 창에 남아
            있습니다.
          </p>
          <button className="button" onClick={() => editor.flush()}>
            <RefreshCw />
            다시 시도
          </button>
        </div>
      )}
      {stage === 'conflict' && (
        <div className="problem" role="alert">
          <b>다른 창 또는 복원 작업에서 메모가 바뀌었습니다.</b>
          <p>위 내 초안과 아래 최신본을 비교하고 필요하면 직접 합쳐 주세요.</p>
          <pre>{data?.memo.body || '빈 메모'}</pre>
          <div className="row">
            <button className="button" onClick={() => editor.resolve(false)}>
              최신본 사용
            </button>
            <button className="button primary" onClick={() => editor.resolve(true)}>
              내 초안으로 교체
            </button>
          </div>
        </div>
      )}
      {!mini && (
        <div className="memoFoot">
          <span>
            <HardDrive />이 PC에만 저장
          </span>
          <button
            className="button"
            onClick={() => editor.flush()}
            disabled={busy || locked || stage === 'saved' || stage === 'conflict'}
          >
            <Save />
            지금 저장 <kbd>Ctrl S</kbd>
          </button>
        </div>
      )}
    </section>
  )
}
function Backups({ data }: { data: Snapshot }) {
  const [chosen, choose] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const { busy } = useEditor()
  return (
    <div className="storage">
      <header>
        <h2>로컬 백업</h2>
        <button className="button primary" disabled={busy} onClick={() => editor.action('backup')}>
          <Archive />
          수동 백업
        </button>
      </header>
      <p>
        저장된 메모와 설정을 함께 보관합니다. 복원하기 전에 다른 창의 입력을 저장하세요. 같은 드라이브에만 둔
        사본은 디스크 고장에 대비할 수 없습니다.
      </p>
      <div className="location">
        <FolderOpen />
        <div>
          <b>백업 위치</b>
          <p>{data.path}\\backups</p>
        </div>
        <button className="button" onClick={() => editor.command('folder')}>
          상위 폴더 열기
        </button>
      </div>
      <h3>
        백업 기록 <small>{data.backups.length}개</small>
      </h3>
      {data.backups.length === 0 && (
        <div className="empty">
          <Archive size={32} />
          <h3>아직 백업이 없습니다.</h3>
          <p>수동 백업을 만들면 여기서 복원할 수 있습니다.</p>
        </div>
      )}
      {data.backups.map((name) => (
        <div className="backup" key={name}>
          <FileCheck2 />
          <div>
            <b>{describe(name).label}</b>
            <p>{describe(name).at}</p>
          </div>
          <button
            className="button"
            disabled={busy}
            onClick={() => {
              choose(name)
              dialog.current?.showModal()
            }}
          >
            <RotateCcw />
            복원
          </button>
        </div>
      ))}
      <dialog ref={dialog} aria-label="복원 확인">
        <h2>이 백업으로 복원할까요?</h2>
        {chosen && (
          <p>
            {describe(chosen).at} · {describe(chosen).label}
          </p>
        )}
        <p>
          현재 메모와 설정을 선택한 시점의 내용으로 바꿉니다. 파일을 검증하고 복원 직전 백업을 만든 뒤
          진행합니다.
        </p>
        <footer>
          <button className="button" onClick={() => dialog.current?.close()}>
            취소
          </button>
          <button
            className="button primary"
            onClick={() => {
              dialog.current?.close()
              void editor.action('restore', chosen)
            }}
          >
            확인하고 복원
          </button>
        </footer>
      </dialog>
    </div>
  )
}
function Settings({ data }: { data: Snapshot }) {
  const { busy } = useEditor()
  return (
    <div className="settings">
      <h2>앱 환경</h2>
      <div className="setting">
        <div>
          <h3>화면 테마</h3>
          <p>메인 창과 미니 창에 함께 적용됩니다.</p>
        </div>
        <div className="toggle">
          {(['light', 'dark'] as const).map((theme) => (
            <button
              key={theme}
              disabled={busy}
              aria-pressed={data.prefs.theme === theme}
              onClick={() => editor.action('preferences', { theme })}
            >
              {theme === 'dark' ? (
                <>
                  <Moon />
                  차콜
                </>
              ) : (
                <>
                  <Sun />
                  아이보리
                </>
              )}
            </button>
          ))}
        </div>
      </div>
      <div className="setting">
        <div>
          <h3>메인 창 닫기 (X)</h3>
          <p>최소화 버튼은 항상 작업 표시줄로 보냅니다.</p>
        </div>
        <select
          aria-label="메인 창 닫기"
          disabled={busy}
          value={data.prefs.close_action}
          onChange={(e) =>
            editor.action('preferences', { close_action: e.target.value === 'exit' ? 'exit' : 'tray' })
          }
        >
          <option value="tray">트레이로 숨기기</option>
          <option value="exit">완전 종료</option>
        </select>
      </div>
      <div className="setting">
        <div>
          <h3>Windows 시작 시 자동 실행</h3>
          <p>시작 프로그램에 등록하지 않습니다.</p>
        </div>
        <span>꺼짐</span>
      </div>
      <h2>로컬 데이터</h2>
      <div className="setting">
        <div>
          <h3>저장 위치</h3>
          <p>{data.path}</p>
        </div>
        <button className="button" onClick={() => editor.command('folder')}>
          <FolderOpen />
          폴더 열기
        </button>
      </div>
      <div className="setting">
        <div>
          <h3>Personal Offline Planner</h3>
          <p>
            버전 {data.version} ·{' '}
            {data.profile === 'user' ? '사용자' : data.profile === 'test' ? '테스트' : '개발'} 환경
          </p>
        </div>
        <button className="button" onClick={() => editor.command('exit')}>
          <Power />
          완전 종료
        </button>
      </div>
    </div>
  )
}
function App() {
  const { data, error, message, stage, busy, locked } = useEditor()
  const [page, nav] = useState(0)
  const [day, setDay] = useState(new Date())
  useEffect(() => {
    const midnight = new Date()
    midnight.setHours(24, 0, 0, 0)
    const handle = setTimeout(() => setDay(new Date()), midnight.getTime() - Date.now() + 100)
    return () => clearTimeout(handle)
  }, [day])
  const go = (i: number) => {
    if (locked || busy) return
    if (page === 0 && i !== 0 && stage !== 'saved') {
      void editor.flush().then((ok) => {
        if (ok) nav(i)
      })
    } else nav(i)
    editor.dismiss()
  }
  if (!data)
    return (
      <div className="shell loading">
        <Brand />
        {error ? (
          <>
            <p>{error}</p>
            <button className="button" onClick={editor.refresh}>
              다시 연결
            </button>
          </>
        ) : (
          '저장소를 여는 중입니다.'
        )}
      </div>
    )
  const dark = data.prefs.theme === 'dark'
  const environment = data.profile === 'test' ? '테스트' : data.profile === 'dev' ? '개발용' : ''
  const alert = (error || message) && (
    <div className={'notice ' + (error ? 'bad' : '')} role="status">
      {error ? <TriangleAlert /> : <Check />}
      <span>{error || message}</span>
      <button className="icon" aria-label="알림 닫기" onClick={editor.dismiss}>
        <X />
      </button>
    </div>
  )
  return (
    <div className={'shell ' + (dark ? 'dark ' : '') + (mini ? 'mini' : '')}>
      {mini ? (
        <main>
          <header className="miniTitle">
            <b>POP　·　{environment || '로컬'}</b>
            <button className="icon" title="메인 창 복귀" onClick={() => editor.command('main')}>
              <Maximize2 />
            </button>
          </header>
          {alert}
          <Memo />
        </main>
      ) : (
        <>
          <aside>
            <Brand />
            <nav>
              {labels.map((label, i) => {
                const Icon = icons[i]
                return (
                  <button
                    key={label}
                    title={label}
                    aria-current={page === i ? 'page' : undefined}
                    onClick={() => go(i)}
                  >
                    <Icon />
                    <span>{label}</span>
                  </button>
                )
              })}
            </nav>
            <div className="bottom">
              <div className="profile">
                <HardDrive />
                <span>{environment || '로컬 저장'}</span>
              </div>
              <button
                className="icon"
                title={dark ? '아이보리 테마' : '차콜 테마'}
                onClick={() => editor.action('preferences', { theme: dark ? 'light' : 'dark' })}
              >
                {dark ? <Sun /> : <Moon />}
              </button>
            </div>
          </aside>
          <main>
            <div className="inside">
              <header className="title">
                <div className="row">
                  <h1>{labels[page]}</h1>
                  {page === 0 && <span>{dateText(day)}</span>}
                </div>
                <div className="row">
                  {environment && <span className="env">{environment}</span>}
                  {page !== 0 ? (
                    <button className="button" onClick={() => go(0)}>
                      <ArrowLeft />
                      오늘
                    </button>
                  ) : (
                    <button
                      disabled={busy || locked}
                      className="button primary"
                      onClick={() => editor.action('backup')}
                    >
                      <Archive />
                      수동 백업
                    </button>
                  )}
                </div>
              </header>
              {alert}
              {data.warning && (
                <div className="notice bad">
                  <TriangleAlert />
                  <span>
                    이전 실행이 정상적으로 종료되지 않았습니다. 마지막 저장 내용을 확인하세요. 확인되지 않은
                    시간은 합산하지 않았습니다.
                  </span>
                  <button className="button" onClick={() => editor.action('ack')}>
                    확인
                  </button>
                </div>
              )}
              {data.timer.phase === 'review' && (
                <div className="notice">집중 기록 검토 대기 · 확인된 시간 {data.timer.confirmed}초</div>
              )}
              {page === 0 ? (
                <div className="today">
                  <Memo />
                  <div className="side">
                    <section className="scenery">
                      <Hills />
                      <div>
                        <PictureInPicture2 />
                        미니 창
                      </div>
                      <h2>
                        작은 창에서
                        <br />
                        이어서 쓰기
                      </h2>
                      <button className="button primary" onClick={() => editor.command('mini')}>
                        미니 창 열기
                        <ChevronRight />
                      </button>
                    </section>
                    <section className="summary">
                      <header>
                        <h2>최근 백업</h2>
                        <button title="백업 기록 열기" className="icon" onClick={() => go(1)}>
                          <ChevronRight />
                        </button>
                      </header>
                      <div className="info">
                        <ShieldCheck />
                        <div>
                          <b>{data.backups.length ? describe(data.backups[0]).at : '백업 기록 없음'}</b>
                          <p>
                            {data.backups.length
                              ? '저장된 사본 ' + data.backups.length + '개'
                              : '수동 백업으로 현재 기록을 보관하세요.'}
                          </p>
                        </div>
                      </div>
                    </section>
                    <section className="summary">
                      <header>
                        <h2>창 동작</h2>
                        <button title="창 설정" className="icon" onClick={() => go(2)}>
                          <Settings2 />
                        </button>
                      </header>
                      <div className="info">
                        <Monitor />
                        <div>
                          <b>
                            {data.prefs.close_action === 'tray'
                              ? '닫으면 트레이에서 대기'
                              : '닫으면 완전 종료'}
                          </b>
                          <p>
                            {data.prefs.close_action === 'tray'
                              ? '트레이 아이콘을 두 번 눌러 복귀합니다.'
                              : '저장을 마친 뒤 모든 창을 닫습니다.'}
                          </p>
                        </div>
                      </div>
                    </section>
                  </div>
                </div>
              ) : page === 1 ? (
                <Backups data={data} />
              ) : (
                <Settings data={data} />
              )}
            </div>
          </main>
        </>
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
