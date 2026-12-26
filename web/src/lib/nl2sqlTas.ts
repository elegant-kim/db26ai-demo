import { postSse } from '@/composables/useSse'
import { api } from './api'
import type { Cell, Rows } from './normalize'

export interface TasInput { name: string; value_set: string; default: string }
export interface TasTarget { title: string; description: string; sql: string; inputs: TasInput[]; sample_queries: string[] }
export interface TasValueSet { name: string; values: { value: string; synonyms: string[] }[] }
export interface TasMeta {
  ready: boolean; reason: string; space: string; targets: TasTarget[]; value_sets: TasValueSet[]
  examples: { group: string; text: string }[]; limits: { question: number; rows: number }
}
export interface TasCandidate { title: string; registered_question: string | null; match_type: string | null; score: number }
/** is_default = 적용된 값이 기본값과 같다 · in_question = 그 값(또는 동의어)이 질문에 적혀 있다. 둘 다로 「기본값」 표시를 정한다 */
export interface TasValue { name: string; value: string; is_default: boolean; in_question: boolean }
export interface TasSide {
  matched: boolean; top: TasCandidate | null; values: TasValue[]; sql: string | null; binds: Record<string, string>
  columns: string[]; rows: Cell[][]; truncated: boolean; others: TasCandidate[]
  elapsed_ms: { search: number | null; run: number | null }; error?: string
}
export interface SelectAiSide {
  sql: string | null; columns: string[]; rows: Cell[][]; truncated: boolean; profile: string; model: string | null
  elapsed_ms: { generate: number | null; run: number | null }; error?: string
}
export type TasVerdict = 'match' | 'match_subset_cols' | 'mismatch'

export const VERDICT_TEXT: Record<TasVerdict, { label: string; tone: 'positive' | 'negative' }> = {
  match: { label: '리턴 결과 일치', tone: 'positive' },
  match_subset_cols: { label: '일치(열 초과)', tone: 'positive' },
  mismatch: { label: '불일치', tone: 'negative' },
}

const MATCH_TYPE: Record<string, string> = { SAMPLE_QUERY: '예시 질문', TARGET_TITLE: '대상 제목', TARGET_DESCRIPTION: '대상 설명' }
export const matchTypeText = (t: string | null) => (t ? MATCH_TYPE[t] ?? t : '—')

/** 열 이름 · 행 배열 → ResultTable 의 모양. 같은 이름의 열은 뒤에 번호를 붙인다 */
export function toRows(columns: string[], rows: Cell[][]): Rows {
  const seen: Record<string, number> = {}
  const names = columns.map((c) => { seen[c] = (seen[c] ?? 0) + 1; return seen[c] > 1 ? `${c} (${seen[c]})` : c })
  return { columns: names, rows: rows.map((r) => Object.fromEntries(names.map((n, i) => [n, r[i] ?? null]))) }
}

export async function getTasMeta(): Promise<TasMeta> {
  return (await api.get<TasMeta>('/api/nl2sql/tas/meta')).data
}

export interface TasHandlers {
  tas: (side: TasSide) => void
  selectai: (side: SelectAiSide) => void
  done: (verdict: TasVerdict | null) => void
  error: (message: string) => void
}

/** 같은 질문을 두 방식으로 — SSE(step(part) · done · error) */
export function runTasAsk(question: string, profile: string, on: TasHandlers): Promise<void> {
  return postSse('/api/nl2sql/tas/ask', { question, profile_name: profile }, (type, data) => {
    if (type === 'step') {
      if (data.part === 'tas') on.tas(data as TasSide)
      else on.selectai(data as SelectAiSide)
    } else if (type === 'done') on.done((data.compare?.verdict as TasVerdict) ?? null)
    else if (type === 'error') on.error(String(data?.message ?? data?.error ?? '실행 실패'))
  })
}
