import { api } from './api'
import { fromColumnsData, type Rows } from './normalize'

export type SearchMode = 'vector' | 'keyword' | 'hybrid' | 'hvi' | 'compare'
/** 검색 모드 4종 — 정본은 app/routers/vector.py 의 분기. 하이브리드가 26ai 의 차별점 */
/** 검색 모드 5종 — 순서는 학습 순서(2026-09-09 P1): 아는 것(키워드) → 새것(의미) → 나란히(비교) → 합치기(수동) → 26ai(HVI). 기본 선택은 의미 검색 */
export const SEARCH_MODES: { value: SearchMode; label: string; hint: string }[] = [
  { value: 'keyword', label: '키워드 검색', hint: 'Oracle Text CONTAINS / LIKE' },
  { value: 'vector', label: '의미 검색', hint: 'VECTOR_DISTANCE — 코사인 거리' },
  { value: 'compare', label: '비교', hint: '키워드 검색 · 의미 검색 비교' },
  { value: 'hybrid', label: '수동 하이브리드', hint: 'CONTAINS + VECTOR_DISTANCE 한 SQL 가중합(앱)' },
  { value: 'hvi', label: 'Hybrid Vector Index (26ai)', hint: 'DBMS_HYBRID_VECTOR.SEARCH — DB의 순위 융합(RRF)' },
]
/** 환경 탭 「이 문장을 벡터로」 기본 문장 — 관객이 방금 본 화면 문구라서 결과가 낯설지 않다 */
export const ENV_EMBED_SAMPLE = '보험금 청구 절차는 어떻게 되나요?'

/** 「질의 재작성」 · 「재정렬」 을 켠 검색의 진행 문구 — 켠 단계만 끼워 넣는다 */
export const loadingSteps = (rewrite: boolean, rerank: boolean) => [
  ...(rewrite ? ['질의 재작성 중… (LLM)'] : []), '질문 임베딩 중…', '검색 중…', ...(rerank ? ['후보를 다시 고르는 중… (LLM)'] : []), 'RAG 답변 생성 중…',
]
/**
 * 시연 카드(2026-12-10) — 옛 예시 질문(코드에 박힌 문장)을 대신한다. 카드는 DB(VEC_DEMO_CARD)에 있고 문서에 딸린다:
 * doc_pattern(파일 이름 LIKE 패턴)이 올라와 있는 문서와 맞을 때만 available. 누르면 방식 · 스위치 · 문서를 맞추고 돌린다. 정본 app/vector_cards.py
 */
export interface DemoCard {
  id: number; doc_pattern: string | null; title: string; question: string; note: string | null
  mode: SearchMode; rewrite: boolean; rerank: boolean; pin_doc: boolean; sort_order: number
  doc_id: number | null; doc_name: string | null; available: boolean
}
export interface DemoCardInput { title: string; question: string; note: string; mode: SearchMode; rewrite: boolean; rerank: boolean; doc_pattern: string; pin_doc: boolean; sort_order: number }
export interface DemoCardList { success: boolean; cards: DemoCard[]; ready?: boolean; reason?: string; error?: string }
export interface DemoCardSaved { success: boolean; id?: number; error?: string; errors?: string[] }

