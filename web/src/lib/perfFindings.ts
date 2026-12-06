// ⑥ DB성능관리 › 2.진단결과 — 규칙이 찾은 것(서버 app/perf_rules.py 가 화면 정의에 실어 보낸다)과 사람이 정한 것(채택 · 기각 · 직접 추가 · EXAchk 고르기).
// 판정은 규칙이 하고 확정은 사람이 한다. LLM 을 거치지 않는다. 기준값(선마다 출처 · 검증 상태)도 서버가 같이 보낸다 — 화면은 보여 주기만 한다.
import type { Cell, SlotRange } from './perfBundle'
import type { ReportPrefs } from './perfReport'

export type Verdict = 'bad' | 'warn' | 'ok' | 'na'
export const VERDICT_LABEL: Record<Verdict, string> = { bad: '문제', warn: '주의', ok: '양호', na: '판정하지 못함' }
export const VERDICT_TONE: Record<Verdict, 'negative' | 'warm' | 'positive' | 'default'> = { bad: 'negative', warn: 'warm', ok: 'positive', na: 'default' }
/** 검증 상태 — 검증됨(Oracle 문서 · 도구 자신의 판정) · 옛 자료 기준 · 미검증(일반 지식) */
export const STATUS_TONE: Record<string, 'positive' | 'warm' | 'default'> = { 검증됨: 'positive', '옛 자료 기준': 'warm', 미검증: 'default' }
/** 영역 순서 — 서버(AREAS)와 같다. 직접 추가할 때 고른다 */
export const AREAS = ['서버 자원', '메모리', '스토리지 서버', 'DB 부하', '대기', 'SQL', '구성', 'Exadata', 'EXAchk'] as const

/** 선 하나 — 출처 · 어디서 온 기준(origin: Oracle 문서 · 받은 자료 · 그 시스템의 평소 값 · 일반 지식 · 도구의 판정) · 검증 상태. key = 무엇을 보는 선인가 */
export interface CritLine { level: 'warn' | 'bad'; label: string; op: string; value: number; source: string; status: string; origin?: string; key?: string }
export interface Criterion {
  name: string; measure: string; unit: string; basis: string; status: string; note: string; lines: CritLine[]
  /** 참고-KMS 의 판정 기준이 코드의 기본 대신 정한 선(5단계) · 그 규칙에 엔지니어가 남긴 메모(보고서에는 싣지 않는다) */
  changed?: boolean; memo?: string
}
/** 1.분석의 어느 화면에서 보나 — picks = 그 화면의 고르기(SQL · 보기 · 점검 항목) */
export interface FindingLink { screen?: string; picks?: Record<string, string> }
export interface Finding {
  id: string; rule: string; area: string; name: string; verdict: Verdict; title: string
  facts: [string, string][]; table?: { columns: string[]; rows: Cell[][] }
  /** 규칙의 기준 — 직접 추가한 것(manualFinding)에는 없다 */
  criterion?: Criterion; needs: string; advice: string; link: FindingLink
  /** 판정하지 못함의 까닭 */
  why?: string
  /** 두 구간 좁히기의 단계(1 부하와 시간 구성 · 2 대기 이벤트 · 3 SQL · 4 바뀐 설정) */
  step?: number; step_label?: string
  /** 같이 볼 참고-KMS 항목 — 판정 기준에서 고른 것 다음에 대상과 이름이 같은 항목(이 Mac 의 화면에서 온 판정에만) */
  kms?: { code: string; title: string }[]
  /** 참고-KMS 의 판정 기준이 정한 보고서 권고 — 3.보고서가 앱 권고 대신 싣는다 */
  report_advice?: string
}
export interface ExachkPick {
  id: string; name: string; status: 'CRITICAL' | 'FAIL' | 'WARNING'; target: string; where: string; message: string; action: string
  /** 처음 고른 것(CRITICAL · FAIL)과 처음 중요도 — 제안일 뿐, 사람이 정한다 */
  suggest_pick: boolean; suggest_sev: Severity
}
/** 두 구간 좁히기 — a = 정상 구간, b = 문제 구간. how · why 는 처음 고른 구간의 것(1.분석에서 구간을 바꿔도 그대로 — 화면이 처음 구간과 견줘 적는다).
 *  steps = 단계 넷(찾은 것이 없는 단계도 적는다) */
