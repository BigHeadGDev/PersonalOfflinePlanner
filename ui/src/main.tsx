import { About, StartupNotice } from './About'
import { Backups, BackupStatus } from './Backups'
import { MiniFocus } from './Focus'
import { useEffect, useState, useSyncExternalStore } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Sun,
  Moon,
  FolderOpen,
  Check,
  TriangleAlert,
  LoaderCircle,
  Power,
  X,
  CircleCheck,
  Monitor,
} from 'lucide-react'
import { editor, type Snapshot } from './editor'
import { Brand } from './identity'
import './theme.css'
import './styles.css'
import { Workspace, display } from './Workspace'

const mini = new URLSearchParams(location.search).has('mini')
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
          disabled={busy}
          value={data.display.size}
          onChange={(e) => display(data, { size: Number(e.target.value) })}
        >
          <option value="14">작게</option>
          <option value="15">기본</option>
          <option value="17">크게</option>
        </select>
      </div>
      <div className="setting">
        <h3>통계 주 시작 요일</h3>
        <select
          aria-label="통계 주 시작 요일"
          disabled={busy}
          value={data.display.weekStart}
          onChange={(e) => display(data, { weekStart: Number(e.target.value) })}
        >
          {Array.from('일월화수목금토').map((s, i) => (
            <option key={s} value={i}>
              {s}요일
            </option>
          ))}
        </select>
      </div>
      <div className="setting">
        <h3>집중 합계 표시</h3>
        <select
          aria-label="집중 합계 표시"
          disabled={busy}
          value={data.display.timeFormat}
          onChange={(e) => display(data, { timeFormat: e.target.value === 'clock' ? 'clock' : 'units' })}
        >
          <option value="units">2시간 10분</option>
          <option value="clock">02:10</option>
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
      <BackupStatus data={data} />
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
      <About version={data.version} />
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
          <MiniFocus data={data} environment={environment} />
        </main>
      ) : (
        <Workspace
          data={data}
          dark={dark}
          environment={environment}
          busy={busy || locked}
          backups={<Backups data={data} />}
          settings={<Settings data={data} />}
          status={<Status />}
          alerts={
            <>
              <StartupNotice />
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
