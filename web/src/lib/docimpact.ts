/**
 * ⑦ 라이브 데모 › 문서 변경 영향도 분석 (2026-12-24, 설계 docs/design/10 11절). API 는 /api/live/spaces/<문서 세트>/…, 정본은 app/routers/live.py.
 * 조항의 이름(node)은 그래프의 짧은 이름 그대로다 — `d:<문서>_<조항 ID>`. 화면에는 `name`(「지침」 제8조)만 보인다.
 */
import { api } from './api'

export type MethodId = 'nlp' | 'vector' | 'ontology'
export const METHOD_IDS: MethodId[] = ['nlp', 'vector', 'ontology']
/** 방식 카드의 둘째 줄 — 찾는 방법과 판정하는 것. 이름(Select AI …)은 서버가 준다(`di_compare.METHODS`) */
export const METHOD_TECH: Record<MethodId, string> = { nlp: '질문 원문을 SQL로 변환(showsql), 조항 판정(chat)', vector: '의미가 가까운 조항 검색, Select AI로 판정', ontology: '조항 간 관계를 추론해 탐색, 규칙 판정' }
/** 질의 분석이 식별한 개정 조항을 어디에 넘기나 — Select AI 는 질문 원문만 받는다(질의 분석을 쓰지 않는다) */
export const METHOD_INPUT: Partial<Record<MethodId, string>> = { vector: '식별한 개정 조항의 변경 내역을 검색 질의로 재작성', ontology: '식별한 개정 조항을 SPARQL의 조건(VALUES)으로 전달' }

/** 처리 단계를 실행한 26ai 기능 — 방식의 단계 key 마다. 단계에 fn 이 있으면 그것을 쓴다 */
export const STEP_FN: Record<MethodId, Record<string, string[]>> = {
  nlp: { make: ['Select AI showsql'], run: ['SQL'], pick: ['Select AI chat'], next_make: ['Select AI showsql'], next_run: ['SQL', 'Select AI chat'] },
  vector: { rewrite: ['Select AI chat'], search: ['VECTOR_DISTANCE'], pick: ['Select AI chat'], next: ['VECTOR_DISTANCE', 'Select AI chat'] },
  ontology: { graph: ['SEM_MATCH'] },
}

export type RunStatus = 'OK' | 'PARTIAL' | 'ERROR'
export interface RunHead {
  run_id: number; kind: 'COMPARE' | 'IMPACT' | 'ADVICE'; method: MethodId | ''; question: string; subject: string[]; status: RunStatus
  elapsed_ms: number; graph_built_at: string; pinned: boolean; note: string; created_at: string
}

// ── 문서 세트 ────────────────────────────────────────────────────────────────
export interface Caution { code: string; text: string }
export interface Revision { key: string; doc: string; doc_title: string; doc_short: string; label: string; effective: string; notes: string[]; changes: number }
/** heads = 변경마다 한 줄 — 요건의 이름과 값, 새 용어, 조항 번호 */
export interface CardRow { unit: string; name: string; types: string[]; heads: { type: string; text: string }[]; old_label: string; new_label: string; old: string; new: string }
/** 개정된 외부 조항 하나 — 질의 분석이 고르고 세 방식이 받는다 */
export interface Card { node: string; name: string; doc: string; doc_title: string; label: string; title: string; changes: string[]; revisions: string[]; aspects: string[]; types: string[]; text: string; rows: CardRow[] }
export interface GraphHead { status: string; built_at: string; note: string; running_for: number | null; llm: boolean }
export interface SpaceInfo {
  space: { key: string; label: string }; graph: GraphHead; questions: { type: string; text: string }[]; truth: boolean; vectors: number
  runs: { impact: RunHead | null; advice: RunHead | null }; ready: boolean; reason: string; cautions: Caution[]; revisions: Revision[]; cards: Card[]
  methods: Record<MethodId, string>; articles?: number; profile?: string      // Select AI 프로필
}

// ── (자연어)질의 ─────────────────────────────────────────────────────────────
export type AskKind = 'fix' | 'gap' | 'number' | 'order' | 'conflict' | 'none'
/** 질문이 이름을 든 내규 — 세 방식의 답과 정답 대조를 그 내규로 좁힌다. 비어 있으면 내규 전체 */
export interface DocRef { code: string; title: string }
export interface Asked { question: string; kind: AskKind; kind_label: string; cards: string[]; docs: DocRef[]; ms: number; calls?: number; error: string }

