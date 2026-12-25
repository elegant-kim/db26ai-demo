/** 자연어 질문 화면(components/demo/AskView)이 읽는 모양 — /api/env/ask* 와 /api/pgx/ask* 가 같이 쓴다. */
export interface AskViewMeta { ready: boolean; model: string | null; base_profile: string | null; max_rows: number }
export interface AskItem {
  at: number                 // 물은 시각 — 목록의 키
  question: string
  mode: 'pgq' | 'sql'
  profile: string
  model: string | null
  hint_used: boolean
  masked?: boolean           // OCI 환경에만
  gen_ms: number | null
  run_ms?: number | null
  log_id: number | null
  stage: 'done' | 'generate' | 'check' | 'run'
  error?: string | null
  sql?: string | null
  columns?: string[]
  data?: Record<string, unknown>[]
  truncated?: boolean
}
