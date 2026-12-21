import type { Display, Item, Entry, Slot, Movement, Preview } from './plan'
export type Preferences = { theme: 'light' | 'dark'; close_action: 'tray' | 'exit'; revision: number }
import { entry, newNote, defaultNote, refs, info } from './notes'
import type { Focus, Log } from './time'
export type Reflection = { week: string; good: string; delayed: string; adjust: string }
export type RestoreProof = {
  name: string
  epoch: string
  serial: number
  revision: number
  prefs_rev: number
  fingerprint: string
}
export type Snapshot = {
  backupInfo: {
    dbSize: number
    last: string
    failure: string
    autoDay: string
    schema: number
    sizes: Record<string, number>
  }
  reviews: Record<string, { value: Reflection; revision: number }>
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
    popIdle: () => boolean
  }
}

const token = location.hash.slice(1)
class Failed extends Error {
  constructor(
    public status: number,
    public code = '',
  ) {
    super('POP request failed')
  }
}
export async function api<T>(path: string, payload?: unknown): Promise<T> {
  const response = await fetch('/api/' + path, {
    method: payload === undefined ? 'GET' : 'POST',
    headers: {
      'X-POP': token,
      'Content-Type': payload instanceof File ? 'application/octet-stream' : 'application/json',
    },
    body: payload instanceof File ? payload : JSON.stringify(payload),
    cache: 'no-store',
    signal: AbortSignal.timeout(
      ['updates', 'import-file', 'check-file', 'backup', 'restore', 'export'].includes(path) ? 180000 : 8000,
    ),
  })
  if (!response.ok) throw new Failed(response.status, (await response.json().catch(() => ({}))).error)
  const data = await response.json()
  if (data?.focus) data.focus.received = performance.now()
  return data
}