export type Basis = 'text' | 'ai' | 'inferred' | 'structure' | 'place'
/** 영향 경로의 한 칸 — 어느 조항이 무슨 관계로 어디에 이어지고, 그 근거가 무엇인가 */
export interface PathStep {
  from: string; from_name: string; rel: string; rel_name: string; to: string; to_name: string; basis: Basis; reversed?: boolean
  sentence?: string; cited_as?: string; why?: string; share?: number | null; rule?: string; upper?: string; upper_name?: string; upper_rel?: string
  of?: { basis: Basis; sentence?: string; cited_as?: string; why?: string }
  requirements?: { mine: ReqRef; theirs: ReqRef; ai: boolean; why: string }[]; terms?: { used: string; defined: string }[]
}
export interface ReqRef { node: string; label: string; text: string; kind: string }

export interface Pick {
  node: string; name: string; title: string; doc: string; doc_title: string; action: 'fix' | 'check'; action_label: string; why: string; change: string; draft: string
  similarity: number | null; via: string; via_name: string; path: PathStep[]; rank: number
}
export interface EarlyPick { node: string; name: string; title: string; action: 'fix' | 'check'; why: string; change: string }
export interface FoundItem { node: string; name: string; title: string; rank: number; similarity: number | null; rows: number; terms: string[]; given: boolean; note?: string }

export interface Cell { t: string; n?: string }
export interface GraphQuery { key: string; title: string; how: string; sparql: string; sql: string; ms: number; count: number; filter?: string; columns: string[]; rows: Cell[][] }
export interface SqlHit { node: string; name: string; text: string; terms: string[] }
export interface VectorHit { node: string; name: string; rank: number; similarity: number; text: string; given: boolean }
export interface NextHit { node: string; name: string; rows: { node: string; name: string; similarity: number }[] }
/** Select AI 프로필에 등록된 것과, 이 질문에 붙은 업무 용어(Semantic Context) */
export interface SelectAiProfile { profile: string; model: string; tables: string[]; comments: number; annotations: number; instructions: string; source: string; terms: { term: string; definition: string }[] }
export type StepResult =
  | { kind: 'sql'; count: number; more: boolean; rows: SqlHit[] }
  | { kind: 'vector'; count: number; rows: VectorHit[] }
  | { kind: 'next'; count: number; rows: NextHit[] }
  | ({ kind: 'context'; count: number } & SelectAiProfile)
export interface Step {
  key: string; label: string; status?: 'running' | 'done'; failed?: boolean; card?: string; ms?: number; detail?: string; how?: string
  query?: { lang: 'sql' | 'sparql' | 'text'; text: string; binds?: { q?: string[]; [k: string]: unknown }; model?: string }
  gist?: string                            // LLM 의 입력에 든 개정 요지(LLM 작성)
  fn?: string[]                            // 그 단계를 실행한 26ai 기능
  call?: string                            // Select AI 호출문 — 질문 원문과 프로필
  prompt?: string                          // DB 가 조립한 프롬프트(showprompt). 2026-12-25 에 저장한 결과에서는 앱이 전달한 프롬프트
  terms?: string[]; result?: StepResult; queries?: GraphQuery[]; all?: { key: string; title: string; ms: number; count: number }[]
  picks?: EarlyPick[]; text?: string      // 첫 판정에서 고른 것 — 연관 조항을 찾는 동안 먼저 보인다
}
export interface Score { fix: string[]; right: string[]; check: string[]; allowed: string[]; wrong: string[]; want_fix: number; want_check: number; missed_fix: string[]; missed_check: string[] }
export interface Answer {
  method: MethodId; card: string; card_name: string; card_title: string; text: string; picks: Pick[]; near: Pick[]; found: FoundItem[]
  calls: number; elapsed_ms: number; shared_ms: number; steps: Step[]; error: string; score: Score | null
}
export interface AnswerTable { columns: string[]; rows: Cell[][] }
export interface CompareResult {
  question: string; kind: AskKind | ''; kind_label: string; method: MethodId; method_label: string; cards: string[]; docs?: DocRef[]; text: string; table: AnswerTable | null
  answers: Answer[]; calls: number; elapsed_ms: number; run_id: number; status: RunStatus
  names?: Record<string, { name: string; title: string }>       // 정답표에만 있는 조항의 이름
  asked?: { ms: number; calls: number; cards: string[] }         // 앞서 한 질의 분석(2026-12-25 부터 저장한다)
}

