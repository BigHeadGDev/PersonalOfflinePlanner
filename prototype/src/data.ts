export type Kind = '영어' | 'NCS' | '전공' | '생활' | '약속' | '미분류'
export type Task = { id: number; title: string; kind: Kind; done?: boolean; qty?: number; total?: number }
export type Block = {
  id: number
  task?: number
  title: string
  kind: Kind
  day: number
  start: number
  end: number
  fixed?: boolean
  original?: number
}
export type Note = { id: number; text: string; day: number; session?: number; pinned?: boolean }
export type Entry = {
  id: number
  title: string
  kind: Kind
  day: number
  seconds: number
  task?: number
  qty?: number
  next?: string
}
export const types: Kind[] = ['NCS', '영어', '전공', '생활', '약속', '미분류']
export const weekdays = '월화수목금토일'.split('')
export const today = Date.UTC(2026, 11, 16) / 86400000
export const now = 9 * 60 + 15
export const dayDate = (day: number) => new Date((today + day) * 86400000)
export const wd = (day: number) => (dayDate(day).getUTCDay() + 6) % 7
export const dayISO = (day: number) => dayDate(day).toISOString().slice(0, 10)
export const offset = (iso: string) => Date.parse(iso) / 86400000 - today
export const dayTitle = (day: number) =>
  dayDate(day).getUTCMonth() + 1 + '월 ' + dayDate(day).getUTCDate() + '일'
export const digits = (n: number) => String(n).padStart(2, '0')
export const hm = (m: number) => digits(Math.floor(m / 60)) + ':' + digits(m % 60)
export const toMin = (value: string) => Number(value.split(':')[0]) * 60 + Number(value.split(':')[1])
export const period = (s: number) =>
  s < 60
    ? s + '초'
    : (s >= 3600 ? Math.floor(s / 3600) + '시간 ' : '') +
      (Math.floor(s / 60) % 60 || s < 3600 ? (Math.floor(s / 60) % 60) + '분' : '')
export const range = (b: Block) => hm(b.start) + ' – ' + hm(b.end)
export const clash = (a: Block, b: Block) =>
  a.id !== b.id && a.day === b.day && a.start < b.end && a.end > b.start
