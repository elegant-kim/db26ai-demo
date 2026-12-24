import { defineStore } from 'pinia'
import { getHybridIndex, createHybridIndex, getHybridInternals, ENV_EMBED_SAMPLE, type HybridIndexStatus, type HybridIndexCreate, type HybridInternals } from '@/lib/vector'
import { computed, ref, watch } from 'vue'
import { errorMessage } from '@/lib/api'
import { fmtMs } from '@/lib/format'
import { postSse } from '@/composables/useSse'
import {
  loadingSteps, parseSearchPref, SEARCH_PREF_KEY, createCard, createTables, deleteCard, deleteDocument, deleteOnnx, dropTables, explainPlan, getEmbeddingConfig, getEmbeddingInfo, getIndexInfo,
  getOnnxModels, getVisualization, listCards, listDocuments, loadOnnxCloud, search, setEmbeddingConfig, tableData, tableDefinition, tableIndexes,
  testOnnx, updateCard, uploadOnnxLocal,
  type Chunk, type Chunker, type DemoCard, type DemoCardInput, type DocItem, type EmbeddingInfo, type ExplainPlan, type IndexInfo, type OnnxModel, type OnnxTest, type PipelineStep,
  type RerankInfo, type RewriteInfo, type SearchMode, type SearchTiming, type SideResult, type TableAction, type UploadDone, type UploadProgress, type VizData,
} from '@/lib/vector'
import type { Rows } from '@/lib/normalize'
import type { ChatMessage } from '@/lib/types/chat'
import { useSystemStore } from './system'

export interface VectorMessage extends ChatMessage {
  id: number
  timestamp: string
  mode?: SearchMode
  query?: string
  loadingText?: string
  answer?: string | null
  chunks?: Chunk[] | null
  sql?: string | null
  errorText?: string | null
  elapsedMs?: number | null
  vectorWeight?: number | null
  keywordWeight?: number | null
  hybridNote?: string | null
  fusion?: string | null
  scorer?: string | null
  containsQuery?: string | null
  rewrite?: RewriteInfo | null
  rerank?: RerankInfo | null
  timing?: SearchTiming | null
  docId?: number | null
  docName?: string | null
  /** 답이 근거로 적은 조각 번호(1부터) */
  cited?: number[] | null
  /** 시연 카드로 돌린 검색이면 그 카드의 「보여 줄 것」 · 볼 곳 */
  card?: { title: string; note: string | null } | null
  keywordResults?: SideResult | null
  vectorResults?: SideResult | null
  embeddingInfo?: EmbeddingInfo | null
  indexInfo?: IndexInfo | null
  keywordCompare?: SideResult | null
  viz?: VizData | null
  extraBusy?: '' | 'embedding' | 'index' | 'keyword' | 'viz'
}
export interface VectorSession { id: number; label: string; source: string; model: string; timestamp: string; messages: VectorMessage[] }
export type Extra = 'embedding' | 'index' | 'keyword' | 'viz'

/** 늦게 온 응답이 새 상태를 덮지 않게 — 조회마다 번호를 받고, 응답이 왔을 때 최신 번호인지 본다 */
function latest() { let n = 0; return () => { const mine = ++n; return () => mine === n } }

const now = () => new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })
const PIPELINE: PipelineStep[] = [
  { step: 1, label: '문서 등록', status: 'pending' }, { step: 2, label: '텍스트 추출 (앱 · pdfplumber)', status: 'pending' }, { step: 3, label: '청크 분할', status: 'pending' },
  { step: 4, label: '임베딩 & 저장', status: 'pending' }, { step: 5, label: '인덱싱', status: 'pending' },
]

/**
 * Vector 탭 — 이 앱에서 상태가 가장 얽힌 곳(설계서 R2). 화면은 스토어만 보고, 스토어는 네 덩어리다:
 * 임베딩 설정(소스·모델·ONNX·인덱스) → 문서/업로드(SSE 파이프라인) → 검색(세션·메시지) → Vector Store 점검.
 * 임베딩 소스를 바꾸면 검색 스레드를 세션으로 저장하고 비운다(레거시 계승) — 차원이 달라진 결과를 섞지 않기 위해.
 */
