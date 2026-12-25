/**
 * ③ Property Graph — OCI 환경을 그래프로 (2026-11-28, 옛 SALES_GRAPH 화면 대체). API 는 /api/env/{...}, 정본은 app/envgraph.py.
 * 노드 id 는 서버가 주는 해시(리소스) 또는 `p:<프로젝트 키>` — OCID 를 가려도 펼치기가 된다.
 */
import { api } from './api'
import { fromColumnsData, fromGraphSide, type Rows } from './normalize'

export type EnvSource = 'sample' | 'real'
export interface EnvSourceInfo { id: EnvSource; label: string; available: boolean; note: string; desc: string; configured?: boolean }
export interface EnvMeta {
  sources: EnvSourceInfo[]; default_source: EnvSource
  mask: { mode: 'lock' | 'on' | 'off'; locked: boolean; real_default: boolean }
  hidden_rel: string; max_hops: number
}

export interface EnvTags { purpose: string | null; auto_stop: string | null; expiry: string | null; owner: string | null }
export interface EnvFindingRef { rule_key: string; severity: 'INFO' | 'WARN'; message?: string }
export interface EnvNode {
  id: string; kind: 'project' | 'resource'; name: string; type: string | null; project: string
  ocid?: string | null; compartment?: string | null; state?: string | null
  managed_by?: string | null; managed_kind?: 'terraform' | 'orm' | 'manual' | 'system'; running?: boolean
  count?: number | null; hops?: number
  created?: string | null; tags?: EnvTags; details?: Record<string, unknown> | null; findings?: EnvFindingRef[]
  project_name?: string; missing_tags?: string[]
}
export interface EnvEdge { source: string; target: string; type: string; kind: 'relates' | 'belongs_to'; rel_source?: string | null; note?: string | null }
export interface EnvNeighbor { direction: 'OUT' | 'IN'; rel_type: string; rel_source: string | null; note: string | null; id: string; name: string; type: string | null; project: string; running: boolean }
export interface EnvQuery { sql_executed: string; binds?: Record<string, string>; elapsed_ms: number }
/** 화면의 숫자 · 목록을 만든 질의 — 문장의 글만(값은 bind) */
export interface EnvSql { label: string; sql: string }

export interface EnvOverview extends EnvQuery {
  queries: EnvSql[]
  source: EnvSource; masked: boolean
  run: { run_id: number; collected_at: string; scope_root: string; resource_count: number | null; note: string | null; runs: number } | null
  totals: { resources: number; running: number; running_vm: number; running_db: number; unmanaged: number; auto_created: number; types: number }
  relations: { total: number; by_type: { rel_type: string; count: number }[] }
  projects: { project_key: string; name: string; description: string | null; resources: number; running: number; unmanaged: number }[]
  findings: { total: number; warn: number; by_rule: Record<string, number>; items: { rule_key: string; severity: 'INFO' | 'WARN'; message: string; node_id: string; name: string; type: string; project: string }[] }
  changes: Partial<Record<'CREATED' | 'UPDATED' | 'DELETED', number>>
}
export interface EnvResources extends EnvQuery { source: EnvSource; masked: boolean; items: EnvNode[]; count: number; queries: EnvSql[]; limit: number; truncated: boolean }
export interface EnvGraphData extends EnvQuery { nodes: EnvNode[]; edges: EnvEdge[]; limit?: number; truncated?: boolean }
export interface EnvExpand extends EnvGraphData { center: EnvNode; neighbors?: EnvNeighbor[]; masked: boolean }
export interface EnvImpact extends EnvGraphData { center: EnvNode; origin: EnvNode[]; hops: number; direction: 'in' | 'out' }

// ── 변경 이력 (2026-11-30) ──
export type ChangeType = 'CREATED' | 'UPDATED' | 'DELETED'
export interface EnvChangeField { field: string; before: unknown; after: unknown }
export interface EnvChangeItem {
  run_id: number; change_type: ChangeType; type: string | null; name: string; ocid: string | null
  node_id: string | null; project: string | null; project_name: string | null; fields: EnvChangeField[]
}
export interface EnvRunRow { run_id: number; collected_at: string | null; scope_root: string | null; resource_count: number | null; note: string | null; created: number; updated: number; deleted: number }
export interface EnvChanges extends EnvQuery { source: EnvSource; masked: boolean; runs: EnvRunRow[]; items: EnvChangeItem[]; totals: Record<ChangeType, number>; count: number; queries: EnvSql[]; limit: number; truncated: boolean }