// ── 결과 비교 — 방식마다 다른 것을 가려낸다 ──
const DATES = /\d{4}\s*년(\s*\d+\s*월)?(\s*\d+\s*일)?|\d+\s*월\s*\d+\s*일/g
const AMOUNT = /\d[\d,.]*\s*(?:영업일|개월|시간|분기|주|일|년|회|억\s*원|만\s*원|원|%)/g
/** 글에 적힌 수치(「7영업일」) — 날짜와 조항 번호는 뺀다 */
export const amountsOf = (text: string) => (text.replace(DATES, ' ').match(AMOUNT) ?? []).map((x) => x.replace(/[\s,]/g, ''))
/** 개정 후의 수치 — 「5영업일 → 9영업일」 이면 화살표 뒤, 아니면 마지막에 적은 것 */
export const newAmount = (text: string) => amountsOf(text.slice(text.lastIndexOf('→') + 1)).at(-1) ?? ''
/** 두 방식이 적은 개정 후 수치가 다른가 — 한쪽의 값이 다른 쪽 글에 있으면 다르다고 하지 않는다(어느 것이 개정 후인지 글만으로 확실하지 않다) */
export function amountsDiffer(a: string, b: string): boolean {
  const [x, y] = [newAmount(a), newAmount(b)]
  return !!x && !!y && x !== y && !amountsOf(a).includes(y) && !amountsOf(b).includes(x)
}
/** 개정 후 기준을 계산한 근거 — RDF 의 질의 「개정 후 기준 수치」 가 그 조(node)의 항 · 호에 리턴한 행에서 */
export function basisOf(a: Answer, node: string): string {
  const q = a.steps.flatMap((s) => s.queries ?? []).find((x) => x.key === 'value_after')
  const inside = (n = '') => n.startsWith(node) && /^([_-]|$)/.test(n.slice(node.length))
  const row = q?.rows.find((r) => inside(r[0]?.n) && r[4]?.t)
  return row ? `외부 기준 ${row[3].t} + 내부 기한 ${row[4].t}` : ''
}

// ── 컨버지드 질의 ─────────────────────────────────────────────────────────────
export interface ConvergedSpec { key: string; title: string; how: string }
export interface ConvergedMeta { ready: boolean; reason: string; view: { name: string; exists: boolean }; model: string; parts: ConvergedSpec[] }
/** 부분 하나의 리턴 결과 — 표(columns · rows) 또는 JSON(json). ddl 은 이번 실행에서 뷰를 만들었을 때만 */
export interface ConvergedPart extends ConvergedSpec {
  sql: string; binds: Record<string, string | number>; columns: string[]; rows: Record<string, string | number | null>[]
  json?: unknown; count: number | null; summary?: { label: string; value: number }[]; ddl?: string; elapsed_ms: number; error?: string
}
export interface ConvergedCheck { articles_one: number | null; articles_graph: number | null; same: boolean | null }

// ── 영향도 분석 ────────────────────────────────────────────────────────────────
export type Action = 'revise' | 'add' | 'review' | 'follow' | 'refer' | 'keep'
export interface Finding {
  unit: string; name: string; text: string; action: Action; action_label: string; kind: string; kind_label: string; why: string; changes: string[]; change_units: string[]
  target: string; target_name: string; hops: number; link: string; link_label: string; ai: boolean; upstream: string; upstream_name: string; path: PathStep[]
  facts: Record<string, unknown>; verdict_label: string; also: { unit: string; name: string; text: string; path: PathStep[]; facts: Record<string, unknown> }[]
}
export interface Follower { node: string; name: string; unit: string; unit_name: string; rel: string; rel_name: string }
export interface Item {
  node: string; name: string; title: string; doc: string; doc_title: string; doc_kind: string; action: Action; action_label: string; owner: string; owner_name: string
  approval: string; approval_label: string; phase: number | null; effective: string; sources: { node: string; name: string }[]; findings: Finding[]; followers: Follower[]
}
export interface ChangeEvent {
  key: string; unit: string; name: string; old_name: string; title: string; type: string; type_label: string; aspects: string[]; revision: string; source: string; source_name: string
  old_text: string; new_text: string; effective: string; effective_for: { scope: string; date: string }[]; actor: string[]; not_applicable: string; note: string
  reach: number; items: number
}
export interface Place { node: string; name: string; unit: string; unit_name: string; score: number; reasons: { code: string; unit: string; unit_name: string; text: string }[] }
export interface Gap { change: string; unit: string; name: string; text: string; requirement: ReqRef; partial: { unit: string; name: string; missing?: string }[]; places: Place[] }
export interface ConflictSide { unit: string; name: string; requirement: string; label: string; amount: string }
export interface Conflict { lower: ConflictSide; upper: ConflictSide; verdict: string; verdict_label: string; in_worklist: boolean }
export interface Phase { phase: number; approval: string; approval_label: string; items: { node: string; name: string }[]; owners: Record<string, number> }
export interface ImpactView {
  revisions: Revision[]; changes: ChangeEvent[]; items: Item[]; gaps: Gap[]; conflicts: Conflict[]
  excluded: { unit: string; name: string; target_name: string; scope: string; target_scope: string }[]; phases: Phase[]; cautions: Caution[]
  summary: { actions: { action: Action; label: string; count: number }[]; todo: number; documents: number; owners: Record<string, number>; reached: number; needs_check: number }
  queries?: { key: string; title: string; count: number; ms: number }[]
}

