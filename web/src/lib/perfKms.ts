// ⑥ DB성능관리 › 참고-KMS — 지식 라이브러리(주제 트리 · 항목 · 용어집 · 찾기).
// 콘텐츠는 저장소 밖 폴더에 있고 서버(app/perf_kms.py)가 읽어 준다 — 연결되지 않은 서버는 표본만 보여 준다.
import { api } from './api'

export type KmsKind = '개념' | '절차' | 'SQL' | '스크립트' | '체크리스트' | '사전'
export type KmsPart = 'home' | 'list' | 'terms'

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
  /** 찾기 결과에만 — 어디에 걸렸나 · 본문 조각 */
  where?: 'title' | 'tags' | 'summary' | 'body'
  snippet?: string
}
export interface KmsTerm { term: string; aliases: string[]; def: string; topic: string; topic_name: string; see: string[] }
export interface KmsEntry extends KmsEntryMeta {
  success: boolean; error?: string
  body: string
  related: { code: string; title: string; kind: KmsKind }[]
  terms: { term: string; def: string }[]
}
export interface KmsIndex {
  success: boolean; connected: boolean; sample: boolean
  reason?: string; error?: string; title?: string
  summary?: { entries: number; terms: number; topics: number; updated: string }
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

type Tone = 'default' | 'primary' | 'positive' | 'negative' | 'warm' | 'info' | 'code'
export const KIND_TONE: Record<KmsKind, Tone> = { 개념: 'primary', 절차: 'info', SQL: 'positive', 스크립트: 'warm', 체크리스트: 'default', 사전: 'code' }
export const KIND_HINT: Record<KmsKind, string> = {
  개념: '원리 · 구조 · 읽는 법',
  절차: '어떤 순서로 하나',
  SQL: '딕셔너리 · 성능 뷰를 조회하는 문장',
  스크립트: 'OS · cellcli · srvctl 같은 명령',
  체크리스트: '점검 항목 묶음',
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
const RECENT_KEY = 'db26ai.kms.recent'
export function recentCodes(): string[] {
  try { const v = JSON.parse(localStorage.getItem(RECENT_KEY) || '[]'); return Array.isArray(v) ? v.filter((x) => typeof x === 'string') : [] } catch { return [] }
}
export function pushRecent(code: string): string[] {
  const next = [code, ...recentCodes().filter((c) => c !== code)].slice(0, 12)
  try { localStorage.setItem(RECENT_KEY, JSON.stringify(next)) } catch { /* 저장소를 못 쓰는 브라우저 — 기억하지 않을 뿐이다 */ }
  return next
}