// ── 질문 (2026-11-30) — 정본 app/envask.py ──
export type AskMode = 'pgq' | 'sql'
export interface AskMeta {
  source: EnvSource; ready: boolean; base_profile: string | null; model: string | null; max_rows: number
  profiles: { mode: AskMode; name: string; exists: boolean; status: string | null }[]
  hints: Record<AskMode, string>; examples: { mode: AskMode; q: string }[]
}
export interface AskAnswer {
  source: EnvSource; mode: AskMode; question: string; profile: string; model: string | null; hint_used: boolean; masked: boolean
  stage: 'generate' | 'check' | 'run' | 'done'; error?: string; sql?: string
  columns?: string[]; data?: Record<string, unknown>[]; row_count?: number; truncated?: boolean
  gen_ms: number | null; run_ms?: number; log_id: number | null
  at?: number      // 화면에서 붙이는 시각(목록 key)
}
export interface AskSetupResult { created: string[]; message: string; base_profile: string; sql_executed: string | null }

export interface PgqQueryDef { index: number; label: string; why: string; sql: string; pgq: string }
export interface PgqPlan { text?: string; error?: string }
export interface PgqCompare {
  label: string; why: string; sql: Rows; pgq: Rows; sqlPlan: PgqPlan; pgqPlan: PgqPlan
  /** 실행한 쪽 — 직접 입력은 한쪽만 실행할 수 있다 */
  has: { sql: boolean; pgq: boolean }
  truncated: { sql: boolean; pgq: boolean }
}
export interface PgqCustom { sql: string; pgq: string }
export interface PgqGraphDef { exists: boolean; reason: string | null; writable: boolean; ddl: string; note: string | null }
/** 그래프 정의(DDL)의 테이블 한 줄 — DDL 글에 적힌 것만 읽는다 */
export interface DdlTable { table: string; alias: string | null; role: 'vertex' | 'edge'; key: string; label: string; source: string | null; destination: string | null }
export function ddlTables(ddl: string): DdlTable[] {
  const out: DdlTable[] = []
  for (const [role, head] of [['vertex', /VERTEX\s+TABLES\s*\(/i], ['edge', /EDGE\s+TABLES\s*\(/i]] as const) {
    const m = head.exec(ddl)
    if (!m) continue
    // 괄호 깊이를 세어 바깥 쉼표에서만 자른다
    let depth = 0, item = ''
    const items: string[] = []
    for (const ch of ddl.slice(m.index + m[0].length)) {
      if (ch === '(') depth++
      if (ch === ')' && --depth < 0) break
      if (ch === ',' && depth === 0) { items.push(item); item = '' } else item += ch
    }
    items.push(item)
    for (const raw of items) {
      const t = /^\s*([\w.$#]+)(?:\s+AS\s+(\w+))?/i.exec(raw)
      if (!t) continue
      const ref = (side: string) => {
        const r = new RegExp(`${side}\\s+KEY\\s*\\(([^)]*)\\)\\s*REFERENCES\\s+(\\w+)`, 'i').exec(raw)
        return r ? `${r[2]} (${r[1].trim()})` : null
      }
      out.push({
        table: t[1], alias: t[2] ?? null, role,
        key: /(?<!\bSOURCE\s)(?<!\bDESTINATION\s)\bKEY\s*\(([^)]*)\)/i.exec(raw)?.[1].trim() ?? '—',
        label: /\bLABEL\s+(\w+)/i.exec(raw)?.[1] ?? '—',
        source: ref('SOURCE'), destination: ref('DESTINATION'),
      })
    }
  }
  return out
}

export interface ActionResult { success: boolean; message?: string; error?: string; sql_executed?: string }

const q = (source: EnvSource, mask: boolean | null, extra: Record<string, unknown> = {}) => ({ params: { source, ...(mask === null ? {} : { mask }), ...extra } })

export const getEnvMeta = () => api.get<EnvMeta>('/api/env/meta').then((r) => r.data)
export const getEnvOverview = (s: EnvSource, mask: boolean | null) => api.get<EnvOverview>('/api/env/overview', q(s, mask)).then((r) => r.data)
export const getEnvResources = (s: EnvSource, mask: boolean | null) => api.get<EnvResources>('/api/env/resources', q(s, mask)).then((r) => r.data)
export const getGraphSeed = (s: EnvSource) => api.get<EnvGraphData>('/api/env/graph/seed', { params: { source: s } }).then((r) => r.data)
export const getGraphFull = (s: EnvSource, mask: boolean | null, o: { include_system: boolean; include_compartment: boolean }) =>
  api.get<EnvGraphData>('/api/env/graph/full', q(s, mask, o)).then((r) => r.data)
export const expandNode = (s: EnvSource, id: string, mask: boolean | null, o: { include_system: boolean; include_compartment: boolean }) =>
  api.post<EnvExpand>('/api/env/graph/expand', { source: s, id, mask, ...o }).then((r) => r.data)
export const impactOf = (s: EnvSource, id: string, mask: boolean | null, o: { hops: number; direction: 'in' | 'out'; include_system: boolean }) =>
  api.post<EnvImpact>('/api/env/graph/impact', { source: s, id, mask, ...o }).then((r) => r.data)

export const getEnvChanges = (s: EnvSource, mask: boolean | null) => api.get<EnvChanges>('/api/env/changes', q(s, mask)).then((r) => r.data)
export const getAskMeta = (s: EnvSource) => api.get<AskMeta>('/api/env/ask/meta', { params: { source: s } }).then((r) => r.data)
export const setupAsk = (s: EnvSource, recreate = false) => api.post<AskSetupResult>('/api/env/ask/setup', { source: s, recreate }).then((r) => r.data)
export const askEnv = (s: EnvSource, mode: AskMode, question: string, mask: boolean | null, useHint: boolean) =>
  api.post<AskAnswer>('/api/env/ask', { source: s, mode, question, mask, use_hint: useHint }).then((r) => r.data)

export const getPgqQueries = () => api.get<{ compare: PgqQueryDef[] }>('/api/env/pgq/queries').then((r) => r.data.compare)
export async function comparePgq(s: EnvSource, what: number | PgqCustom, mask: boolean | null): Promise<PgqCompare> {
  const body = typeof what === 'number' ? { query_index: what } : { custom: what }
  const { data } = await api.post('/api/env/pgq/compare', { source: s, mask, ...body })
  return {
    label: data.label, why: data.why, sql: fromGraphSide(data, 'sql'), pgq: fromGraphSide(data, 'pgq'),
    sqlPlan: { text: data.sql_plan, error: data.sql_plan_error }, pgqPlan: { text: data.pgq_plan, error: data.pgq_plan_error },
    has: { sql: data.sql_query !== undefined, pgq: data.pgq_query !== undefined },
    truncated: { sql: !!data.sql_truncated, pgq: !!data.pgq_truncated },
  }
}
export const getGraphDef = (s: EnvSource) => api.get<PgqGraphDef>('/api/env/pgq/graph', { params: { source: s } }).then((r) => r.data)
export const createSampleGraph = () => api.post<ActionResult>('/api/env/pgq/graph/create').then((r) => r.data)
export const dropSampleGraph = () => api.post<ActionResult>('/api/env/pgq/graph/drop').then((r) => r.data)
export const envRecentQueries = () => api.get('/api/env/recent-queries').then((r) => fromColumnsData(r.data))

// ── 표시 규칙 (화면 세 곳이 같이 쓴다) ──
export const REL_LABEL: Record<string, string> = {
  IN_VCN: 'VCN 에 속함', IN_SUBNET: '서브넷에 있음', PROTECTED_BY: '보호받음', ATTACHED_TO: '붙어 있음', ACL_ALLOWS: '접속 허용',
  MANAGED_BY: '스택이 관리', IN_VAULT: 'Vault 에 있음', GRANTS_ACCESS: '접근 허용', USES: '사용', IN_COMPARTMENT: '컴파트먼트에 속함', BELONGS_TO: '프로젝트 소속',
}
export const RULE_LABEL: Record<string, string> = {
  DRIFT: '코드와 다름', UNMANAGED: 'IaC 미관리', CROSS_PROJECT: '다른 프로젝트 설정', NO_PURPOSE: 'Purpose 없음', EXPIRED: '기한 지남', RUNNING_COST: '가동 비용',
}
export const CHANGE_LABEL: Record<ChangeType, string> = { CREATED: '신규', UPDATED: '변경', DELETED: '삭제' }
export const CHANGE_TONE: Record<ChangeType, 'positive' | 'warm' | 'negative'> = { CREATED: 'positive', UPDATED: 'warm', DELETED: 'negative' }
export const MANAGED_LABEL: Record<string, string> = { terraform: 'Terraform', orm: 'RM 스택', manual: '수작업', system: '자동 생성' }
export const MANAGED_TONE: Record<string, 'positive' | 'info' | 'warm' | 'default'> = { terraform: 'positive', orm: 'info', manual: 'warm', system: 'default' }
/** 프로젝트 → 범주 색 토큰. 순서는 처음 본 순서라 화면 세 곳에서 같은 색이 된다 */
export function projectColorVar(keys: string[], key: string): string {
  const i = keys.indexOf(key)
  return `--cat-${((i < 0 ? keys.length : i) % 8) + 1}`
}
