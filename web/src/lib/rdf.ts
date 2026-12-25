/**
 * ③ Graph › RDF (2026-12-17). API 는 /api/rdf/{…}, 정본은 app/rdf.py.
 * 값 하나(Term) = 이름(IRI) · 글(literal) · 빈 노드 — 화면은 `short`(`:doyun` · `rdfs:label`)로 보이고 원래 값은 title 로.
 */
import { api } from './api'

export type RdfRulebase = '' | 'RDFS' | 'OWLPRIME'
export type RdfSource = 'asserted' | 'RDFS' | 'OWLPRIME'
export interface RdfTerm { v: string | null; short: string | null; kind: 'uri' | 'literal' | 'bnode' | 'none'; lang?: string | null; new?: boolean }
export interface RdfInferred { rulebase: 'RDFS' | 'OWLPRIME'; name: string; exists: boolean; status: string | null; triples: number }
export interface RdfStatement { key: string; label: string; note: string; sql: string }
export interface RdfStatus { network: boolean; graph: boolean; triples: number; inferred: RdfInferred[] }
export interface RdfMeta extends RdfStatus {
  set: string; label: string; desc: string; network_name: string; graph_name: string; namespace: string
  java: string | null; sparql_ready: boolean; ready: boolean; statements: RdfStatement[]; sample_triples: number
}
export interface RdfStep { key: string; label: string; status: 'running' | 'done' | 'failed' | 'skipped'; sql: string; elapsed_ms?: number; rows?: number | null; error?: string; note?: string }
export interface RdfTriple { s: RdfTerm; p: RdfTerm; o: RdfTerm }
export interface RdfTriples {
  source: RdfSource; total: number; page: number; size: number; elapsed_ms: number; rows: RdfTriple[]
  predicates: { p: string; short: string; n: number }[]; sql: string; binds: Record<string, string | number>
}
export interface RdfMatch { ok: boolean; sql: string; error?: string; hint?: string | null; elapsed_ms: number; columns: string[]; rows: RdfTerm[][]; count: number; truncated?: boolean }
export interface RdfInferExample { index: number; title: string; rule: string; rulebase: 'RDFS' | 'OWLPRIME'; what: string; sparql: string }
export interface RdfCompare extends RdfInferExample { plain: RdfMatch; inferred: RdfMatch; added: number }
export interface RdfSparqlExample { title: string; rulebase: RdfRulebase; sparql: string }
export interface RdfExamples { infer: RdfInferExample[]; sparql: RdfSparqlExample[]; prefix: string; rulebases: string[]; row_limit: number }
export interface RdfSparqlResult extends RdfMatch { rulebase: RdfRulebase; sparql: string; translated_sql?: string; translate_error?: string }

export const getRdfMeta = () => api.get<RdfMeta & { success: boolean }>('/api/rdf/meta').then((r) => r.data)
export interface RdfGraphNode {
  id: string; short: string; label: string; kind: 'class' | 'property' | 'resource'; types: string[]
  literals: { p: string; v: string; lang: string | null; inferred: boolean }[]
}
export interface RdfGraphEdge { s: string; p: string; o: string; p_short: string; inferred: boolean; rulebase: RdfRulebase }
export interface RdfGraph {
  set: string; rulebase: RdfRulebase; nodes: RdfGraphNode[]; edges: RdfGraphEdge[]; truncated: boolean; edge_limit: number
  counts: { asserted: number; inferred: number }; sql: string; binds: Record<string, string>; elapsed_ms: number
}

export const getRdfGraph = (rulebase: RdfRulebase) => api.get<RdfGraph>('/api/rdf/graph', { params: { rulebase } }).then((r) => r.data)
export const getRdfExamples = () => api.get<RdfExamples>('/api/rdf/examples').then((r) => r.data)
export const getRdfTriples = (params: { source: RdfSource; q?: string; pred?: string; vocab?: boolean; page?: number; size?: number }) =>
  api.get<RdfTriples>('/api/rdf/triples', { params }).then((r) => r.data)
export const rdfInferCompare = (index: number) => api.post<RdfCompare>('/api/rdf/infer/compare', { index }).then((r) => r.data)
export const rdfSparql = (query: string, rulebase: RdfRulebase, translate: boolean) =>
  api.post<RdfSparqlResult>('/api/rdf/sparql', { query, rulebase, translate }).then((r) => r.data)
export const dropRdfSample = () => api.post<{ success: boolean; dropped: string[]; message: string }>('/api/rdf/sample/drop', {}).then((r) => r.data)

/** 「데이터」 줄의 기본 예제 이름 — Property Graph 의 「기본 예제(SNS)」 와 같은 꼴 */
export const RDF_SAMPLE_LABEL = '기본 예제(가족 관계)'

export const RDF_PARTS = [
  { id: 'define', label: '정의' },
  { id: 'explore', label: '그래프 탐색' },       // 기본 예제에서만 — 문서 온톨로지 세트에서는 GraphRdf 가 감춘다
  { id: 'triples', label: '트리플' },
  { id: 'infer', label: '추론' },
  { id: 'sparql', label: 'SPARQL' },
] as const
export type RdfPartId = (typeof RDF_PARTS)[number]['id']
export const RULE_LABEL: Record<RdfRulebase, string> = { '': '추론 없이', RDFS: 'RDFS', OWLPRIME: 'OWLPRIME' }
