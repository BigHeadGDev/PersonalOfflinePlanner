import { useEffect, useState } from 'react'
import { ArrowUpRight, RefreshCw, Download, X } from 'lucide-react'
import { api } from './editor'
import './about.css'

type Info = {
  edition: string
  auto: boolean
  skip: string
  status: string
  success: number
  available: boolean
  notify: boolean
  tag: string
  notes: string
  file: boolean
}
const results: Record<string, string> = {
  idle: '아직 이 실행에서 확인하지 않았습니다.',
  new: '새 정식 버전이 있습니다.',
  current: '최신 정식 버전입니다.',
  offline: 'GitHub에 연결할 수 없습니다. 네트워크 연결을 확인하세요.',
  limited: 'GitHub에서 요청을 제한했습니다. 나중에 다시 시도하세요.',
  none: '확인 가능한 공개 정식 버전이 없습니다.',
  invalid: '정식 배포 정보를 확인할 수 없습니다.',
  busy: '다른 확인 작업이 진행 중입니다.',
}
function request(action: string, tag = '') {
  return api<Info>('updates', { action, tag })
}

export function StartupNotice() {
  const [tag, show] = useState('')
  useEffect(() => {
    let alive = true
    void request('startup')
      .then((r) => {
        if (alive && r.notify) show(r.tag)
      })
      .catch(() => {})
    const dismiss = () => show('')
    window.addEventListener('pop-update-read', dismiss)
    return () => {
      alive = false
      window.removeEventListener('pop-update-read', dismiss)
    }
  }, [])
  return tag ? (
    <div className="notice" role="status">
      <span>POP {tag} 업데이트가 있습니다. 설정의 프로그램 정보에서 확인하세요.</span>
      <button className="icon" aria-label="업데이트 알림 닫기" onClick={() => show('')}>
        <X />
      </button>
    </div>
  ) : null
}
export function About({ version }: { version: string }) {
  const [info, set] = useState<Info>(),
    [busy, wait] = useState(false),
    [error, fail] = useState(false)
  async function act(op: string, tag = '') {
    wait(true)
    fail(false)
    try {
      set(await request(op, tag))
    } catch {
      fail(true)
    } finally {
      wait(false)
    }
  }
  useEffect(() => {
    void act('status')
    window.dispatchEvent(new Event('pop-update-read'))
  }, [])
  return (
    <section className="aboutPop">
      <h2>프로그램 정보</h2>
      <div className="setting">
        <div>
          <h3>Personal Offline Planner · {version}</h3>
          <p>{info?.edition} · Windows x64</p>
        </div>
        <button className="button primary" disabled={busy} onClick={() => act('check')}>
          <RefreshCw size={16} />
          업데이트 확인
        </button>
      </div>
      <div className="setting">
        <div>
          <label>
            <input
              type="checkbox"
              checked={!!info?.auto}
              disabled={!info || busy}
              onChange={(e) => act(e.target.checked ? 'on' : 'off')}
            />{' '}
            시작 시 자동으로 업데이트 확인
          </label>
          <p>
            하루 한 번까지 GitHub에 정식 버전만 확인합니다. 개인 기록은 보내지 않으며 자동으로 다운로드하거나
            설치하지 않습니다.
          </p>
        </div>
      </div>
      <div className="releaseInfo" role="status">
        <b>
          {error
            ? '처리할 수 없습니다. 잠시 후 다시 시도하세요.'
            : busy
              ? '확인 중…'
              : info && results[info.status]}{' '}
          {!busy && !error && info?.tag}
        </b>
        {!!info?.success && (
          <small>마지막 확인 성공 · {new Date(info.success * 1000).toLocaleString('ko-KR')}</small>
        )}
        {info?.tag && (
          <>
            {info.notes && <pre tabIndex={0}>{info.notes}</pre>}
            <div className="row">
              {info.available && info.file && (
                <button className="button primary" disabled={busy} onClick={() => act('download', info.tag)}>
                  <Download size={16} />
                  {info.edition === '설치형' ? '설치 파일 EXE' : '포터블 ZIP'} 다운로드
                </button>
              )}
              <button className="button" disabled={busy} onClick={() => act('page', info.tag)}>
                공식 배포 페이지
                <ArrowUpRight size={16} />
              </button>
              {info.available && info.skip !== info.tag && (
                <button className="small" disabled={busy} onClick={() => act('skip', info.tag)}>
                  이 버전 알림 건너뛰기
                </button>
              )}
            </div>
          </>
        )}
        {info?.skip && (
          <button className="small" disabled={busy} onClick={() => act('unskip')}>
            {info.skip} 알림 다시 받기
          </button>
        )}
      </div>
    </section>
  )
}
