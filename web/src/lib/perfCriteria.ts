// ⑥ DB성능관리 › 참고-KMS › 판정 기준(2026-12-06, 구축 5단계) — 2.진단결과의 규칙이 코드의 기본 대신 쓰는 선.
// 받은 자료(보고서 · 장표)에서 온 선과 그 근거는 저장소가 아니라 지식 라이브러리 폴더의 `판정기준.json` 에 있고, 서버(app/perf_criteria.py)가 읽고 쓴다.
// 고치는 곳은 Mac 하나다 — 운영 웹은 복사본을 읽기만 한다(KMS_SHARE). 라이브러리가 없는 서버는 코드의 기준만 보인다.
import { api } from './api'
import type { Criterion, Findings } from './perfFindings'

export interface CritKey { key: string; label: string }
/** 고칠 때 보내는 선 하나 — key = 무엇을 보는 선인가(값 하나를 보는 규칙은 'v') */
export interface CritLineInput {
  level: 'warn' | 'bad'; key: string; op: '>=' | '>'; value: number | string
  source: string; origin: string; status: string
}
/** 규칙 하나의 덮어쓰기 — 있는 것만 바꾼다. lines 가 있으면 그 규칙의 선을 통째로 바꾼다 */
export interface CritOverride {
  lines?: CritLineInput[]; basis?: string; memo?: string; see?: string[]
  /** 2.진단결과에 붙는 권고 · 3.보고서에 싣는 권고(고객에게 하는 말) */
  advice?: string; report_advice?: string
  updated?: string
}
export interface CritRule {
  rule: string; name: string; area: string; measure: string; unit: string; needs: string; note: string
  keys: CritKey[]
  /** 선을 바꾸지 못한다(EXAchk 의 판정 그대로) */
  fixed: boolean
  /** 선이 코드에 없다 — 참고-KMS 에 선을 두면 판정한다 */
  kms_only: boolean
  /** 두 구간 좁히기의 규칙 */
  narrow: boolean
  code: Criterion; effective: Criterion; changed: boolean
  override: CritOverride | null
  /** 코드의 권고(앱 · 보고서) — 덮어쓰지 않으면 이것이 붙는다 */
  advice: string; report_advice: string
  see: { code: string; title: string }[]
  /** 진단결과의 대상과 같은 이름(이벤트 · 파라미터)의 항목은 저절로 잇는다 — 그때 보는 이름 */
  names: string[]
}
/** 적용하지 않은 기준 — 받은 자료에 있지만 규칙이 없거나 잰 것이 달라 판정에 쓰지 않는 것(까닭을 적는다) */
export interface CritRef { id: string; name: string; value: string; rule: string; source: string; origin: string; status: string; basis: string; why: string }
export interface CriteriaView {
  success: boolean; error?: string
  connected: boolean; editable: boolean; reason: string
  file: string; exists: boolean
  /** 판정 기준 파일의 판 — 진단결과가 쓴 판(findings.criteria.rev)과 다르면 그 진단결과는 옛 기준으로 판정한 것이다 */
  rev: string; updated: string
  origins: string[]; statuses: string[]
  rules: CritRule[]; refs: CritRef[]; problems: string[]
  counts: { rules: number; changed: number; overridden: number; no_lines: number; refs: number; by_origin: Record<string, number>; by_status: Record<string, number> }
}
type Saved = { success: boolean; rev: string; changed: boolean }

export const getCriteria = () => api.get<CriteriaView>('/api/perf/criteria').then((r) => r.data)
export const saveCriteriaRule = (rule: string, entry: CritOverride | null, base: string, force = false) =>
  api.put<Saved>(`/api/perf/criteria/rule/${encodeURIComponent(rule)}`, { entry, base, force }).then((r) => r.data)
export const saveCriteriaRefs = (refs: CritRef[], base: string, force = false) =>
  api.put<Saved>('/api/perf/criteria/refs', { refs, base, force }).then((r) => r.data)

type Tone = 'default' | 'primary' | 'positive' | 'negative' | 'warm' | 'info'
/** 어디서 온 기준인가 — 검증 상태와 따로 단다 */
export const ORIGIN_TONE: Record<string, Tone> = { 'Oracle 문서': 'positive', '받은 자료': 'info', '그 시스템의 평소 값': 'warm', '일반 지식': 'default', '도구의 판정': 'primary' }
export const ORIGIN_HINT: Record<string, string> = {
  'Oracle 문서': 'Oracle 공식 문서 · MOS 에 적힌 값',
  '받은 자료': '받은 보고서 · 장표 · 가이드에 쓰인 값 — 출처에 어느 자료의 무엇인지 적는다(고객 이름은 쓰지 않는다)',
  '그 시스템의 평소 값': '그 시스템이 평소에 보이는 값(기준선) — 같은 시스템을 다시 볼 때',
  '일반 지식': '널리 쓰이는 경험값 — 문서로 확인하지 않은 것',
  '도구의 판정': 'EXAchk 같은 도구가 스스로 내린 판정',
}
export const STATUS_HINT: Record<string, string> = {
  검증됨: 'Oracle 문서 · 도구 자신의 판정으로 확인했다',
  '옛 자료 기준': '이전 판 · 이전 자료의 값 — 지금 판에서 다시 확인하지 않았다',
  미검증: '확인하지 않았다 — 일반 지식 · 받은 자료의 값',
}

/** 출처 한 줄 — 출처 글이 「일반 지식 — …」 처럼 어디서 온 기준으로 시작하면 겹쳐 쓰지 않는다 */
export function sourceText(l: { source: string; origin?: string }): string {
  return l.origin && !l.source.startsWith(l.origin) ? `${l.source} · ${l.origin}` : l.source
}

/** 표의 출처 칸 — 「어디서 온 기준」 칸이 따로 있으니 출처 글 앞의 「일반 지식 — 」 는 걷는다(출처가 그 말뿐이면 —) */
export function sourceOnly(l: { source: string; origin?: string }): string {
  const o = l.origin
  if (!o || !l.source.startsWith(o)) return l.source
  return l.source.slice(o.length).replace(/^\s*[—-]\s*/, '').trim() || '—'
}

/** 진단결과를 만든 기준이 지금 기준과 다른가 — 판정 기준 파일을 고친 뒤 열려 있던 진단결과 */
export function staleFindings(f: Findings | null | undefined, now: CriteriaView | null): boolean {
  const made = f?.criteria
  return !!made && !!now && now.success !== false && made.rev !== (now.connected ? now.rev : '')
}
