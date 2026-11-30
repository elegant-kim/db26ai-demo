import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { errorMessage } from '@/lib/api'
import {
  askEnv, comparePgq, createSampleGraph, dropSampleGraph, expandNode, getAskMeta, getEnvChanges, getEnvMeta, getEnvOverview, getEnvResources,
  getGraphDef, getGraphFull, getGraphSeed, getPgqQueries, impactOf, setupAsk,
  type ActionResult, type AskAnswer, type AskMeta, type AskMode, type AskSetupResult, type EnvChanges, type EnvEdge, type EnvMeta, type EnvNeighbor,
  type EnvNode, type EnvOverview, type EnvResources, type EnvSource, type PgqCompare, type PgqGraphDef, type PgqQueryDef,
} from '@/lib/graph'

const SOURCE_KEY = 'db26ai.graph.source'
const edgeKey = (e: EnvEdge) => `${e.source}|${e.target}|${e.type}`

export interface QueryLog { title: string; sql: string; binds?: Record<string, string>; elapsedMs: number; rows: number }
export interface ImpactState { originId: string; originName: string; hops: number; direction: 'in' | 'out'; ids: Set<string>; hopsById: Record<string, number>; list: EnvNode[] }

/**
 * Property Graph 탭 상태 — 출처(샘플/실제)·가림, 현황·목록 캐시, 그래프 탐색(노드·간선·선택·영향 범위), SQL/PGQ 비교.
 * 탭을 오가도 탐색하던 그래프가 남는다. 출처나 가림을 바꾸면 전부 비우고 다시 읽는다(같은 화면에 두 출처가 섞이면 안 된다).
 */
