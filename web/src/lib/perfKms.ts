// ⑥ DB성능관리 › 참고-KMS — 지식 라이브러리(주제 트리 · 항목 · 용어집 · 찾기 · 앱에서 쓰고 고치기).
// 콘텐츠는 저장소 밖 폴더에 있고 서버(app/perf_kms.py)가 읽고 쓴다 — 연결되지 않은 서버는 표본만 보여 주고 고치지 못한다.
import { api } from './api'

export type KmsKind = '개념' | '절차' | 'SQL' | '스크립트' | '체크리스트' | '사전'
export type KmsPart = 'home' | 'list' | 'terms' | 'drafts' | 'criteria'
export const KINDS: KmsKind[] = ['개념', '절차', 'SQL', '스크립트', '체크리스트', '사전']

export interface KmsTopic { code: string; name: string; desc: string; count: number; children: Omit<KmsTopic, 'children'>[] }
export interface KmsEntryMeta {
  code: string; title: string; kind: KmsKind
  /** 맨 아래 주제 */
  topic: string; topic_name: string
  /** 위 단계 주제 */
  group: string; group_name: string
  summary: string; tags: string[]
  /** 기준 버전 */
  basis: string
  /** 필요한 권한 · 라이선스 */
  needs: string
  updated: string
  /** 초안 — 빠른 추가로 넣고 아직 정리하지 않은 항목(요약 · 기준 버전이 비어 있을 수 있다) */
  draft: boolean
  /** 찾기 결과에만 — 어디에 걸렸나 · 본문 조각 */
  where?: 'title' | 'tags' | 'summary' | 'body'
  snippet?: string
}
export interface KmsTerm {
  term: string; aliases: string[]; def: string; topic: string; topic_name: string; see: string[]
  /** 판 — 고칠 때 돌려보낸다(그사이 바뀌었으면 409) */
  rev: string
}
export interface KmsEntry extends KmsEntryMeta {
  success: boolean; error?: string
  body: string
  /** 같이 볼 항목 — 이 항목이 가리키는 것 다음에 이 항목을 가리키는 것 */
  related: { code: string; title: string; kind: KmsKind }[]
  terms: { term: string; def: string }[]
  /** 고치기용 — 판 · 이 항목 머리말의 related · 지울 때 걷게 될 연결(가리키는 항목 · 용어 수) */
  rev: string
  own_related: string[]
  linked_from: string[]
  term_refs: number
}
export interface KmsIndex {
  success: boolean; connected: boolean; sample: boolean
  /** 고칠 수 있나 — 실제 라이브러리를 이 Mac 의 주소로 열었을 때만 */
  editable?: boolean
  reason?: string; error?: string; title?: string
  summary?: { entries: number; terms: number; topics: number; drafts: number; updated: string }
  topics?: KmsTopic[]
  kinds?: { name: KmsKind; count: number }[]
  entries?: KmsEntryMeta[]
  terms?: KmsTerm[]
  problems?: string[]
}
export interface KmsSearch { success: boolean; q: string; entries: KmsEntryMeta[]; total?: number; terms: KmsTerm[] }

const p = (sample: boolean, extra: Record<string, string> = {}) => ({ params: sample ? { ...extra, sample: 1 } : extra })
export const getKms = (sample: boolean) => api.get<KmsIndex>('/api/perf/kms', p(sample)).then((r) => r.data)
export const getKmsEntry = (code: string, sample: boolean) =>
  api.get<KmsEntry>(`/api/perf/kms/entry/${encodeURIComponent(code)}`, p(sample)).then((r) => r.data)
export const searchKms = (q: string, sample: boolean) => api.get<KmsSearch>('/api/perf/kms/search', p(sample, { q })).then((r) => r.data)

// ── 쓰고 고치기(이 Mac 에서만 — 서버가 다시 본다) ─────────────────────────────────────────────────────────────
export interface KmsEntryInput {
  title: string; kind: KmsKind; topic: string; summary: string; tags: string[]
  basis: string; needs: string; related: string[]; body: string; draft: boolean
}
export interface KmsTermInput { term: string; aliases: string[]; def: string; topic: string; see: string[] }
export interface KmsSqlCheck {
  success: boolean; checked: boolean; reason: string
  blocks: { no: number; head: string; status: 'ok' | 'fail' | 'skip' | 'unchecked'; error?: string }[]
  ok: number; fail: number; skip: number; unchecked: number
}
const E = (code: string) => `/api/perf/kms/entry/${encodeURIComponent(code)}`
export const createKmsEntry = (d: KmsEntryInput) => api.post<{ success: boolean; code: string; rev: string }>('/api/perf/kms/entry', d).then((r) => r.data)
export const updateKmsEntry = (code: string, d: KmsEntryInput, base: string, force = false) =>
  api.put<{ success: boolean; code: string; rev: string; changed: boolean }>(E(code), { ...d, base, force }).then((r) => r.data)