export const palette: Record<Kind, string> = {
  영어: 'blue',
  NCS: 'green',
  전공: 'purple',
  생활: 'amber',
  약속: 'rose',
  미분류: 'blue',
}
export const tasks: Task[] = [
  { id: 1, title: 'NCS 수리능력 20문제', kind: 'NCS', total: 20, qty: 0 },
  { id: 2, title: '운영체제 4장 정리', kind: '전공' },
  { id: 3, title: '영어 모의고사 오답 복습', kind: '영어' },
  { id: 4, title: '도서관 책 반납하기', kind: '생활' },
  { id: 5, title: '영단어 30개 복습', kind: '영어', done: true },
]
const other: [number, number, number, string, Kind][] = [
  [-14, 10, 12, '모의고사', 'NCS'],
  [-12, 13, 15, '독서 모임', '약속'],
  [-11, 9, 10, '가벼운 산책', '생활'],
  [-9, 10, 11, '기출 풀이', 'NCS'],
  [-8, 14, 16, '네트워크', '전공'],
  [-7, 9, 10, '영어 듣기', '영어'],
  [-7, 11, 12, '오답 노트', 'NCS'],
  [-5, 13, 14, '스터디 모임', '약속'],
  [-4, 11, 12, '주말 장보기', '생활'],
  [-2, 8, 9, '영단어 복습', '영어'],
  [-2, 10, 12, '자료해석', 'NCS'],
  [-2, 15, 17, '컴퓨터 구조', '전공'],
  [-1, 9, 11, '독해 연습', '영어'],
  [-1, 13, 14, '자료구조', '전공'],
  [-1, 16, 17, '동아리 모임', '약속'],
  [1, 11, 12, '영어 듣기', '영어'],
  [1, 14, 16, '프로세스 복습', '전공'],
  [1, 17, 18, '저녁 산책', '생활'],
  [2, 8, 9, '영단어 복습', '영어'],
  [2, 9, 11, '문제 해결', 'NCS'],
  [2, 13, 15, '스터디 모임', '약속'],
  [3, 10, 12, '기출 모의고사', 'NCS'],
  [3, 16, 17, '도서관', '생활'],
  [4, 11, 12, '브런치 약속', '약속'],
  [5, 9, 10, '영어 듣기', '영어'],
  [6, 11, 12, '병원 예약', '약속'],
  [7, 10, 11, '주간 점검', '생활'],
  [8, 14, 16, '모의고사', 'NCS'],
  [9, 12, 14, '가족 식사', '약속'],
  [12, 9, 10, '영단어 복습', '영어'],
  [13, 12, 13, '점심 약속', '약속'],
  [15, 14, 15, '연말 정리', '생활'],
]
const plan = (task: number, start: number, end: number): Block => ({
  id: task,
  day: 0,
  task,
  start,
  end,
  title: tasks[task - 1].title,
  kind: tasks[task - 1].kind,
})
export const blocks: Block[] = [
  plan(5, 480, 520),
  plan(1, 540, 600),
  plan(2, 630, 720),
  { id: 6, day: 0, start: 720, end: 780, title: '점심 및 휴식', kind: '생활' },
  { id: 7, day: 0, start: 840, end: 900, title: '치과 정기 검진', kind: '약속', fixed: true },
  plan(3, 930, 990),
  { id: 8, day: 0, start: 1020, end: 1080, title: '운영체제 기출문제 풀이', kind: '전공' },
  ...other.map(([day, a, b, title, kind], i) => ({
    id: i + 30,
    day,
    start: a * 60,
    end: b * 60,
    title,
    kind,
    fixed: kind === '약속',
  })),
]
export const notes: Note[] = [
  { id: 1, day: 0, text: '수리능력 오답 체크\n계산이 긴 문제는 표시하고 마지막에 다시 풀기.', pinned: true },
  { id: 2, day: -1, text: '문맥 교환 복습\n프로세스와 스레드의 전환 비용이 다른 이유 정리하기.' },
  { id: 3, day: -2, text: '독해 연습 루틴\n첫 문단을 먼저 읽고, 중심 문장에 밑줄 긋기.' },
]
export const entries: Entry[] = [
  { id: 1, day: 0, title: tasks[4].title, kind: '영어', task: 5, seconds: 2100 },
  { id: 2, day: -1, title: '독해 연습', kind: '영어', seconds: 6000 },
  { id: 3, day: -1, title: '자료구조', kind: '전공', seconds: 3300 },
  { id: 4, day: -2, title: '영단어 복습', kind: '영어', seconds: 3000 },
  { id: 5, day: -2, title: '자료해석', kind: 'NCS', seconds: 6600 },
  { id: 6, day: -2, title: '컴퓨터 구조', kind: '전공', seconds: 6300 },
]
export function shiftPlan(all: Block[], outing: Block) {
  const moving = all
    .filter(
      (b) => b.day === outing.day && !b.fixed && b.end > outing.start && b.start >= now && b.kind !== '생활',
    )
    .sort((a, b) => a.start - b.start)
  const held = [...all.filter((b) => !moving.includes(b)), outing]
  let cursor = outing.end
  for (const b of moving) {
    let start = Math.max(cursor, b.start),
      end = start + b.end - b.start
    for (const busy of held.filter((x) => x.day === b.day).sort((a, b) => a.start - b.start)) {
      if (start < busy.end && busy.start < end) {
        start = busy.end
        end = start + b.end - b.start
      }
    }
    if (end >= 1440) return null
    held.push({ ...b, original: b.original ?? b.start, start, end })
    cursor = end
  }
  return held
}