export type Mark = [('same' | 'del' | 'ins'), string]
export interface DraftRow { kind: 'head' | 'same' | 'changed' | 'added' | 'gone'; label: string; old: Mark[]; new: Mark[] }
export interface Draft {
  node: string; name: string; full_name: string; title: string; head: string; by: string[]; by_label: string; ripple: boolean
  rows: { unit: string; label: string; old: string; new: string; by: string; added: boolean; gone: boolean }[]; table: DraftRow[]
  reasons: { text: string; sources: { unit: string; name?: string; text?: string }[] }[]
  parts: { what: string; label: string; new: boolean }[]; check: { text: string }[]; issues: { code: string; text: string; label: string }[]
  fixed: { code: string; text: string; label: string }[]; rounds: number; failed: string; made_at: string
}
export interface DraftSet { items: Record<string, Draft>; ripples: { lower_unit: string; lower_name: string; upper_unit: string; upper_name: string; mine_amount: string; theirs_amount: string }[]; linked?: { node: string; name: string; revised: boolean; uppers: { node: string; name: string }[] }[]; elapsed_ms: number }
export interface ImpactResponse { run: RunHead | null; view: ImpactView | null; outdated?: boolean; advice: DraftSet | null; advice_run: (RunHead & { outdated: boolean }) | null }