export const useVectorStore = defineStore('vector', () => {
  const system = useSystemStore()
  let seq = 0

  // ── 임베딩 설정 ──
  const source = ref<'database' | 'external'>('database')
  const model = ref('')
  const apiUrl = ref('')
  const apiKeySet = ref(false)
  const onnxModels = ref<OnnxModel[]>([])
  const indexInfo = ref<IndexInfo | null>(null)
  const configLoaded = ref(false)
  const configError = ref<string | null>(null)
  /** 인덱스 · ONNX 모델 조회 실패 — 설정 조회와 따로 적는다 */
  const indexError = ref<string | null>(null)
  let configInflight: Promise<void> | null = null
  const configTurn = latest()

  function loadConfig(force = false): Promise<void> {
    if (configLoaded.value && !force) return Promise.resolve()
    if (configInflight && !force) return configInflight
    const fresh = configTurn()
    const run = (async () => {
      const failed: string[] = []
      const part = <T,>(label: string, p: Promise<T>, fallback: T) => p.catch((e) => { failed.push(`${label} 조회 실패 — ${errorMessage(e)}`); return fallback })
      try {
        const [c, m, ii] = await Promise.all([getEmbeddingConfig(), part('ONNX 모델', getOnnxModels(), [] as OnnxModel[]), part('벡터 인덱스', getIndexInfo(), null)])
        if (!fresh()) return
        if (ii?.index_error) failed.push(`벡터 인덱스 조회 실패 — ${ii.index_error}`)
        source.value = c.source; model.value = c.model; apiUrl.value = c.external_api_url ?? ''; apiKeySet.value = !!c.external_api_key_set
        onnxModels.value = m; indexInfo.value = ii; configLoaded.value = true; configError.value = null; indexError.value = failed.join('\n') || null
      } catch (e) { if (fresh()) configError.value = errorMessage(e) } finally { if (fresh()) configInflight = null }
    })()
    configInflight = run
    return run
  }
  /** 인덱스가 다른 모델(차원)로 만들어져 있으면 업로드 시 ORA-51932 — 화면에 경고(개발노하우 3.2, 열린 과제 1) */
  const dimensionWarning = computed(() => {
    const ii = indexInfo.value
    if (!ii || !(Number(ii.embedded_chunks) > 0) || !ii.embedding_model || !model.value) return null
    if (ii.embedding_model === model.value && (source.value === 'database') === (ii.embedding_source === 'database')) return null
    return `임베딩 ${ii.embedded_chunks}건: ${ii.embedding_model}(${ii.vector_dimensions}차원) · 현재 설정: ${source.value === 'database' ? 'ONNX' : 'API'} · ${model.value}. ` +
      '차원이 다르면 ORA-51932 — Vector Store 초기화 후 다시 업로드'
  })

  async function applySource(next: 'database' | 'external') {
    const r = await setEmbeddingConfig({ source: next, reset_model: true })
    if (!r.success) throw new Error(r.error || '설정 변경 실패')
    saveSession(); messages.value = []; activeSession.value = -1
    source.value = r.source; model.value = r.model
    system.toast(r.message || '임베딩 소스 변경', 'success')
    await Promise.all([loadConfig(true), loadDocs()])
  }
  async function applyModel(name: string) {
    const r = await setEmbeddingConfig({ model: name })
    if (!r.success) { system.toast(r.error || '모델 변경 실패', 'error'); return }
    model.value = r.model; system.toast(r.message || `모델 → ${name}`, 'success')
    await loadConfig(true)
  }

  // ── 문서 · 업로드 ──
  const docs = ref<DocItem[]>([])
  const docsLoaded = ref(false)
  const docsError = ref<string | null>(null)
  const docsTurn = latest()
  // 문서가 바뀌면 카드도 다시 읽는다 — 카드는 올라와 있는 문서에 맞을 때만 보인다
  async function loadDocs() {
    const fresh = docsTurn()
    try {
      const list = await listDocuments()
      if (!fresh()) return
      docs.value = list; docsLoaded.value = true; docsError.value = null
      if (docId.value !== null && !list.some((d) => d.doc_id === docId.value)) docId.value = null
      if (cardsLoaded.value) void loadCards()
    } catch (e) { if (fresh()) docsError.value = errorMessage(e) }
  }
  /** 문서 삭제의 실패 — 연결된 문서의 409 사유. 목록 조회 오류와 따로 둔다 */
  const deleteError = ref<string | null>(null)
  async function removeDoc(id: number) {
    deleteError.value = null
    try { const r = await deleteDocument(id); if (r.success) { system.toast('문서를 삭제했습니다.', 'success'); await Promise.all([loadDocs(), loadConfig(true)]) } else deleteError.value = r.error || '삭제 실패' }
    catch (e) { deleteError.value = errorMessage(e); void loadDocs() }
  }

  const uploading = ref(false)
  const pipeline = ref<PipelineStep[]>([])
  const progress = ref<UploadProgress | null>(null)
  /** 청킹을 누가 하나 — 기본은 앱(Python), 고르면 DB 의 UTL_TO_CHUNKS */
  const chunker = ref<Chunker>('python')
  const uploadResult = ref<UploadDone | null>(null)
  const uploadError = ref<string | null>(null)
  const uploadElapsedSec = ref(0)
  const currentStep = computed(() => {
    const running = pipeline.value.find((p) => p.status === 'running')
    if (running) return running.step
    return pipeline.value.filter((p) => p.status === 'done').length + 1
  })
  const ringPercent = computed(() => {
    if (!pipeline.value.length) return 0
    const done = pipeline.value.filter((p) => p.status === 'done').length
    const running = pipeline.value.find((p) => p.status === 'running')
    const extra = running ? (running.step === 4 && progress.value ? (progress.value.percent || 0) / 100 : 0.5) : 0
    return Math.round(((done + extra) / pipeline.value.length) * 100)
  })
  async function upload(file: File) {
    if (!/\.pdf$/i.test(file.name)) { uploadError.value = 'PDF 파일만 업로드할 수 있습니다.'; return }
    if (file.size > 10 * 1024 * 1024) { uploadError.value = '파일 크기가 10MB 를 초과합니다.'; return }
    uploading.value = true; uploadError.value = null; uploadResult.value = null; progress.value = null; uploadElapsedSec.value = 0
    let ended = false   // done 또는 error 를 받았는가
    pipeline.value = PIPELINE.map((p) => ({ ...p }))
    const t0 = Date.now()
    const timer = window.setInterval(() => { uploadElapsedSec.value = Math.round((Date.now() - t0) / 1000) }, 1000)
    const form = new FormData(); form.append('file', file); form.append('chunker', chunker.value)
    try {
      await postSse('/api/vector/upload', form, (type, data) => {
        if (type === 'step') {
          const s = pipeline.value.find((p) => p.step === data.step)
          if (s) { s.status = data.status; if (data.detail) s.detail = data.detail; if (data.duration_ms) s.duration_ms = data.duration_ms; if (data.sql) s.sql = data.sql; if (data.sample !== undefined) s.sample = data.sample }
        } else if (type === 'progress') progress.value = data
        else if (type === 'done') { ended = true; pipeline.value.forEach((p) => { p.status = 'done' }); uploadResult.value = data; system.toast(`업로드 완료 — ${data.filename} · 청크 ${data.chunks_count}건 · ${fmtMs(data.total_ms)}`, data.warning ? 'warn' : 'success') }
        else if (type === 'error') { ended = true; uploadError.value = data.message || '처리 실패' }
      })
      if (!ended) uploadError.value = '업로드 결과를 받기 전에 연결이 끊겼습니다 — 문서 목록에서 상태 확인'
    } catch (e) { uploadError.value = errorMessage(e) }
    finally { window.clearInterval(timer); uploading.value = false; await Promise.all([loadDocs(), loadConfig(true)]) }
  }

  // ── Vector Store 점검 ──
  const tableAction = ref<TableAction | null>(null)
  const tableBusy = ref<'' | 'create' | 'drop'>('')
  async function manageTables(kind: 'create' | 'drop'): Promise<boolean> {
    tableBusy.value = kind; tableAction.value = null
    try {
      const r = await (kind === 'create' ? createTables() : dropTables())
      tableAction.value = r
      if (r.success) system.toast(kind === 'drop' ? '테이블을 삭제했습니다.' : (r.created?.length ? `테이블 생성: ${r.created.join(', ')}` : '기존 테이블에 연결했습니다.'), 'success')
      else system.toast(r.error || '실패', 'error')
      await Promise.all([loadDocs(), loadConfig(true)])
      return r.success
    } catch (e) { tableAction.value = { success: false, error: errorMessage(e) }; return false } finally { tableBusy.value = '' }
  }
  /** 임베딩 소스 전환 뒤의 초기화 = drop + create (레거시 흐름) */
  async function resetStore() {
    if (!(await manageTables('drop'))) return   // 삭제가 실패하면 여기서 멈춘다 — 생성의 결과가 오류를 덮지 않게
    await manageTables('create'); saveSession(); messages.value = []; activeSession.value = -1
  }

  const inspectTarget = ref<'DOC_CHUNKS' | 'DOCUMENTS'>('DOC_CHUNKS')
  const inspect = ref<Record<'def' | 'data' | 'idx', Rows | null>>({ def: null, data: null, idx: null })
  const inspectBusy = ref<'' | 'def' | 'data' | 'idx'>('')
  const inspectTurn = latest()
  // 대상 테이블을 바꾸면 앞 테이블의 결과를 지운다 — 새 이름표 아래 옛 결과가 남지 않게
  watch(inspectTarget, () => { inspectTurn(); inspect.value = { def: null, data: null, idx: null }; inspectBusy.value = '' })
  async function runInspect(kind: 'def' | 'data' | 'idx') {
    const fresh = inspectTurn()
    const target = inspectTarget.value
    inspectBusy.value = kind
    let out: Rows
    try { out = await (kind === 'def' ? tableDefinition(target) : kind === 'data' ? tableData(target, 50) : tableIndexes(target)) }
    catch (e) { out = { columns: [], rows: [], error: errorMessage(e) } }
    if (!fresh()) return
    inspect.value[kind] = out; inspectBusy.value = ''
  }
  const plan = ref<ExplainPlan | null>(null)
  const planBusy = ref(false)
  // ── Hybrid Vector Index (26ai) ──
  const hvi = ref<HybridIndexStatus | null>(null)
  const hviBusy = ref<'' | 'load' | 'create'>('')
  const hviResult = ref<HybridIndexCreate | null>(null)
  const hviError = ref<string | null>(null)
  const hviTurn = latest()
  async function loadHvi() {
    if (hviBusy.value === 'create') return
    const fresh = hviTurn()
    hviBusy.value = 'load'
    try { const r = await getHybridIndex(); if (fresh()) { hvi.value = r; hviError.value = null } }
    catch (e) { if (fresh()) { hvi.value = null; hviError.value = errorMessage(e) } }
    finally { if (fresh()) hviBusy.value = '' }
  }
  /** 청크 수 × ~200ms — 180청크 실측 57초. 옛 CONTEXT 인덱스는 같은 컬럼이라 지워진다(ORA-29880). */
  async function createHvi(force = false) {
    hviTurn(); hviBusy.value = 'create'; hviResult.value = null
    try {
      const r = await createHybridIndex(force); hviResult.value = r
      if (r.success) { system.toast(r.skipped ? '이미 있습니다.' : `Hybrid Vector Index 생성 (${((r.elapsed_ms || 0) / 1000).toFixed(1)}초)`, 'success'); if (r.status) hvi.value = { ...r.status, success: true } }
      else system.toast(r.error || '생성 실패', 'error')
    } catch (e) { hviResult.value = { success: false, error: errorMessage(e) }; system.toast(errorMessage(e), 'error') }
    finally { hviBusy.value = '' }
  }

  // 「내부」 — 하이브리드 인덱스 안 들여다보기 (P4)
  const hviInternals = ref<HybridInternals | null>(null)
  const hviInternalsBusy = ref(false)
  async function loadHviInternals() { hviInternalsBusy.value = true; try { hviInternals.value = await getHybridInternals() } catch (e) { hviInternals.value = { success: false, exists: false, index_name: '', error: errorMessage(e) } } finally { hviInternalsBusy.value = false } }

  async function loadPlan() { planBusy.value = true; try { plan.value = await explainPlan() } catch (e) { plan.value = { success: false, error: errorMessage(e) } } finally { planBusy.value = false } }

  // ── 검색 (RAG) ──
  // 검색 방식 · 스위치 · 고른 문서는 브라우저에 남긴다. 주소(딥링크)의 값은 화면이 이 위에 덮는다
  function readPref() {
    try { return parseSearchPref(localStorage.getItem(SEARCH_PREF_KEY)) }
    catch (e) { console.warn('[vector] 검색 설정을 읽지 못함', e); return {} }
  }
  const pref = readPref()
  const mode = ref<SearchMode>(pref.mode ?? 'vector')
  const topK = ref(5)
  const provider = ref('')
  /** 질의 재작성 · 재정렬 — LLM 을 한 번씩 더 부른다(약 2초 · 약 3.5초). 기본은 끔 — 끈 결과와 켠 결과를 비교해 보인다 */
  const rewrite = ref(pref.rewrite ?? false)
  const rerank = ref(pref.rerank ?? false)
  /** 문서 고르기 — null = 전체 문서 */
  const docId = ref<number | null>(pref.docId ?? null)
  watch([mode, rewrite, rerank, docId], () => {
    try { localStorage.setItem(SEARCH_PREF_KEY, JSON.stringify({ mode: mode.value, rewrite: rewrite.value, rerank: rerank.value, docId: docId.value })) }
    catch (e) { console.warn('[vector] 검색 설정을 저장하지 못함', e) }
  })
  const input = ref('')
  const searching = ref(false)
  const messages = ref<VectorMessage[]>([])
  const sessions = ref<VectorSession[]>([])
  const activeSession = ref(-1)
  const visibleMessages = computed(() => (activeSession.value === -1 ? messages.value : sessions.value[activeSession.value]?.messages ?? []))
  const sourceLabel = computed(() => (source.value === 'database' ? 'ONNX' : 'API'))

  function push(m: Omit<VectorMessage, 'id' | 'timestamp'>): VectorMessage {
    messages.value.push({ id: ++seq, timestamp: now(), ...m })
    return messages.value[messages.value.length - 1]
  }
  async function send(text: string, card: DemoCard | null = null) {
    const q = text.trim()
    if (!q || searching.value) return
    if (activeSession.value !== -1) activeSession.value = -1
    const m = mode.value
    // 지운 문서가 골라져 있으면 전체로. 비교 모드는 재정렬을 하지 않는다(답변이 없다)
    if (docsLoaded.value && docId.value !== null && !docs.value.some((d) => d.doc_id === docId.value)) docId.value = null
    // 칸을 비우거나 범위를 벗어난 값이면 1~20 안으로
    topK.value = Math.min(20, Math.max(1, Math.round(Number(topK.value)) || 5))
    const opts = { provider: provider.value, rewrite: rewrite.value, rerank: rerank.value && m !== 'compare', doc_id: docId.value }
    const steps = loadingSteps(opts.rewrite, opts.rerank)
    push({ role: 'user', content: q })
    input.value = ''
    const msg = push({ role: 'assistant', content: '', mode: m, query: q, loading: true, loadingText: steps[0], extraBusy: '', docId: docId.value, card: card ? { title: card.title, note: card.note } : null,
      docName: docId.value === null ? null : docs.value.find((d) => d.doc_id === docId.value)?.filename ?? null })
    searching.value = true
    let i = 0
    // 단계 문구는 어림이다(서버가 단계를 알려 주지 않는다) — 끝 단계에서 멈춘다, 되돌아가지 않는다
    const timer = window.setInterval(() => { i = Math.min(i + 1, steps.length - 1); msg.loadingText = steps[i] }, 1800)
    try {
      const r = await search(q, m, topK.value, opts)
      msg.rewrite = r.rewrite ?? null; msg.rerank = r.rerank ?? null; msg.timing = r.timing ?? null
      if (!r.success) { msg.errorText = r.error || '검색에 실패했습니다.' }
      else if (m === 'compare') { msg.keywordResults = r.keyword_results ?? null; msg.vectorResults = r.vector_results ?? null; msg.elapsedMs = r.elapsed_ms ?? null }
      else {
        msg.answer = r.answer ?? null; msg.chunks = r.chunks ?? []; msg.cited = r.cited ?? []; msg.sql = r.sql_executed ?? null; msg.elapsedMs = r.elapsed_ms ?? null
        if (m === 'hybrid') { msg.vectorWeight = r.vector_weight ?? null; msg.keywordWeight = r.keyword_weight ?? null; msg.hybridNote = r.hybrid_fallback ? (r.hybrid_note || '') : null }
        if (m === 'hvi') { msg.fusion = r.fusion ?? null; msg.scorer = r.scorer ?? null; msg.containsQuery = r.contains_query ?? null }
      }
    } catch (e) { msg.errorText = errorMessage(e) }
    finally { window.clearInterval(timer); msg.loading = false; searching.value = false }
  }
  async function toggleExtra(msg: VectorMessage, kind: Extra) {
    if (msg.extraBusy) return
    const key = ({ embedding: 'embeddingInfo', index: 'indexInfo', keyword: 'keywordCompare', viz: 'viz' } as const)[kind]
    if (msg[key]) { (msg as any)[key] = null; return }
    msg.extraBusy = kind
    // 재작성한 질문으로 찾았으면 임베딩 · 비교 · 시각화도 그 문장으로 — 실제로 검색한 것을 보여 준다
    const used = msg.rewrite?.rewritten || msg.query || ''
    try {
      if (kind === 'embedding') msg.embeddingInfo = await getEmbeddingInfo(used)
      else if (kind === 'index') msg.indexInfo = await getIndexInfo()
      else if (kind === 'keyword') { const r = await search(used, 'keyword', topK.value, { doc_id: msg.docId ?? null }); msg.keywordCompare = r.success ? { chunks: r.chunks ?? [], match_count: r.match_count ?? 0, sql_executed: r.sql_executed ?? '', elapsed_ms: r.elapsed_ms ?? 0 } : null; if (!r.success) system.toast(r.error || '키워드 검색 실패', 'error') }
      else { const ids = (msg.chunks ?? []).map((c) => c.chunk_id).filter((x): x is number => typeof x === 'number'); const r = await getVisualization(used, ids); if (r.success) msg.viz = r; else system.toast(r.error || '시각화 실패', 'error') }
    } catch (e) { system.toast(errorMessage(e), 'error') } finally { msg.extraBusy = '' }
  }
  // ── 시연 카드 ── 문서에 딸린 예시 질문. 누르면 그 카드의 설정(방식 · 스위치 · 문서)으로 맞추고 돌린다
  const cards = ref<DemoCard[]>([])
  const cardsLoaded = ref(false)
  const cardsNote = ref<string | null>(null)
  const cardBusy = ref(false)
  const cardsTurn = latest()
  async function loadCards() {
    const fresh = cardsTurn()
    try {
      const r = await listCards()
      if (!fresh()) return
      cards.value = r.cards ?? []; cardsNote.value = r.ready === false ? (r.reason ?? null) : null; cardsLoaded.value = true
    } catch (e) { if (fresh()) { cardsNote.value = errorMessage(e); cardsLoaded.value = true } }
  }
  /** 카드의 설정을 화면에 맞춘다 — 문서를 고정하지 않는 카드는 전체 문서로 되돌린다(같은 카드는 늘 같은 조건으로 돈다) */
  function applyCard(c: DemoCard) {
    mode.value = c.mode; rewrite.value = c.rewrite; rerank.value = c.rerank && c.mode !== 'compare'
    docId.value = c.pin_doc && c.doc_id !== null ? c.doc_id : null
  }
  /** run = 바로 돌린다 / 아니면 질문만 입력줄에 넣는다(고쳐서 묻고 싶을 때) */
  async function useCard(c: DemoCard, run = true) {
    if (searching.value) return
    applyCard(c)
    if (run) await send(c.question, c); else input.value = c.question
  }
  /** 돌려주는 것 = 오류 목록(빈 목록이면 저장됨) */
  async function saveCard(body: DemoCardInput, id?: number): Promise<string[]> {
    cardBusy.value = true
    try {
      const r = id ? await updateCard(id, body) : await createCard(body)
      if (!r.success) return r.errors?.length ? r.errors : [r.error || '저장하지 못했습니다.']
      system.toast(id ? '카드를 저장했습니다.' : '카드를 추가했습니다.', 'success'); await loadCards(); return []
    } catch (e) { return [errorMessage(e)] } finally { cardBusy.value = false }
  }
  async function removeCard(id: number): Promise<boolean> {
    cardBusy.value = true
    try { const r = await deleteCard(id); if (!r.success) { system.toast(r.error || '삭제하지 못했습니다.', 'error'); return false }
      system.toast('카드를 삭제했습니다.', 'success'); await loadCards(); return true }
    catch (e) { system.toast(errorMessage(e), 'error'); return false } finally { cardBusy.value = false }
  }

  function saveSession() {
    if (!messages.value.length) return
    sessions.value.push({ id: ++seq, label: `${sourceLabel.value}/${model.value}`, source: source.value, model: model.value, timestamp: now(), messages: [...messages.value] })
  }
  function switchSession(i: number) { activeSession.value = i >= 0 && i < sessions.value.length ? i : -1 }
  function removeSession(i: number) { sessions.value.splice(i, 1); if (activeSession.value >= sessions.value.length) activeSession.value = -1 }
  function clearCurrent() { messages.value = [] }

  // ── ONNX 모델 ──
  const onnxTest = ref<OnnxTest | null>(null)
  const onnxBusy = ref<'' | 'test' | 'delete' | 'upload' | 'cloud' | 'refresh'>('')
  const onnxLocalResult = ref<{ success: boolean; message?: string; error?: string; size_mb?: number; elapsed_ms?: number } | null>(null)
  const onnxCloudResult = ref<{ success: boolean; message?: string; error?: string; elapsed_ms?: number } | null>(null)
  async function refreshOnnx() { onnxBusy.value = 'refresh'; try { onnxModels.value = await getOnnxModels(); system.toast(`ONNX 모델 ${onnxModels.value.length}건`, 'success') } catch (e) { system.toast(errorMessage(e), 'error') } finally { onnxBusy.value = '' } }
  // 환경 탭 「이 문장을 벡터로」 — NL2SQL 의 실제 호출 테스트와 대칭. 텍스트가 DB 안에서 숫자 768개가 되는 것을 그 자리에서 보인다
  const envEmbedText = ref(ENV_EMBED_SAMPLE)
  const envEmbed = ref<OnnxTest | null>(null)
  const envEmbedBusy = ref(false)
  async function testEmbed() {
    if (envEmbedBusy.value || !model.value) return
    envEmbedBusy.value = true; envEmbed.value = null
    try { envEmbed.value = await testOnnx(model.value, envEmbedText.value.trim() || ENV_EMBED_SAMPLE) }
    catch (e) { envEmbed.value = { success: false, model_name: model.value, error: errorMessage(e) } }
    finally { envEmbedBusy.value = false }
  }
  async function testModel(name: string) { onnxBusy.value = 'test'; onnxTest.value = null; try { onnxTest.value = await testOnnx(name, '한국어 임베딩 모델 테스트 문장입니다.') } catch (e) { onnxTest.value = { success: false, model_name: name, error: errorMessage(e) } } finally { onnxBusy.value = '' } }
  async function deleteModel(name: string) { onnxBusy.value = 'delete'; try { const r = await deleteOnnx(name); if (r.success) { system.toast(r.message || '삭제했습니다.', 'success'); await loadConfig(true) } else system.toast(r.error || '삭제 실패', 'error') } catch (e) { system.toast(errorMessage(e), 'error') } finally { onnxBusy.value = '' } }
  async function uploadLocal(file: File, name: string) {
    onnxBusy.value = 'upload'; onnxLocalResult.value = null
    const modelName = name.trim() || file.name.replace(/\.onnx$/i, '').replace(/[^a-zA-Z0-9_]/g, '_').toUpperCase()
    try { const r = await uploadOnnxLocal(file, modelName); onnxLocalResult.value = r; if (r.success) { system.toast(r.message || '적재 완료', 'success'); await loadConfig(true) } }
    catch (e: any) { onnxLocalResult.value = { success: false, error: e?.code === 'ECONNABORTED' ? '적재 시간이 초과되었습니다 (10분).' : errorMessage(e) } } finally { onnxBusy.value = '' }
  }
  async function loadCloud(uri: string, file: string, name: string) {
    onnxBusy.value = 'cloud'; onnxCloudResult.value = null
    try { const r = await loadOnnxCloud(uri.trim(), file.trim(), name.trim()); onnxCloudResult.value = r; if (r.success) { system.toast(r.message || '적재 완료', 'success'); await loadConfig(true) } }
    catch (e: any) { onnxCloudResult.value = { success: false, error: e?.code === 'ECONNABORTED' ? '적재 시간이 초과되었습니다 (10분).' : errorMessage(e) } } finally { onnxBusy.value = '' }
  }

  return {
    source, model, apiUrl, apiKeySet, onnxModels, indexInfo, configLoaded, configError, indexError, loadConfig, dimensionWarning, applySource, applyModel,
    docs, docsLoaded, docsError, deleteError, loadDocs, removeDoc, uploading, pipeline, progress, chunker, uploadResult, uploadError, uploadElapsedSec, currentStep, ringPercent, upload,
    tableAction, tableBusy, manageTables, resetStore, inspectTarget, inspect, inspectBusy, runInspect, plan, planBusy, loadPlan,
    mode, topK, provider, rewrite, rerank, docId, input, searching, messages, sessions, activeSession, visibleMessages, sourceLabel, send, toggleExtra,
    cards, cardsLoaded, cardsNote, cardBusy, loadCards, useCard, saveCard, removeCard, saveSession, switchSession, removeSession, clearCurrent,
    onnxTest, onnxBusy, onnxLocalResult, onnxCloudResult, refreshOnnx, testModel, deleteModel, uploadLocal, loadCloud,
    hvi, hviBusy, hviError, hviResult, loadHvi, createHvi,
    envEmbedText, envEmbed, envEmbedBusy, testEmbed,
    hviInternals, hviInternalsBusy, loadHviInternals,
  }
})