/** rank_before = 재정렬 전에 검색이 매긴 순위(재정렬을 켰을 때만) · found_by = 질의 재작성을 켰을 때 어느 질문이 찾았나 */
export interface Chunk { chunk_id?: number; chunk_text: string; source_file: string; page_num: number; similarity: number | null; keyword_score?: number; hybrid_score?: number; rank_before?: number; found_by?: 'both' | 'original' | 'rewritten' }
/** 질의 재작성 — rewritten 이 없으면 실패해서 원래 질문으로 찾은 것(error 에 사유). merged = 원래 질문과 재작성한 질문으로 한 번씩 찾아 순위를 합쳤다 */
export interface RewriteInfo { original: string; rewritten: string | null; elapsed_ms: number; error?: string; merged?: boolean }
/** 재정렬 — 후보 candidates 개 중 LLM 이 고른 번호 picked, 덜 골라 검색 순서로 채운 수 filled. error 면 검색 순서 그대로 */
export interface RerankInfo { candidates: number; picked: number[]; filled: number; elapsed_ms: number; error?: string }
export interface SearchTiming { rewrite_ms?: number; search_ms?: number; rerank_ms?: number; answer_ms?: number }
export interface SearchOptions { provider?: string; rewrite?: boolean; rerank?: boolean; doc_id?: number | null }
export interface SideResult { chunks: Chunk[]; match_count: number; sql_executed: string; elapsed_ms: number }
export interface SearchResponse {
  success: boolean; mode: SearchMode; error?: string
  answer?: string; chunks?: Chunk[]; match_count?: number; sql_executed?: string; elapsed_ms?: number
  vector_weight?: number; keyword_weight?: number; hybrid_fallback?: boolean; hybrid_note?: string
  fusion?: string; scorer?: string; contains_query?: string
  keyword_results?: SideResult; vector_results?: SideResult
  query_used?: string; doc_id?: number | null; rewrite?: RewriteInfo; rerank?: RerankInfo; timing?: SearchTiming
  /** 답이 근거로 적은 조각 번호(1부터, chunks 순서) */
  cited?: number[]
}
export interface EmbeddingInfo { success: boolean; input_text?: string; model?: string; source?: string; dimensions?: number; processing_ms?: number; vector_preview?: string; error?: string }
export interface IndexInfo {
  success: boolean; total_chunks?: number; embedded_chunks?: number; total_documents?: number; embedding_model?: string; embedding_source?: string
  /** 실제 저장된 벡터에서 VECTOR_DIMS 로 잰 값 (2026-09-09). dimensions_measured=false 면 설정값 폴백 */
  vector_dimensions?: number | string; dimensions_measured?: boolean
  distance_metric?: string; index?: { index_name: string; index_type: string; status: string } | null; error?: string
  hnsw_ddl?: string
  /** 인덱스 조회 자체가 실패한 사유 */
  index_error?: string | null
}
export interface VizPoint { chunk_id: number; source_file: string; page_num: number; x: number; y: number; matched: boolean }
export interface VizData { success: boolean; points: VizPoint[]; query_point?: { x: number; y: number; label: string }; total_chunks?: number; error?: string }
export interface DocItem { doc_id: number; filename: string; upload_date: string; status: string; chunks_count: number; embed_dim?: number | null; linked?: DocLinks }
/** 문서에 연결된 것 — 라이브 데모의 내규(DIA_DOC, 삭제 차단) · 패턴이 맞는 시연 카드. null = 확인 실패 */
export interface DocLinks { rules: string[] | null; card_ids: number[] | null }
export interface TableAction { success: boolean; tables?: { table: string; status: string; message?: string }[]; created?: string[]; existing?: string[]; sql_executed?: string; error?: string }
export interface EmbeddingConfig { success: boolean; source: 'database' | 'external'; model: string; external_api_url?: string; external_api_key_set?: boolean; message?: string; error?: string }
export interface OnnxModel { model_name: string; mining_function: string; algorithm: string; creation_date: string }
export interface OnnxTest { success: boolean; model_name: string; sample_text?: string; sql_executed?: string; dimensions?: number; vector_preview?: string; processing_ms?: number; error?: string }
/** prefilter = 전체를 읽어 거른 뒤 인덱스(HNSW SCAN PRE-FILTER) · full_scan = 계획 안에 표 전체 읽기가 있다 */
export interface PlanSide { target_sql: string; plan_text: string; access?: string; uses_index?: boolean; prefilter?: boolean; full_scan?: boolean }
/** 2026-09-08 까지의 SQL(before: WHERE embedding IS NOT NULL) vs 지금(after) — 술어 하나가 HNSW 를 죽였다. after 만 VECTOR INDEX HNSW SCAN */
export interface HybridIndexStatus { success: boolean; exists: boolean; index_name: string; status?: string | null; ctx_status?: string | null; parameters?: string | null; indexed_chunks?: number | null; legacy_text_index: boolean; model: string; create_sql: string; error?: string }
export interface HybridIndexCreate { success: boolean; skipped?: boolean; message?: string; error?: string; elapsed_ms?: number; steps?: { sql: string; note: string; duration_ms?: number }[]; status?: HybridIndexStatus }
export interface HybridInternals {
  success: boolean; exists: boolean; index_name: string; error?: string
  tables?: { name: string; rows: number | null; role: string }[]
  token_total?: number; tokens?: { text: string; count: number }[]
  pieces?: { chunk_id: number; length: number; text: string; dims: number }[]
  sql?: { tables: string; tokens: string; pieces: string }
}
export interface ExplainPlan { success: boolean; before?: PlanSide; after?: PlanSide; target_sql?: string; explain_sql?: string; plan_text?: string; error?: string }
export interface UploadDone { doc_id?: number; filename: string; chunks_count: number; embedded_count?: number; not_embedded_count?: number; pages_count?: number; total_ms: number; warning?: string }
export type Chunker = 'python' | 'db' | 'clause'
export interface UploadProgress { current: number; total: number; percent: number; embedded?: number; failed?: number }
export interface PipelineStep { step: number; label: string; status: 'pending' | 'running' | 'done'; detail?: string; duration_ms?: number; sql?: string; sample?: any }

