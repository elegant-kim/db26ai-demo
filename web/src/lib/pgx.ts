/**
 * ③ Graph › Property Graph 의 예제 세트 — /api/pgx/* (정본 app/pgx.py).
 * 예제의 이름 · 낱말 · 질의는 서버의 정의에서 온다 — 화면에 적지 않는다.
 */
import { api } from './api'
import { fromColumnsData, fromGraphSide, type Cell, type Rows } from './normalize'
import type { PgqCompare } from './graph'

export interface PgxProp { key: string; label: string }
export interface PgxKind { kind: string; label: string; n: number; name?: string; src?: string; dst?: string; props: PgxProp[] }
export interface PgxKinds { nodes: PgxKind[]; edges: PgxKind[] }
export interface PgxTable { table: string; role: 'vertex' | 'edge'; kind: string; label: string; key: string; src?: string; dst?: string; rows: number | null }
export interface PgxStatement { key: string; label: string; note?: string; sql: string; rows?: number }
export interface PgxSet {
  id: string; label: string; desc: string; hidden: boolean; graph_name: string; exists: boolean; stale: boolean; reason: string | null
  counts: { nodes: number; edges: number; by_label: Record<string, number> }
  seed: { nodes: number; edges: number; by_label: Record<string, number> }
  tables: PgxTable[]; kinds: PgxKinds; queries: number; ddl: string; statements: PgxStatement[]
}
export interface PgxMeta { sets: PgxSet[]; busy: boolean }
export type PgxProps = Record<string, Cell>
export interface PgxNode { id: string; label: string; kind: string; props: PgxProps }
export interface PgxEdge { id: string; s: string; t: string; kind: string; props: PgxProps }
export interface PgxGraph { set: string; nodes: PgxNode[]; edges: PgxEdge[]; kinds: PgxKinds; sql: string; elapsed_ms: number; truncated: boolean }
export interface PgxQuery { index: number; key: string; title: string; question: string; what: string; expect: number; hops: number | null; pgq: string; sql: string }
export interface PgxHighlight { nodes: string[]; edges: string[] }
export interface PgxRun {
  index: number; title: string; question: string; what: string
  result: Rows; sql: string; elapsedMs: number; rowCount: number; highlight: PgxHighlight
}
export interface PgxNeighbor { direction: 'OUT' | 'IN'; edge: string; edge_kind: string; edge_label: string; id: string; label: string; kind: string }
export interface PgxExpand { node: PgxNode; nodes: PgxNode[]; edges: PgxEdge[]; neighbors: PgxNeighbor[]; sql_executed: string; binds: Record<string, Cell>; elapsed_ms: number }
export interface PgxStep { key: string; label: string; status: 'running' | 'done' | 'failed'; sql?: string; elapsed_ms?: number; rows?: number | null; error?: string }

/** 결과 열의 이름을 보일 이름으로 — 같은 이름이 둘이면 뒤의 것은 원래 열 이름을 둔다(열이 합쳐지지 않게) */
export function relabel(r: Rows, labels: Record<string, string>): Rows {
  const seen = new Set<string>()
  const names = r.columns.map((c) => {
    const n = labels[c] && !seen.has(labels[c]) ? labels[c] : c
    seen.add(n)
    return n
  })
  return { ...r, columns: names, rows: r.rows.map((row) => Object.fromEntries(r.columns.map((c, i) => [names[i], row[c] ?? null]))) }
}

export const getPgxMeta = () => api.get<PgxMeta>('/api/pgx/meta').then((r) => r.data)
export const getPgxGraph = (set: string) => api.get<PgxGraph>('/api/pgx/graph', { params: { set } }).then((r) => r.data)
export const getPgxQueries = (set: string) => api.get<{ queries: PgxQuery[] }>('/api/pgx/queries', { params: { set } }).then((r) => r.data.queries)
export const expandPgxNode = (set: string, id: string) => api.post<PgxExpand>('/api/pgx/expand', { set, id }).then((r) => r.data)
export const dropPgxSet = (set: string) => api.post<{ message: string }>('/api/pgx/drop', { set }).then((r) => r.data)
export const pgxRecentEndpoint = (set: string) => `/api/pgx/recent-queries?set=${encodeURIComponent(set)}`

export async function runPgxQuery(set: string, index: number): Promise<PgxRun> {
  const { data } = await api.post('/api/pgx/run', { set, index })
  const result = relabel(fromColumnsData({ columns: data.columns, data: data.rows, elapsed_ms: data.elapsed_ms, sql_executed: data.sql_executed }), data.column_labels ?? {})
  return {
    index, title: data.title, question: data.question, what: data.what, result, sql: data.sql_executed,
    elapsedMs: data.elapsed_ms, rowCount: data.row_count, highlight: data.highlight,
  }
}

/** 응답 모양이 OCI 의 비교와 같다 — PgqResult 를 그대로 쓴다 */
export async function comparePgx(set: string, index: number): Promise<PgqCompare> {
  const { data } = await api.post('/api/pgx/compare', { set, query_index: index })
  const labels: Record<string, string> = data.column_labels ?? {}
  return {
    label: data.label, why: data.why,
    sql: relabel(fromGraphSide(data, 'sql'), labels), pgq: relabel(fromGraphSide(data, 'pgq'), labels),
    sqlPlan: { text: data.sql_plan, error: data.sql_plan_error }, pgqPlan: { text: data.pgq_plan, error: data.pgq_plan_error },
    has: { sql: true, pgq: true }, truncated: { sql: false, pgq: false },
  }
}