// ── 문서 · 온톨로지 · 그래프 ─────────────────────────────────────────────────
export interface DocVersion { version: string; role: string; pages: number | null; articles: number; clauses: number; links: number; terms: number; reqs: number; vec_doc_id: number | null; chunks: number }
export interface DocRow { code: string; title: string; kind: string; kind_label: string; internal: boolean; owner: string; partial: boolean; versions: DocVersion[] }
export interface DocDetail {
  code: string; title: string; kind_label: string; internal: boolean; owner: string; version: string; revised: string
  articles: { node: string; label: string; title: string; added: boolean; units: number; out: number; in: number; changes: string[] }[]
}
export interface Relation extends Omit<PathStep, 'to'> { to: string; other: string; other_name: string }
export interface ClauseUnit { node: string; depth: number; label: string; new_label: string; marker: string; text: string; new_text: string; added: boolean; changes: string[] }
export interface ClauseDetail {
  node: string; focus: string; name: string; title: string; doc: string; doc_title: string; kind_label: string; internal: boolean; owner: string; version: string; revised: string
  units: ClauseUnit[]; out: Relation[]; in: Relation[]
  requirements: { node: string; label: string; text: string; kind: string; unit_name: string; amount: string; direction: string; layer: string; follows: { label: string; name: string; node: string; amount: string; ai: boolean }[] }[]
  terms: { label: string; node: string; name: string }[]; defines: { label: string; matches: { label: string; node: string; name: string }[]; uses: { label: string; node: string; name: string }[] }[]
}
export interface OntoClass { name: string; label: string; parent: string; count: number }
export interface OntoRelation { name: string; label: string; parent: string; subject: string; object: string; layer: string; layer_label: string; note: string; asserted: number; inferred: number }
export interface Ontology {
  version: string; rulebase: string; ready: boolean; classes: OntoClass[]; relations: OntoRelation[]
  chains: { result: string; result_label: string; steps: { name: string; label: string }[]; inferred: number }[]
  axioms: { type: string; label: string; of: { name: string; label: string }[] }[]; totals: { asserted: number; inferred: number }
}
export interface TableColumn { name: string; type: string; nullable: boolean; pk: boolean; ref: string; fk: boolean; desc: string }      // ref = 참조하는 테이블(fk 가 아니면 외래키 없이 참조)
export interface TableInfo { name: string; label: string; group: string; desc: string; uses: string[]; rows: number; columns: TableColumn[] }
export interface TableModel { tables: TableInfo[]; groups: Record<string, string>; uses: Record<string, string>; total: number }
export interface GraphState {
  graph_status: string; note: string; built_at: string; running_for: number | null; network_name: string; namespace: string; rulebase: string; ready: boolean; running: boolean; edges: number
  graphs: { layer: string; label: string; name: string; exists: boolean; triples: number; inferred_from: boolean }[]
  inferred: { name: string; exists: boolean; status: string | null; triples: number }; collection: { name: string; exists: boolean }
  onto_version: string; onto_current: boolean; statements: { key: string; label: string; sql: string }[]; layers: { key: string; label: string }[]
  examples: { title: string; sparql: string }[]; row_limit: number
}
export interface Triples {
  total: number; page: number; size: number; sql: string; elapsed_ms: number; rows: { s: string; p: string; p_label: string; o: string; literal: boolean }[]
  predicates: { p: string; label: string; count: number }[]; names?: Record<string, string>      // 내부 이름(d:…) → 조항 · 요건 · 용어의 이름
}
export interface SparqlResult { ok: boolean; error?: string; columns?: string[]; rows?: { t: string; literal: boolean }[][]; count?: number; sql?: string; elapsed_ms?: number; limited?: boolean; depth?: number | null; names?: Record<string, string> }

/** 추론 전후 비교 — 같은 SPARQL 을 추론 그래프 없이, 추론 그래프와 함께. new = 추론으로 더 나온 행 */
export interface InferExample { index: number; title: string; rule: string; sparql: string }
export interface InferSide { ok: boolean; error?: string; columns?: string[]; rows?: { t: string; literal: boolean }[][]; new?: boolean[]; count?: number; added?: number; sql?: string; elapsed_ms?: number; limited?: boolean }
export interface InferResult extends InferExample { plain: InferSide; inferred: InferSide; rulebase: string; names: Record<string, string> }

// ── 호출 ─────────────────────────────────────────────────────────────────────
export const spaceUrl = (space: string, path = '') => `/api/live/spaces/${encodeURIComponent(space)}${path}`
const get = <T>(space: string, path = '', params?: Record<string, unknown>) => api.get<T & { success: boolean }>(spaceUrl(space, path), { params }).then((r) => r.data as T)
const post = <T>(space: string, path: string, body: unknown) => api.post<T & { success: boolean }>(spaceUrl(space, path), body).then((r) => r.data as T)

export const getSpace = (s: string) => get<SpaceInfo>(s)
export const askQuestion = (s: string, question: string) => post<Asked>(s, '/ask', { question })
export const getRuns = (s: string, kind = 'COMPARE') => get<{ runs: RunHead[] }>(s, '/runs', { kind }).then((d) => d.runs)
export const getRun = (s: string, id: number) => get<{ run: RunHead; result: CompareResult }>(s, `/runs/${id}`)
export const pinRun = (s: string, id: number, on: boolean) => api.put(spaceUrl(s, `/runs/${id}/pin`), { on }).then((r) => r.data)
export const getConverged = (s: string) => get<ConvergedMeta>(s, '/converged')
export const getImpact = (s: string) => get<ImpactResponse>(s, '/impact')
export const runImpact = (s: string, revisions: string[]) => post<ImpactResponse>(s, '/impact', { revisions })
export const getDocs = (s: string) => get<{ docs: DocRow[] }>(s, '/docs').then((d) => d.docs)
export const getDoc = (s: string, code: string) => get<{ doc: DocDetail }>(s, `/docs/${encodeURIComponent(code)}`).then((d) => d.doc)
export const getClause = (s: string, node: string) => get<{ clause: ClauseDetail }>(s, `/clause/${encodeURIComponent(node.replace(/^d:/, ''))}`).then((d) => d.clause)
export const getTables = (s: string) => get<TableModel>(s, '/tables')
export const getOntology = (s: string) => get<Ontology>(s, '/ontology')
export const getGraph = (s: string) => get<GraphState>(s, '/graph')
export const getTriples = (s: string, p: { layer: string; q?: string; pred?: string; page?: number; size?: number }) => get<Triples>(s, '/graph/triples', p)
export const getInferExamples = (s: string) => get<{ examples: InferExample[] }>(s, '/graph/infer').then((d) => d.examples)
export const runInfer = (s: string, index: number) => post<InferResult>(s, '/graph/infer', { index })
export const runSparql = (s: string, query: string, depth?: number | null) => post<SparqlResult>(s, '/graph/sparql', depth ? { query, depth } : { query })