/** 실패(400 · 409 · 500)도 본문을 돌려준다 — 실행한 SQL · 항목별 상태가 함께 온다 */
const withBody = { validateStatus: (s: number) => (s >= 200 && s < 300) || s === 400 || s === 409 || s === 500 }
export const search = (query: string, mode: SearchMode, top_k: number, o: SearchOptions = {}) =>
  api.post<SearchResponse>('/api/vector/search', { query, mode, top_k, provider: o.provider || '', rewrite: !!o.rewrite, rerank: !!o.rerank, doc_id: o.doc_id ?? null }).then((r) => r.data)
export const getEmbeddingInfo = (text: string) => api.post<EmbeddingInfo>('/api/vector/embedding-info', { text }).then((r) => r.data)
export const getIndexInfo = () => api.get<IndexInfo>('/api/vector/index-info').then((r) => r.data)
export const getVisualization = (query: string, matched_chunk_ids: number[]) => api.post<VizData>('/api/vector/visualize', { query, matched_chunk_ids }).then((r) => r.data)
export const listCards = () => api.get<DemoCardList>('/api/vector/cards').then((r) => r.data)
// 400(검사 실패) · 404 도 본문을 돌려준다 — 화면이 errors[] 를 한 번에 보인다
const cardStatus = { validateStatus: (s: number) => s < 500 }
export const createCard = (body: DemoCardInput) => api.post<DemoCardSaved>('/api/vector/cards', body, cardStatus).then((r) => r.data)
export const updateCard = (id: number, body: DemoCardInput) => api.put<DemoCardSaved>(`/api/vector/cards/${id}`, body, cardStatus).then((r) => r.data)
export const deleteCard = (id: number) => api.delete<DemoCardSaved>(`/api/vector/cards/${id}`, cardStatus).then((r) => r.data)
export const listDocuments = () => api.get<{ success: boolean; documents: DocItem[] }>('/api/vector/documents').then((r) => r.data.documents ?? [])
export const deleteDocument = (doc_id: number) => api.delete<{ success: boolean; error?: string }>(`/api/vector/documents/${doc_id}`).then((r) => r.data)
export const dropTables = () => api.post<TableAction>('/api/vector/drop-tables', undefined, withBody).then((r) => r.data)
export const createTables = () => api.post<TableAction>('/api/vector/create-tables', undefined, withBody).then((r) => r.data)
export const tableDefinition = (table_name: string) => api.post('/api/vector/table-definition', { table_name }, withBody).then((r) => fromColumnsData(r.data) as Rows)
export const tableData = (table_name: string, limit = 50) => api.post('/api/vector/table-data', { table_name, limit }, withBody).then((r) => fromColumnsData(r.data) as Rows)
export const tableIndexes = (table_name: string) => api.post('/api/vector/table-indexes', { table_name }, withBody).then((r) => fromColumnsData(r.data) as Rows)
export const getHybridIndex = () => api.get<HybridIndexStatus>('/api/vector/hybrid-index').then((r) => r.data)
export const createHybridIndex = (force = false) => api.post<HybridIndexCreate>('/api/vector/hybrid-index/create', { force }, { timeout: 600_000 }).then((r) => r.data)
export const getHybridInternals = () => api.get<HybridInternals>('/api/vector/hybrid-index/internals').then((r) => r.data)
export const explainPlan = () => api.post<ExplainPlan>('/api/vector/explain-plan', undefined, withBody).then((r) => r.data)
export const getEmbeddingConfig = () => api.get<EmbeddingConfig>('/api/vector/embedding-config').then((r) => r.data)
export const setEmbeddingConfig = (body: { source?: string; model?: string; reset_model?: boolean }) => api.post<EmbeddingConfig>('/api/vector/embedding-config', body).then((r) => r.data)
export const getOnnxModels = () => api.get<{ success: boolean; models: OnnxModel[] }>('/api/vector/onnx-models').then((r) => r.data.models ?? [])
export const testOnnx = (model_name: string, sample_text: string) => api.post<OnnxTest>('/api/vector/onnx-models/test', { model_name, sample_text }).then((r) => r.data)
export const deleteOnnx = (model_name: string) => api.delete<{ success: boolean; message?: string; error?: string }>(`/api/vector/onnx-models/${encodeURIComponent(model_name)}`).then((r) => r.data)
export const uploadOnnxLocal = (file: File, model_name: string) => {
  const form = new FormData(); form.append('file', file); form.append('model_name', model_name)
  return api.post<{ success: boolean; message?: string; error?: string; size_mb?: number; elapsed_ms?: number }>('/api/vector/onnx-models/upload', form, { timeout: 600_000 }).then((r) => r.data)
}
export const loadOnnxCloud = (location_uri: string, onnx_file_name: string, model_name: string) =>
  api.post<{ success: boolean; message?: string; error?: string; elapsed_ms?: number }>('/api/vector/onnx-models/load-cloud', { location_uri, onnx_file_name, model_name }, { timeout: 600_000 }).then((r) => r.data)