export const deleteKmsEntry = (code: string, base: string) =>
  api.delete<{ success: boolean; code: string; unlinked: string[]; terms_unlinked: string[] }>(E(code), { params: { base } }).then((r) => r.data)
export const createKmsTerm = (t: KmsTermInput) => api.post<{ success: boolean; term: string; file: string }>('/api/perf/kms/term', t).then((r) => r.data)
export const updateKmsTerm = (original: string, t: KmsTermInput, base: string) =>
  api.put<{ success: boolean; term: string; changed: boolean }>('/api/perf/kms/term', { ...t, original, base }).then((r) => r.data)
export const deleteKmsTerm = (term: string, base: string) => api.delete<{ success: boolean }>('/api/perf/kms/term', { params: { term, base } }).then((r) => r.data)
export const checkKmsSql = (body: string) => api.post<KmsSqlCheck>('/api/perf/kms/check-sql', { body }).then((r) => r.data)

/** 연 뒤에 그사이 바뀌었나(409 + conflict) — 같은 409 라도 "파일이 이미 있다" 같은 것은 아니다 */
export const isConflict = (e: unknown) => {
  const r = (e as { response?: { status?: number; data?: { conflict?: boolean } } })?.response
  return r?.status === 409 && r.data?.conflict === true
}
/** 400 의 틀린 것 목록 */
export const fieldErrors = (e: unknown): string[] => (e as { response?: { data?: { errors?: string[] } } })?.response?.data?.errors ?? []

/** 종류마다 본문의 틀 — 콘텐츠 폴더의 `_형식.md` 그대로 */
export const BODY_TEMPLATE: Record<KmsKind, string> = {
  개념: '원리 · 구조를 적는다.\n\n## 어떻게 판단하나\n\n1. \n\n## 주의\n\n- ',
  절차: '1. 무엇을 본다 — 그 결과에 따라 어디로 간다\n2. \n3. ',
  SQL: '언제 쓰나 — \n\n```sql\nSELECT …\n  FROM …;\n```\n\n## 결과 읽는 법\n\n- \n\n## 주의\n\n- ',
  스크립트: '언제 쓰나 — \n\n```bash\n\n```\n\n## 결과 읽는 법\n\n- ',
  체크리스트: '- [ ] 항목 — 왜 보는지 / 기준\n- [ ] ',
  사전: '## 뜻\n\n\n## 흔한 원인\n\n- \n\n## 확인\n\n```sql\n\n```\n\n## 조치\n\n- ',
}