export const useGraphStore = defineStore('graph', () => {
  // ── 출처·가림 ──
  const meta = ref<EnvMeta | null>(null)
  const source = ref<EnvSource>('sample')
  const maskOverride = ref<Partial<Record<EnvSource, boolean>>>({})
  const lastError = ref<string | null>(null)

  const sourceInfo = computed(() => meta.value?.sources.find((s) => s.id === source.value) ?? null)
  const maskLocked = computed(() => source.value === 'real' && !!meta.value?.mask.locked)
  const mask = computed(() => {
    if (maskLocked.value) return true
    const o = maskOverride.value[source.value]
    return o ?? (source.value === 'real' ? (meta.value?.mask.real_default ?? true) : false)
  })

  let metaInflight: Promise<void> | null = null
  function init(): Promise<void> {
    if (meta.value) return Promise.resolve()
    if (metaInflight) return metaInflight
    metaInflight = getEnvMeta()
      .then((m) => {
        meta.value = m
        let want: EnvSource = m.default_source
        try { const s = localStorage.getItem(SOURCE_KEY); if (s === 'sample' || s === 'real') want = s } catch { /* 저장소를 못 쓰는 환경 — 기본값으로 */ }
        const ok = (id: EnvSource) => m.sources.find((x) => x.id === id)?.available
        source.value = ok(want) ? want : (ok('sample') ? 'sample' : want)
        lastError.value = null
      })
      .catch((e) => { lastError.value = errorMessage(e) })
      .finally(() => { metaInflight = null })
    return metaInflight
  }

  function resetData() {
    overview.value = null; resources.value = null
    nodes.value = {}; edges.value = []; selectedId.value = null; center.value = null; neighbors.value = []; impact.value = null
    queryLog.value = []; seeded.value = false; fullLoaded.value = false; anchorId.value = null
    compareResults.value = {}; graphDef.value = null; manageResult.value = null
    changes.value = null; askMeta.value = null; answers.value = []; askSetup.value = null
  }
  function setSource(s: EnvSource) {
    if (s === source.value || !meta.value?.sources.find((x) => x.id === s)?.available) return
    source.value = s
    try { localStorage.setItem(SOURCE_KEY, s) } catch { /* noop */ }
    resetData()
  }
  function setMask(v: boolean) {
    if (maskLocked.value || v === mask.value) return
    maskOverride.value = { ...maskOverride.value, [source.value]: v }
    resetData()
  }

  // ── 현황 · 목록 ──
  const overview = ref<EnvOverview | null>(null)
  const resources = ref<EnvResources | null>(null)
  const busy = ref<'' | 'status' | 'seed' | 'expand' | 'impact' | 'full' | 'compare' | 'graph' | 'create' | 'drop' | 'history' | 'ask' | 'askmeta' | 'setup'>('')

  async function loadStatus(force = false) {
    await init()
    if (!force && overview.value && resources.value) return
    busy.value = 'status'
    try {
      const [o, r] = await Promise.all([getEnvOverview(source.value, mask.value), getEnvResources(source.value, mask.value)])
      overview.value = o; resources.value = r; lastError.value = null
    } catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }

  /** 프로젝트 키 순서 — 색 배정의 기준. 현황이 있으면 그 순서, 없으면 그래프에 나온 순서 */
  const projectKeys = computed(() => {
    if (overview.value) return overview.value.projects.map((p) => p.project_key)
    return Object.values(nodes.value).filter((n) => n.kind === 'project').map((n) => n.project)
  })

  // ── 그래프 탐색 ──
  const nodes = ref<Record<string, EnvNode>>({})
  const edges = ref<EnvEdge[]>([])
  const selectedId = ref<string | null>(null)
  const center = ref<EnvNode | null>(null)
  const neighbors = ref<EnvNeighbor[]>([])
  const impact = ref<ImpactState | null>(null)
  const queryLog = ref<QueryLog[]>([])
  const seeded = ref(false)
  const fullLoaded = ref(false)                  // 전체를 한 번 읽었나 — 2D 구성도는 전체가 있어야 그린다
  const anchorId = ref<string | null>(null)      // 새 노드가 이 노드 둘레에서 펼쳐진다
  const includeSystem = ref(false)
  const includeCompartment = ref(false)

  const nodeList = computed(() => Object.values(nodes.value))
  const lastQuery = computed(() => queryLog.value[0] ?? null)

  function merge(ns: EnvNode[], es: EnvEdge[]): number {
    const next = { ...nodes.value }
    let added = 0
    for (const n of ns) { if (!next[n.id]) added++; next[n.id] = { ...next[n.id], ...n } }
    nodes.value = next
    const seen = new Set(edges.value.map(edgeKey))
    const fresh = es.filter((e) => !seen.has(edgeKey(e)) && next[e.source] && next[e.target])
    if (fresh.length) edges.value = [...edges.value, ...fresh]
    return added
  }
  function log(title: string, r: { sql_executed: string; binds?: Record<string, string>; elapsed_ms: number }, rows: number) {
    queryLog.value = [{ title, sql: r.sql_executed, binds: r.binds, elapsedMs: r.elapsed_ms, rows }, ...queryLog.value].slice(0, 12)
  }

  async function seed(force = false) {
    await init()
    if (seeded.value && !force) return
    busy.value = 'seed'
    try {
      const r = await getGraphSeed(source.value)
      nodes.value = {}; edges.value = []; selectedId.value = null; center.value = null; neighbors.value = []; impact.value = null; anchorId.value = null
      merge(r.nodes, r.edges)
      seeded.value = true; fullLoaded.value = false
      log('시작 — 프로젝트와 리소스 수', r, r.nodes.length)
      lastError.value = null
    } catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }

  async function expand(id: string) {
    await seed()
    busy.value = 'expand'
    try {
      const r = await expandNode(source.value, id, mask.value, { include_system: includeSystem.value, include_compartment: includeCompartment.value })
      anchorId.value = id
      merge([r.center, ...r.nodes], r.edges)
      selectedId.value = id; center.value = r.center; neighbors.value = r.neighbors ?? []
      const what = r.center.kind === 'project' ? `프로젝트 「${r.center.name}」 의 리소스` : `「${r.center.name}」 의 이웃`
      log(`펼치기 — ${what}`, r, r.center.kind === 'project' ? r.nodes.length : (r.neighbors?.length ?? 0))
      lastError.value = null
    } catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }

  async function showImpact(hops: number, direction: 'in' | 'out') {
    const id = selectedId.value
    if (!id) return
    busy.value = 'impact'
    try {
      const r = await impactOf(source.value, id, mask.value, { hops, direction, include_system: includeSystem.value })
      anchorId.value = id
      merge([...r.origin, ...r.nodes], r.edges)
      const hopsById: Record<string, number> = {}
      for (const n of r.nodes) hopsById[n.id] = n.hops ?? 1
      const ids = new Set<string>([id, ...r.origin.map((n) => n.id), ...r.nodes.map((n) => n.id)])
      impact.value = { originId: id, originName: nodes.value[id]?.name ?? r.center.name, hops: r.hops, direction: r.direction, ids, hopsById, list: r.nodes }
      log(`영향 범위 — 「${impact.value.originName}」 ${direction === 'in' ? '에 기대는 것' : '이 기대는 것'} (${r.hops}단계)`, r, r.nodes.length)
      lastError.value = null
    } catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }
  function clearImpact() { impact.value = null }

  async function full() {
    await seed()
    busy.value = 'full'
    try {
      const r = await getGraphFull(source.value, mask.value, { include_system: includeSystem.value, include_compartment: includeCompartment.value })
      anchorId.value = null
      merge(r.nodes, r.edges)
      fullLoaded.value = true
      log('전체 펼치기 — 모든 리소스와 소속 프로젝트', r, r.nodes.length)
      lastError.value = null
    } catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }

  // ── 변경 이력 ──
  const changes = ref<EnvChanges | null>(null)
  async function loadChanges(force = false) {
    await init()
    if (!force && changes.value) return
    busy.value = 'history'
    try { changes.value = await getEnvChanges(source.value, mask.value); lastError.value = null }
    catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }

  // ── 질문 (Select AI → SQL/PGQ · SQL) ──
  const askMeta = ref<AskMeta | null>(null)
  const askMode = ref<AskMode>('pgq')
  const useHint = ref(true)
  const answers = ref<AskAnswer[]>([])            // 이번 화면에서 물은 것 — 최근 것이 위
  const askSetup = ref<AskSetupResult | null>(null)
  async function loadAsk(force = false) {
    await init()
    if (!force && askMeta.value) return
    busy.value = 'askmeta'
    try { askMeta.value = await getAskMeta(source.value); lastError.value = null }
    catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }
  async function setupAskProfiles(recreate = false) {
    busy.value = 'setup'
    try { askSetup.value = await setupAsk(source.value, recreate); askMeta.value = await getAskMeta(source.value); lastError.value = null }
    catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }
  async function ask(question: string, mode: AskMode = askMode.value) {
    busy.value = 'ask'
    try {
      const a = await askEnv(source.value, mode, question, mask.value, useHint.value)
      answers.value = [{ ...a, at: Date.now() }, ...answers.value].slice(0, 12)
      lastError.value = null
    } catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }

  // ── SQL/PGQ ──
  const compareQueries = ref<PgqQueryDef[]>([])
  const compareIndex = ref(0)
  const compareResults = ref<Record<number, PgqCompare>>({})
  const graphDef = ref<PgqGraphDef | null>(null)
  const manageResult = ref<ActionResult | null>(null)
  const currentCompare = computed(() => compareResults.value[compareIndex.value] ?? null)

  let pgqInflight: Promise<void> | null = null
  function loadPgq(force = false): Promise<void> {
    if (!force && compareQueries.value.length && graphDef.value) return Promise.resolve()
    if (pgqInflight) return pgqInflight
    pgqInflight = init()
      .then(async () => {
        const [qs, def] = await Promise.all([compareQueries.value.length ? compareQueries.value : getPgqQueries(), getGraphDef(source.value)])
        compareQueries.value = qs; graphDef.value = def; lastError.value = null
      })
      .catch((e) => { lastError.value = errorMessage(e) })
      .finally(() => { pgqInflight = null })
    return pgqInflight
  }
  async function compare(index = compareIndex.value) {
    busy.value = 'compare'
    try { compareResults.value = { ...compareResults.value, [index]: await comparePgq(source.value, index, mask.value) }; lastError.value = null }
    catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }
  async function manageGraph(action: 'create' | 'drop') {
    busy.value = action
    try {
      manageResult.value = await (action === 'create' ? createSampleGraph() : dropSampleGraph())
      compareResults.value = {}; seeded.value = false
      graphDef.value = await getGraphDef(source.value)
    } catch (e) { manageResult.value = { success: false, error: errorMessage(e) } } finally { busy.value = '' }
  }

  return {
    meta, source, sourceInfo, mask, maskLocked, lastError, busy, init, setSource, setMask,
    overview, resources, loadStatus, projectKeys,
    nodes, nodeList, edges, selectedId, center, neighbors, impact, queryLog, lastQuery, seeded, fullLoaded, anchorId, includeSystem, includeCompartment,
    seed, expand, showImpact, clearImpact, full,
    compareQueries, compareIndex, compareResults, currentCompare, graphDef, manageResult, loadPgq, compare, manageGraph,
    changes, loadChanges, askMeta, askMode, useHint, answers, askSetup, loadAsk, setupAskProfiles, ask,
  }
})