/** ONNX 적재 PL/SQL 참고 (레거시 화면의 상수) */
export const ONNX_LOAD_PLSQL = `DECLARE
  v_model VARCHAR2(200) := 'MODEL_NAME';
  v_file  VARCHAR2(200) := 'model_file.onnx';
  v_uri   VARCHAR2(500) := 'https://...PAR_URL.../o/';
BEGIN
  -- 기존 모델 삭제 (없으면 무시)
  BEGIN DBMS_DATA_MINING.DROP_MODEL(v_model);
  EXCEPTION WHEN OTHERS THEN NULL; END;

  -- Object Storage → DATA_PUMP_DIR
  DBMS_CLOUD.GET_OBJECT(
    credential_name => NULL,
    directory_name  => 'DATA_PUMP_DIR',
    object_uri      => v_uri || v_file
  );

  -- ONNX 모델 DB 적재
  DBMS_VECTOR.LOAD_ONNX_MODEL(
    directory  => 'DATA_PUMP_DIR',
    file_name  => v_file,
    model_name => v_model
  );
END;`

/** 검색 화면의 선택 — 브라우저에 남긴다(주소의 값이 있으면 주소가 이긴다) */
export const SEARCH_PREF_KEY = 'db26ai.vector.search'
export interface SearchPref { mode?: SearchMode; rewrite?: boolean; rerank?: boolean; docId?: number | null }
/** 저장해 둔 글 → 쓸 수 있는 값만. 깨졌거나 모르는 값은 버린다 */
export function parseSearchPref(raw: string | null): SearchPref {
  if (!raw) return {}
  let o: unknown
  try { o = JSON.parse(raw) } catch { return {} }
  if (!o || typeof o !== 'object') return {}
  const r = o as Record<string, unknown>
  const out: SearchPref = {}
  if (SEARCH_MODES.some((m) => m.value === r.mode)) out.mode = r.mode as SearchMode
  if (typeof r.rewrite === 'boolean') out.rewrite = r.rewrite
  if (typeof r.rerank === 'boolean') out.rerank = r.rerank
  if (typeof r.docId === 'number' && Number.isInteger(r.docId)) out.docId = r.docId
  return out
}

/** 여러 문서의 「연결된 것」 합계 — 카드는 여러 문서에 맞아도 한 번. null = 하나라도 확인하지 못함 */
export function linkSummary(docs: DocItem[]): { rules: string[] | null; cards: number | null; linked: boolean; unknown: boolean } {
  let rules: string[] | null = []
  let ids: Set<number> | null = new Set<number>()
  for (const d of docs) {
    if (!d.linked || d.linked.rules === null) rules = null
    else rules?.push(...d.linked.rules)
    if (!d.linked || d.linked.card_ids === null) ids = null
    else for (const id of d.linked.card_ids) ids?.add(id)
  }
  const cards = ids === null ? null : ids.size
  return { rules, cards, linked: !!rules?.length || !!cards, unknown: rules === null || cards === null }
}

/** 삭제를 막는 사유 한 줄 — 서버(delete_blocked)와 같은 기준: 내규 연결 있음 · 확인 실패. 시연 카드만 걸린 것은 막지 않는다 */
export function deleteBlockReason(docs: DocItem[], error: string | null = null): string | null {
  const rules = linkSummary(docs).rules
  if (error || rules === null) return '삭제 불가 — 내규 연결 확인 실패'
  return rules.length ? '삭제 불가 — 라이브 데모 내규와 연결' : null
}

/** 실행계획 한쪽의 한 줄 설명 — 계획에서 읽은 것만(어느 모양이 될지는 옵티마이저가 그때의 통계로 정한다) */
export function planNote(p: PlanSide): string {
  if (p.prefilter) return 'HNSW SCAN PRE-FILTER — 테이블 전체를 읽어 거른 뒤 인덱스'
  if (p.uses_index) return 'VECTOR INDEX 사용'
  if (p.full_scan) return 'TABLE ACCESS FULL — 벡터 인덱스 미사용'
  return '벡터 인덱스 미사용'
}
