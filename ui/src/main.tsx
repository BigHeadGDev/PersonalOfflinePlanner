import { MiniFocus } from './Focus'
import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Sun,
  Moon,
  Archive,
  FolderOpen,
  NotebookPen,
  Check,
  HardDrive,
  PictureInPicture2,
  TriangleAlert,
  LoaderCircle,
  Save,
  RotateCcw,
  Power,
  X,
  Maximize2,
  CircleCheck,
  RefreshCw,
  Monitor,
  FileCheck2,
} from 'lucide-react'
import { editor, type Snapshot } from './editor'
import { Brand } from './identity'
import './theme.css'
import './styles.css'
import { Workspace, display } from './Workspace'

const mini = new URLSearchParams(location.search).has('mini')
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
          {mini ? '메모' : '빠른 메모장'}
        </h2>
        <div className="row">
          <Status />
          {!mini && (
            <button className="icon" title="미니 창 열기" onClick={() => editor.openMini('memo')}>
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
        할 일, 일정, 집중 기록, 메모와 설정을 함께 보관합니다. 복원하기 전에 다른 창의 입력을 저장하세요. 같은
        드라이브에만 둔 사본은 디스크 고장에 대비할 수 없습니다.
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
          현재 할 일, 일정, 집중 기록, 메모와 설정을 선택한 시점의 내용으로 바꿉니다. 파일을 검증하고 복원
          직전 백업을 만든 뒤 진행합니다.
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
          <h3>공부 관리</h3>
          <p>숨겨도 기존 과목, 교재와 공부 기록은 유지됩니다.</p>
        </div>
        <button
          className="button"
          disabled={busy}
          onClick={() => display(data, { studyHidden: !data.display.studyHidden })}
        >
          {data.display.studyHidden ? '공부 관리 표시' : '공부 관리 숨기기'}
        </button>
      </div>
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
              aria-pressed={!data.display.system && data.prefs.theme === theme}
              onClick={async () => {
                if (data.display.system) await display(data, { system: false })
                await editor.action('preferences', { theme })
              }}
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
          <button aria-pressed={data.display.system} onClick={() => display(data, { system: true })}>
            <Monitor />
            시스템
          </button>
        </div>
      </div>
      <div className="setting">
        <h3>글자 크기</h3>
        <select
          aria-label="글자 크기"
          value={data.display.size}
          onChange={(e) => display(data, { size: Number(e.target.value) })}
        >
          <option value="14">작게</option>
          <option value="15">기본</option>
          <option value="17">크게</option>
        </select>
      </div>
      <div className="setting">
        <h3>화면 밀도</h3>
        <div className="toggle">
          <button aria-pressed={!data.display.compact} onClick={() => display(data, { compact: false })}>
            기본
          </button>
          <button aria-pressed={data.display.compact} onClick={() => display(data, { compact: true })}>
            촘촘하게
          </button>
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
  const { data, error, message, busy, locked } = useEditor()
  const [systemDark, change] = useState(matchMedia('(prefers-color-scheme: dark)').matches)
  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme: dark)')
    const update = () => change(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])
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
  const dark = data.display.system ? systemDark : data.prefs.theme === 'dark'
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
    <div
      style={{ fontSize: data.display.size }}
      className={
        'shell ' + (data.display.compact ? 'compact ' : '') + (dark ? 'dark ' : '') + (mini ? 'mini' : '')
      }
    >
      {mini ? (
        <main>
          {alert}
          <MiniFocus data={data} environment={environment} memo={<Memo />} />
        </main>
      ) : (
        <Workspace
          data={data}
          dark={dark}
          environment={environment}
          busy={busy || locked}
          memo={<Memo />}
          backups={<Backups data={data} />}
          settings={<Settings data={data} />}
          status={<Status />}
          alerts={
            <>
              {alert}{' '}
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
            </>
          }
        />
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
