import type { Display, Entry, Slot, Movement, Preview } from './plan'
export type Preferences = { theme: 'light' | 'dark'; close_action: 'tray' | 'exit'; revision: number }
import type { Focus, Log } from './time'
export type Snapshot = {
  study: import('./study').Library
  focus: Focus
  records: Log[]
  serial: number
  display: Display
  items: Entry[]
  occurrences: Record<string, Slot>
  history: Record<string, Movement[]>
  undo: string
  epoch: string
  path: string
  profile: 'dev' | 'test' | 'user'
  version: string
  warning: boolean
  memo: { body: string; updated: string; revision: number; id: string; event: string }
  prefs: Preferences
  backups: string[]
  timer: { phase: 'idle' | 'active' | 'review'; confirmed: number }
}
declare global {
  interface Window {
    popPrepare: () => Promise<boolean>
    popCancel: () => void
    popMessage: (message: string) => void
    popRefresh: () => void
    popHidden?: boolean
  }
}

const token = location.hash.slice(1)
class Failed extends Error {
  constructor(public status: number) {
    super('POP request failed')
  }
}
async function api<T>(path: string, payload?: unknown): Promise<T> {
  const response = await fetch('/api/' + path, {
    method: payload === undefined ? 'GET' : 'POST',
    headers: { 'X-POP': token, 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    cache: 'no-store',
    signal: AbortSignal.timeout(8000),
  })
  if (!response.ok) throw new Failed(response.status)
  const data = await response.json()
  if (data?.focus) data.focus.received = performance.now()
  return data
}

type Model = {
  data?: Snapshot
  draft: string
  stage: 'loading' | 'saved' | 'dirty' | 'saving' | 'failed' | 'conflict'
  locked: boolean
  busy: boolean
  message: string
  error: string
}

class Editor {
  hasDraft = false
  focusDraft = false
  sound = (volume: number) =>
    api('sound/' + volume, {}).catch(() => this.report('알림음을 재생할 수 없습니다.'))
  private listeners = new Set<() => void>()
  private bus = new BroadcastChannel('pop-' + token)
  private pending?: Promise<boolean>
  private retry?: { event: string; revision: number; body: string; epoch: string }
  private debounce?: number
  private refreshId = 0
  private composing = false
  private again = false
  private model: Model = { draft: '', stage: 'loading', locked: false, busy: false, message: '', error: '' }
  subscribe = (fn: () => void) => {
    this.listeners.add(fn)
    return () => {
      this.listeners.delete(fn)
    }
  }
  get = () => this.model
  private set(delta: Partial<Model>) {
    this.model = { ...this.model, ...delta }
    this.listeners.forEach((fn) => fn())
  }

  constructor() {
    this.bus.onmessage = this.refresh
    window.addEventListener('focus', this.refresh)
    window.addEventListener('blur', () => {
      if (this.model.stage === 'dirty') void this.flush()
    })
    window.popRefresh = this.refresh
    window.popPrepare = async () => {
      if (!this.model.data) return true
      if (this.model.busy || this.composing || this.hasDraft || this.focusDraft) return false
      this.set({ locked: true })
      return (await this.flush()) && this.model.stage === 'saved'
    }
    window.popCancel = () => this.set({ locked: false })
    window.popMessage = (error) => this.set({ error })
    void this.refresh()
  }

  refresh = async () => {
    if (this.pending || this.model.busy) {
      this.again = true
      return
    }
    const id = ++this.refreshId
    try {
      const data = await api<Snapshot>('state')
      if (this.refreshId !== id) return
      const { stage, data: previous } = this.model
      if (!previous || stage === 'saved') {
        this.set({ data, draft: data.memo.body, stage: 'saved', ...(!previous ? { error: '' } : {}) })
      } else if (data.epoch !== previous.epoch || data.memo.revision !== previous.memo.revision) {
        if (this.retry && data.epoch === this.retry.epoch && data.memo.event === this.retry.event) {
          return // response lost; retry the original mutation to acknowledge it
        }
        this.conflict(data)
      } else this.set({ data })
    } catch {
      if (id === this.refreshId)
        this.set({ error: '저장소를 읽을 수 없습니다. 연결과 폴더 권한을 확인하세요.' })
    }
  }
  private conflict(data?: Snapshot) {
    clearTimeout(this.debounce)
    this.retry = undefined
    this.set({ stage: 'conflict', ...(data ? { data } : {}) })
  }
  edit = (draft: string) => {
    if (this.model.locked || this.model.busy || !this.model.data) return
    clearTimeout(this.debounce)
    if (this.model.stage === 'conflict') {
      this.set({ draft })
      return
    }
    this.set({ draft, stage: 'dirty', message: '' })
    if (!this.composing) this.debounce = window.setTimeout(() => void this.flush(), 500)
  }
  composition = (value: boolean) => {
    this.composing = value
    if (value) clearTimeout(this.debounce)
    else if (this.model.stage === 'dirty') this.edit(this.model.draft)
  }

  flush = (): Promise<boolean> => {
    clearTimeout(this.debounce)
    if (this.pending) return this.pending
    if (!this.model.data || this.composing || this.model.stage === 'conflict') return Promise.resolve(false)
    if (this.model.stage === 'saved') return Promise.resolve(true)
    ++this.refreshId
    this.pending = this.write().finally(() => {
      this.pending = undefined
      if (this.again) {
        this.again = false
        void this.refresh()
      }
    })
    return this.pending
  }
  private async write() {
    while (true) {
      const base = this.model.data!
      const mutation = this.retry ?? {
        epoch: base.epoch,
        revision: base.memo.revision,
        body: this.model.draft,
        event: crypto.randomUUID(),
      }
      this.retry = mutation
      this.set({ stage: 'saving' })
      try {
        const data = await api<Snapshot>('memo', mutation)
        this.retry = undefined
        this.bus.postMessage('changed')
        if (data.memo.body === this.model.draft) {
          this.set({ data, stage: 'saved', error: '' })
          return true
        }
        this.set({ data, stage: 'dirty' })
        if (this.composing) return false
      } catch (e) {
        if (e instanceof Failed && e.status === 409) {
          this.conflict()
          this.again = true
        } else {
          if (e instanceof Failed && e.status === 422) this.retry = undefined
          this.set({ stage: 'failed' })
        }
        return false
      }
    }
  }

  resolve = async (useMine: boolean) => {
    const current = this.model.data!
    const latest = await api<Snapshot>('state').catch(() => null)
    if (!latest) {
      this.set({ error: '최신본을 확인할 수 없습니다. 다시 시도하세요.' })
      return
    }
    if (latest.epoch !== current.epoch || latest.memo.revision !== current.memo.revision) {
      this.conflict(latest)
      this.set({ error: '최신본이 변경되었습니다. 내용을 다시 비교하세요.' })
      return
    }
    this.set({
      data: latest,
      stage: useMine ? 'dirty' : 'saved',
      error: '',
      draft: useMine ? this.model.draft : latest.memo.body,
    })
    if (useMine) await this.flush()
  }

  action = async (
    kind: 'backup' | 'restore' | 'preferences' | 'ack',
    value?: string | Partial<Preferences>,
  ) => {
    if (this.model.locked || this.model.busy || !this.model.data) return
    if (kind === 'restore' && this.model.data.focus.session) {
      this.set({ error: '진행 중인 세션을 종료한 뒤 복원하세요.' })
      return
    }
    if (kind === 'restore' && (this.hasDraft || this.focusDraft)) {
      this.set({ error: '입력 중인 항목을 먼저 저장하거나 취소하세요.' })
      return
    }
    const before = this.model.data
    this.set({ busy: true, error: '', message: '' })
    ++this.refreshId
    try {
      if (!(await this.flush())) {
        this.set({ error: '메모 저장 상태를 먼저 확인하세요.' })
        return
      }
      const d = this.model.data!
      const payload =
        kind === 'preferences'
          ? {
              epoch: before.epoch,
              revision: before.prefs.revision,
              theme: before.prefs.theme,
              close_action: before.prefs.close_action,
              ...(value as Partial<Preferences>),
            }
          : kind === 'restore'
            ? {
                name: value,
                epoch: d.epoch,
                revision: d.memo.revision,
                prefs_rev: d.prefs.revision,
                serial: before.serial,
              }
            : {}
      const data = await api<Snapshot>(kind, payload)
      this.set({
        data,
        draft: data.memo.body,
        stage: 'saved',
        message:
          kind === 'backup'
            ? '백업 파일을 만들고 무결성을 확인했습니다.'
            : kind === 'restore'
              ? '복원했습니다. 이전 내용은 복원 직전 백업에 남아 있습니다.'
              : '',
      })
      this.bus.postMessage('changed')
    } catch (e) {
      const code = e instanceof Failed ? e.status : 0
      this.set({
        error:
          code === 409
            ? '다른 창에서 변경했습니다. 최신 상태를 확인한 뒤 다시 시도하세요.'
            : code === 422
              ? '백업이 손상되었거나 호환되지 않습니다. 원본을 유지했습니다.'
              : '요청 결과를 확인할 수 없습니다. 폴더 권한과 디스크 공간을 확인하세요.',
      })
      this.again = true
    } finally {
      this.set({ busy: false })
      if (this.again) {
        this.again = false
        void this.refresh()
      }
    }
  }
  preview = (payload: object) => api<Preview[]>('batch', { ...payload, preview: true })
  expand = async (center: string) => {
    try {
      const data = await api<Snapshot>('range', { center })
      if (data.serial !== this.model.data?.serial || data.epoch !== this.model.data?.epoch) {
        this.bus.postMessage('changed')
        await this.refresh()
      }
    } catch {
      this.report('이 기간의 반복 일정을 불러올 수 없습니다. 날짜를 다시 선택하세요.')
    }
  }
  update = async (path: 'study' | 'focus' | 'item' | 'display' | 'link' | 'batch', payload: object) => {
    if (this.model.busy || this.model.locked) return '앞선 저장이 끝나면 다시 시도하세요.'
    this.set({ busy: true, error: '', message: '' })
    ++this.refreshId
    try {
      if (!(await this.flush())) return '메모 탭의 저장 상태를 확인하세요.'
      if (path === 'link') {
        if (!(await api<{ accepted: boolean }>(path, payload)).accepted) return '브라우저를 열 수 없습니다.'
      } else {
        const data = await api<Snapshot>(path, payload)
        this.set({ data, draft: data.memo.body, stage: 'saved' })
        this.bus.postMessage('changed')
      }
      return ''
    } catch (e) {
      this.again = true
      if (e instanceof Failed && e.status === 412)
        return '다른 기록과 시간이 겹칩니다. 시간 구간을 확인하세요.'
      return e instanceof Failed && e.status === 409
        ? '변경 충돌이 있습니다. 최신본과 비교한 뒤 다시 저장하세요.'
        : e instanceof Failed && e.status === 422
          ? path === 'study'
            ? '사용한 교재의 단위, 완료 범위와 전체 분량을 확인하세요.'
            : '날짜, 시각, 링크 또는 입력 길이를 확인하세요.'
          : '처리 결과를 확인하지 못했습니다. 폴더 권한을 확인하고 다시 시도하세요.'
    } finally {
      this.set({ busy: false })
      if (this.again) {
        this.again = false
        void this.refresh()
      }
    }
  }
  report = (error: string) => this.set({ error })
  openMini = (view: 'timer' | 'memo') => {
    // Only send the requested view. The profile's loopback origin changes on restart.
    try {
      localStorage.removeItem('pop-mini-view')
      localStorage.setItem('pop-mini-view', view)
    } catch {
      /* Opening the window still works with browser storage disabled. */
    }
    return this.command('mini')
  }
  command = async (name: 'mini' | 'main' | 'folder' | 'exit') => {
    try {
      if (!(await api<{ accepted: boolean }>('window/' + name, {})).accepted) throw new Error()
    } catch {
      if (!this.model.locked) this.set({ error: '창 동작을 실행할 수 없습니다. 잠시 후 다시 시도하세요.' })
    }
  }
  dismiss = () => this.set({ message: '', error: '' })
}
export const editor = new Editor()