// ── 화면의 나눔과 색 ─────────────────────────────────────────────────────────
/** 영향도 분석의 보조 정보 — 세 열 아래에 접어 둔다(주소 `&part=`) */
export const IMPACT_EXTRAS = [
  { id: 'order', label: '정비 순서' },
  { id: 'conflicts', label: '내규 간 불일치' },
] as const
export type ImpactExtra = (typeof IMPACT_EXTRAS)[number]['id']

export const DOC_PARTS = [
  { id: 'list', label: '문서 목록' },
  { id: 'tables', label: '테이블 모델' },
  { id: 'model', label: '온톨로지 모델' },
] as const
export type DocPart = (typeof DOC_PARTS)[number]['id']

/** 담당자가 손을 대거나 정해야 하는 조치 */
export const TO_DO: Action[] = ['revise', 'add', 'review']
const WEIGHT: Record<Action, number> = { revise: 0, add: 1, review: 2, follow: 3, refer: 4, keep: 5 }
/** 내규의 조 하나와, 고른 개정 조항 때문에 걸린 사유(무거운 것부터) — 조치도 그 사유 가운데 가장 무거운 것이다 */
export interface Target { item: Item; action: Action; action_label: string; findings: Finding[] }
/** 상위 내규의 개정안과 대조한 연동 조항 — 함께 고치게 된 것(개정안이 있다) */
export const isLinkedRevision = (d?: Draft | null) => !!d?.ripple && d.rows.length > 0
/** 고칠 조인가 — 정비 대상이거나, 상위 내규를 고치면서 함께 고치게 된 연동 조항 */
export const needsWork = (t: Target, drafts?: Record<string, Draft>) => TO_DO.includes(t.action) || t.action === 'follow' && isLinkedRevision(drafts?.[t.item.node])
/** 변경들(없으면 전부)이 닿은 내규의 조 */
export function targetsOf(view: ImpactView, changes?: string[]): Target[] {
  const out: Target[] = []
  for (const item of view.items) {
    const findings = (changes ? item.findings.filter((f) => f.changes.some((c) => changes.includes(c))) : [...item.findings]).sort((a, b) => WEIGHT[a.action] - WEIGHT[b.action])
    if (findings.length) out.push({ item, action: findings[0].action, action_label: findings[0].action_label, findings })
  }
  return out.sort((a, b) => WEIGHT[a.action] - WEIGHT[b.action])
}
type Tone = 'default' | 'primary' | 'positive' | 'negative' | 'warm' | 'info' | 'code'
export const ACTION_TONE: Record<string, Tone> = { revise: 'negative', add: 'primary', review: 'warm', follow: 'info', refer: 'default', keep: 'positive' }
export const PICK_TONE: Record<Pick['action'], Tone> = { fix: 'negative', check: 'info' }
export const CHANGE_TONE: Record<string, Tone> = { 신설: 'positive', 개정: 'warm', 삭제: 'negative', '번호 변경': 'info' }
export const BASIS_LABEL: Record<Basis, string> = { text: '본문 명시', ai: '내용 판단', inferred: '추론', structure: '조항 계층', place: '반영 위치' }
export const BASIS_TONE: Record<Basis, Tone> = { text: 'positive', ai: 'warm', inferred: 'info', structure: 'default', place: 'primary' }

/** 「2026-12-23T10:58:46Z」 · Oracle 의 UTC 글 → 현지 시각. 시간대가 없으면 UTC 로 본다 */
export const utc = (s: string | null | undefined) => (s && !/Z|[+-]\d\d:?\d\d$/.test(s) ? `${s.replace(' ', 'T')}Z` : s ?? '')