export function issue(code: string) {
  return (
    (
      {
        permission: '폴더나 파일에 접근할 수 없습니다. 권한을 확인하세요.',
        space: '디스크 여유 공간이 부족합니다. 공간을 확보한 뒤 다시 시도하세요.',
        newer: '더 새로운 DB 버전입니다. 호환되는 POP에서 복원하세요.',
        invalid: '백업이 손상되었거나 POP 형식과 맞지 않습니다.',
        missing: '파일을 찾을 수 없습니다. 목록을 새로 확인하세요.',
        io: '파일을 처리할 수 없습니다. 경로와 쓰기 권한을 확인하세요.',
        conflict: '기록이나 파일이 변경되었습니다. 최신 상태에서 다시 확인하세요.',
      } as Record<string, string>
    )[code] || '처리 결과를 확인할 수 없습니다. 저장 상태와 폴더를 확인하세요.'
  )
}
type Model = {
  data?: Snapshot
  note?: Item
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
  private retry?: { request: string; revision: number; item: Item; epoch: string }
  private debounce?: number
  private refreshId = 0
  private composing = false
  private again = false
  private model: Model = { stage: 'loading', locked: false, busy: false, message: '', error: '' }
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
    window.popIdle = () =>
      !this.model.busy &&
      !this.pending &&
      !this.composing &&
      !this.hasDraft &&
      !this.focusDraft &&
      this.model.stage === 'saved'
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

  private accept(data: Snapshot) {
    const { stage, data: old, note } = this.model
    if (!old || !note || (old.epoch !== data.epoch && stage === 'saved')) {
      this.set({ data, note: defaultNote(data), stage: 'saved', error: '' })
      return
    }
    const latest = entry(data, note.id)
    const was = entry(old, note.id)
    if (stage === 'saved') {
      this.set({ data, note: latest?.value.deleted ? defaultNote(data) : (latest?.value ?? note) })
    } else if (old.epoch !== data.epoch || latest?.revision !== was?.revision) {
      if (this.retry && latest?.request === this.retry.request && old.epoch === data.epoch) return
      this.conflict(data)
    } else this.set({ data })
  }
  refresh = async () => {
    if (this.pending || this.model.busy) {
      this.again = true
      return
    }
    const id = ++this.refreshId
    try {
      const data = await api<Snapshot>('state')
      if (id === this.refreshId) this.accept(data)
    } catch {
      if (id === this.refreshId) this.report('저장소를 읽을 수 없습니다. 연결과 폴더 권한을 확인하세요.')
    }
  }
  private conflict(data?: Snapshot) {
    clearTimeout(this.debounce)
    this.retry = undefined
    this.set({ stage: 'conflict', ...(data ? { data } : {}) })
  }
  choose = async (id = '', sharedBlank = false) => {
    if (this.model.locked || this.model.busy || !(await this.flush())) return false
    const d = this.model.data!
    let note = id ? entry(d, id)?.value : newNote(d)
    if (!note && sharedBlank && /^[a-f0-9-]{36}$/.test(id) && !d.items.some((e) => e.value.id === id)) {
      note = { ...newNote(d), id }
    }
    if (!note || note.deleted) return false
    this.set({ note, stage: 'saved', message: '' })
    return true
  }
  edit = (patch: Partial<Item>) => {
    const { note, data, locked, busy, stage } = this.model
    if (!note || !data || locked || busy) return
    clearTimeout(this.debounce)
    const updated = { ...note, ...patch }
    const empty = !this.retry && !entry(data, note.id) && !updated.body.trim() && !updated.title.trim()
    this.set({
      note: updated,
      stage: stage === 'conflict' ? 'conflict' : empty ? 'saved' : 'dirty',
      message: '',
    })
    if (!this.composing && this.model.stage === 'dirty')
      this.debounce = window.setTimeout(() => void this.flush(), 500)
  }
  composition = (value: boolean) => {
    this.composing = value
    if (value) clearTimeout(this.debounce)
    else if (this.model.stage === 'dirty') this.edit({})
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
      const base = this.model.data!,
        n = this.model.note!
      const mutation = this.retry ?? {
        epoch: base.epoch,
        revision: entry(base, n.id)?.revision ?? 0,
        item: n,
        request: crypto.randomUUID(),
      }
      this.retry = mutation
      this.set({ stage: 'saving' })
      try {
        const result = await api<{ entry: Entry; memo: Snapshot['memo']; serial: number }>('note', mutation)
        this.retry = undefined
        const data = {
          ...base,
          memo: result.memo,
          serial: result.serial,
          items: [result.entry, ...base.items.filter((e) => e.value.id !== n.id)],
        }
        if (result.serial !== base.serial + 1) {
          data.serial = base.serial
          this.again = true
        }
        this.bus.postMessage('changed')
        if (this.model.note === mutation.item) {
          this.set({
            data,
            stage: 'saved',
            error: '',
            note: result.entry.value.deleted ? defaultNote(data) : result.entry.value,
          })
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

  resolve = async (copy: boolean) => {
    if (this.model.busy || this.composing || this.model.stage !== 'conflict') return
    const latest = await api<Snapshot>('state').catch(() => null)
    if (!latest) {
      this.report('최신본을 읽지 못했습니다. 다시 시도하세요.')
      return
    }
    const n = this.model.note!,
      d = this.model.data!,
      current = entry(latest, n.id)
    if (!copy && (d.epoch !== latest.epoch || entry(d, n.id)?.revision !== current?.revision)) {
      this.conflict(latest)
      return
    }
    if (!copy) {
      this.set({
        data: latest,
        stage: 'saved',
        note: current && !current.value.deleted ? current.value : defaultNote(latest),
      })
      return
    }
    const kept = refs(n).filter((r) =>
      r.kind === 'item'
        ? latest.items.some((e) => e.value.id === r.id)
        : r.kind !== 'study' || latest.study.entries[r.id],
    )
    const sensitive = info(n).sensitive || !!current?.value.note?.sensitive
    const note = {
      ...n,
      id: crypto.randomUUID(),
      link: '',
      deleted: false,
      note: {
        ...info(n),
        refs: kept,
        sensitive,
        excluded: sensitive || info(n).excluded || !!current?.value.note?.excluded,
      },
    }
    this.set({ data: latest, note, stage: 'dirty' })
    await this.flush()
  }

  transfer = async <T>(
    path: 'import-file' | 'check-file' | 'export',
    value: object,
  ): Promise<T | undefined> => {
    if (this.model.busy || this.model.locked) return
    this.set({ busy: true, error: '', message: '' })
    ++this.refreshId
    try {
      if (!(await this.flush())) {
        this.report('먼저 메모 저장 상태를 확인하세요.')
        return
      }
      const result = await api<T>(path, value)
      if (path === 'import-file') {
        this.again = true
        this.bus.postMessage('changed')
      }
      return result
    } catch (e) {
      this.report(issue(e instanceof Failed ? e.code : ''))
      this.again = true
    } finally {
      this.set({ busy: false })
      if (this.again) {
        this.again = false
        void this.refresh()
      }
    }
  }
  action = async (
    kind: 'backup' | 'restore' | 'preferences' | 'ack',
    value?: RestoreProof | Partial<Preferences>,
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
            ? value
            : {}
      const data = await api<Snapshot>(kind, payload)
      this.accept(data)
      this.set({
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
      this.report(issue(e instanceof Failed ? e.code : ''))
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
  update = async (
    path: 'review' | 'note-task' | 'note-link' | 'study' | 'focus' | 'item' | 'display' | 'link' | 'batch',
    payload: object,
  ) => {
    if (this.model.busy || this.model.locked) return '앞선 저장이 끝나면 다시 시도하세요.'
    this.set({ busy: true, error: '', message: '' })
    ++this.refreshId
    try {
      if (!(await this.flush()) && path !== 'focus') return '메모 탭의 저장 상태를 확인하세요.'
      if (path === 'link' || path === 'note-link') {
        if (!(await api<{ accepted: boolean }>(path, payload)).accepted) return '브라우저를 열 수 없습니다.'
      } else {
        const data = await api<Snapshot>(path, payload)
        this.accept(data)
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
      localStorage.setItem('pop-mini-note', view === 'memo' ? this.model.note?.id || '' : '')
      localStorage.removeItem('pop-mini-view')
      localStorage.setItem('pop-mini-view', view)
    } catch {
      /* Opening the window still works with browser storage disabled. */
    }
    return this.command('mini')
  }
  command = async (name: 'mini' | 'main' | 'folder' | 'exports' | 'backups' | 'exit') => {
    try {
      if (!(await api<{ accepted: boolean }>('window/' + name, {})).accepted) throw new Error()
    } catch {
      if (!this.model.locked) this.set({ error: '창 동작을 실행할 수 없습니다. 잠시 후 다시 시도하세요.' })
    }
  }
  dismiss = () => this.set({ message: '', error: '' })
}
export const editor = new Editor()