/** 붙여 넣은 글로 종류를 어림한다(빠른 추가 — 사람이 바꿀 수 있다) */
export function guessKind(body: string): KmsKind {
  const t = body.trim()
  if ((t.match(/^\s*- \[[ xX]\]/gm) ?? []).length >= 2) return '체크리스트'
  if (/^##\s*뜻\s*$/m.test(t)) return '사전'
  if (/```(bash|sh|shell)\b/i.test(t) || /^\s*(\$ |cellcli|dcli|srvctl|crsctl|asmcmd|opatch)\b/im.test(t)) return '스크립트'
  if (/```sql\b/i.test(t) || /^\s*(select|with)\s/i.test(t)) return 'SQL'
  if ((t.match(/^\s*\d+\.\s/gm) ?? []).length >= 3) return '절차'
  return '개념'
}

/** 제목을 비우면 본문 첫 줄 — 마크다운 머리 표시 · 코드 울타리는 빼고 */
export function firstLine(body: string): string {
  const line = body.split('\n').map((l) => l.replace(/^\s*#+\s*/, '').trim()).find((l) => l && !l.startsWith('```')) ?? ''
  return line.length > 120 ? `${line.slice(0, 117)}…` : line
}

/** "a, b , c" → ['a', 'b', 'c'] (겹친 것은 한 번만) */
export function splitList(s: string): string[] {
  const out: string[] = []
  for (const x of s.split(',').map((v) => v.trim()).filter(Boolean)) if (!out.some((o) => o.toLowerCase() === x.toLowerCase())) out.push(x)
  return out
}

/** 맨 아래 주제 고르기 — [{value, label: '위 › 아래', sub: 설명}] */
export function leafOptions(topics: KmsTopic[]) {
  return topics.flatMap((t) => (t.children.length ? t.children.map((c) => ({ value: c.code, label: `${t.name} › ${c.name}`, sub: c.desc })) : [{ value: t.code, label: t.name, sub: t.desc }]))
}

/** 자주 쓰인 값(기준 버전 · 필요한 권한 칸의 보기) */
export function commonValues(values: string[], n = 14): string[] {
  const m = new Map<string, number>()
  for (const v of values) if (v) m.set(v, (m.get(v) ?? 0) + 1)
  return [...m.entries()].sort((a, b) => b[1] - a[1]).slice(0, n).map(([v]) => v)
}

/** 저장 키는 db26ai.perf.kms.* — 옛 db26ai.kms.* 에 남은 값은 처음 읽을 때 한 번 옮긴다 */
function migrated(key: string): string {
  try {
    const old = key.replace('db26ai.perf.', 'db26ai.')
    const v = localStorage.getItem(old)
    if (v !== null) {
      if (localStorage.getItem(key) === null) localStorage.setItem(key, v)
      localStorage.removeItem(old)
    }
  } catch { /* 저장소를 못 쓰는 브라우저 */ }
  return key
}
const LAST_TOPIC_KEY = 'db26ai.perf.kms.lastTopic'
export const lastTopic = () => { try { return localStorage.getItem(migrated(LAST_TOPIC_KEY)) || '' } catch { return '' } }
export const rememberTopic = (t: string) => { try { localStorage.setItem(LAST_TOPIC_KEY, t) } catch { /* 기억하지 않을 뿐이다 */ } }

type Tone = 'default' | 'primary' | 'positive' | 'negative' | 'warm' | 'info' | 'code'
export const KIND_TONE: Record<KmsKind, Tone> = { 개념: 'primary', 절차: 'info', SQL: 'positive', 스크립트: 'warm', 체크리스트: 'default', 사전: 'code' }
export const KIND_HINT: Record<KmsKind, string> = {
  개념: '원리 · 구조 · 읽는 법',
  절차: '어떤 순서로 하나',
  SQL: '딕셔너리 · 성능 뷰를 조회하는 문장',
  스크립트: 'OS · cellcli · srvctl 같은 명령',
  체크리스트: '점검 항목 세트',
  사전: '대기 이벤트 · 지표 · 파라미터 · 오류 하나',
}

// ── 본문 나누기 — 글 · 코드 블록 · 「주의」 상자 ─────────────────────────────────────────────────────────────
export interface KmsSeg { type: 'md' | 'code' | 'warn'; text: string; lang?: string }

/** Markdown 본문을 화면 조각으로 나눈다. 코드 블록은 복사 단추가 붙는 블록으로, `## 주의` 아래는 강조 상자로. */
export function splitBody(md: string): KmsSeg[] {
  const segs: KmsSeg[] = []
  let buf: string[] = []
  let mode: 'md' | 'warn' = 'md'
  let fence: { lang: string; lines: string[] } | null = null
  const flush = () => {
    const text = buf.join('\n').trim()
    if (text) segs.push({ type: mode, text })
    buf = []
  }
  for (const line of md.replace(/\r\n/g, '\n').split('\n')) {
    if (fence) {
      if (/^\s*```\s*$/.test(line)) { segs.push({ type: 'code', text: fence.lines.join('\n'), lang: fence.lang }); fence = null } else fence.lines.push(line)
      continue
    }
    const open = /^\s*```\s*([\w+#*-]*)\s*$/.exec(line)
    if (open) { flush(); fence = { lang: (open[1] || 'text').toLowerCase(), lines: [] }; continue }
    const h = /^(#{1,3})\s+(.*)$/.exec(line)
    if (h) {
      const warn = h[1].length <= 2 && /^주의/.test(h[2].trim())
      if (warn) { flush(); mode = 'warn'; continue }           // 제목 줄은 상자의 머리로 대신한다
      if (mode === 'warn' && h[1].length <= 2) { flush(); mode = 'md' }
    }
    buf.push(line)
  }
  if (fence) segs.push({ type: 'code', text: fence.lines.join('\n'), lang: fence.lang })
  flush()
  return segs
}

export const codeLabel = (lang?: string) =>
  lang === 'sql' || lang === 'plsql' ? 'SQL' : lang === 'bash' || lang === 'sh' || lang === 'shell' ? '명령' : lang === 'text' ? 'SQL*Plus · 예' : (lang || '코드')

// ── 최근 본 항목(이 브라우저) ──────────────────────────────────────────────────────────────────────────────
const RECENT_KEY = 'db26ai.perf.kms.recent'
export function recentCodes(): string[] {
  try { const v = JSON.parse(localStorage.getItem(migrated(RECENT_KEY)) || '[]'); return Array.isArray(v) ? v.filter((x) => typeof x === 'string') : [] } catch { return [] }
}
export function pushRecent(code: string): string[] {
  const next = [code, ...recentCodes().filter((c) => c !== code)].slice(0, 12)
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(next)) } catch { /* 저장소를 못 쓰는 브라우저 — 기억하지 않을 뿐이다 */ }
  return next
}