export interface Narrow {
  a: SlotRange; b: SlotRange; a_label: string; b_label: string; how: string; why: string
  steps: { no: number; label: string }[]; items: Finding[]
}
export interface Findings {
  rules: Finding[]; narrow: Narrow | null; exachk: ExachkPick[] | null
  /** 먼저 보일 것 — 두 구간이 폴더 둘 · 떨어진 묶음으로 들어왔으면 좁히기(급한 분석), 아니면 규칙 전부(정기 점검) */
  suggest: 'rules' | 'narrow'; note: string
  /** 판정에 쓴 기준 — rev = 참고-KMS 판정 기준 파일의 판(코드의 기준이면 ''), changed = 선을 바꾼 규칙 */
  criteria?: { rev: string; kms: boolean; changed: string[] }
}

// ── 사람이 정한 것 ──
export type Decision = 'adopt' | 'reject'
export type Severity = '상' | '중' | '하'
export type Online = '가능' | '불가' | '확인 필요'
export const SEVERITIES: Severity[] = ['상', '중', '하']
export const ONLINE: Online[] = ['확인 필요', '가능', '불가']
/** 직접 추가한 진단결과 — 규칙이 못 본 것(현장에서 들은 것 · 다른 자료에서 본 것) */
export interface ManualFinding { id: string; area: string; verdict: Exclude<Verdict, 'na'>; title: string; body: string; advice: string }
export interface ExachkChoice { pick: boolean; sev: Severity; online: Online }
/** 자료 한 벌에 대해 사람이 정한 것 — 같은 자료를 다시 넣으면 돌아온다(지문으로 찾는다) */
export interface FindingBook {
  at: number
  decisions: Record<string, Decision>
  manual: ManualFinding[]
  exachk: Record<string, ExachkChoice>
  /** 3.보고서의 설정(종류 · 제목 · 메모 · 이름 바꾸기 …) — 같은 자료면 다시 쓴다 */
  report?: ReportPrefs
}
export const emptyBook = (): FindingBook => ({ at: Date.now(), decisions: {}, manual: [], exachk: {} })

/** 직접 추가한 것을 규칙이 찾은 것과 같은 줄로 그리려고 — 근거(body)는 줄이 따로 보여 준다 */
export const manualFinding = (m: ManualFinding): Finding => ({
  id: m.id, rule: 'manual', area: m.area, name: '직접 추가', verdict: m.verdict, title: m.title,
  facts: [], needs: '', advice: m.advice, link: {},
})

/** 자료 한 벌의 지문 — 표본은 그 종류, 넣은 자료는 화면 정의의 머리(종류 · DB · 구간 · 파일 수 · 자료마다의 이름표)의 해시.
 *  브라우저에 남는 것은 이 해시와 사람이 정한 것뿐이다(자료는 남기지 않는다) */
export function fingerprint(meta: { kind: string; dbid?: string; db_name?: string; begin?: string; end?: string; files?: number; files_with_data?: number; parts?: { label: string }[] },
  sampleKind?: string): string {
  if (sampleKind) return `sample:${sampleKind}`
  const raw = [meta.kind, meta.dbid, meta.db_name, meta.begin, meta.end, meta.files, meta.files_with_data, (meta.parts ?? []).map((p) => p.label).join('|')].join('\u0001')
  let h = 0x811c9dc5          // FNV-1a 32비트 — 같은 머리면 같은 값이면 된다(보안용 아님)
  for (let i = 0; i < raw.length; i++) { h ^= raw.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0 }
  return `fp:${h.toString(16).padStart(8, '0')}`
}

/** 기준 한 줄 — "주의 ≥ 70% · 문제 ≥ 85%" (값 둘을 보는 규칙은 이름을 붙인다) */
export function criterionLine(c: Criterion): string {
  return c.lines.map((l) => `${VERDICT_LABEL[l.level]}${l.label ? `(${l.label})` : ''} ${l.op} ${l.value}${l.label ? '' : c.unit}`).join(' · ')
}

/** 판정 순서 — 문제 · 주의 · 양호 · 판정하지 못함 */
export const VERDICT_ORDER: Verdict[] = ['bad', 'warn', 'ok', 'na']
