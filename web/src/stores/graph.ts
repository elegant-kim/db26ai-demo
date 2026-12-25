import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { errorMessage } from '@/lib/api'
import { createEnvSource } from '@/lib/envSource'
import {
  comparePgq, createSampleGraph, dropSampleGraph, expandNode, getEnvOverview, getGraphDef, getGraphFull, getGraphSeed, getPgqQueries, impactOf,
  type ActionResult, type EnvEdge, type EnvNeighbor, type EnvNode, type PgqCompare, type PgqGraphDef, type PgqQueryDef,
  type PgqCustom,
} from '@/lib/graph'

const CUSTOM_KEY = 'db26ai.graph.pgq.custom'
function loadCustom(): PgqCustom {
  try {
    const v = JSON.parse(localStorage.getItem(CUSTOM_KEY) ?? '{}') as Partial<PgqCustom>
    return { sql: typeof v.sql === 'string' ? v.sql : '', pgq: typeof v.pgq === 'string' ? v.pgq : '' }
  } catch { return { sql: '', pgq: '' } }
}

const edgeKey = (e: EnvEdge) => `${e.source}|${e.target}|${e.type}`

export interface QueryLog { title: string; sql: string; binds?: Record<string, string>; elapsedMs: number; rows: number }
export interface ImpactState { originId: string; originName: string; hops: number; direction: 'in' | 'out'; ids: Set<string>; hopsById: Record<string, number>; list: EnvNode[] }

/**
 * Property Graph 탭 상태 — 출처(샘플/실제)·가림, 그래프 탐색(노드·간선·선택·영향 범위), SQL/PGQ 비교.
 * 현황·리소스·변경 이력은 2026-11-30 부터 생산성 › OCI 환경 모니터링(stores/ocimon.ts)이 갖는다. 질문은 컴포넌트(EnvAsk)가 상태를 갖는다.
 * 탭을 오가도 탐색하던 그래프가 남는다. 출처를 바꾸면 전부 비우고 다시 읽는다(같은 화면에 두 출처가 섞이면 안 된다).
 */
export const useGraphStore = defineStore('graph', () => {
  // ── 출처·가림 (기본 샘플 — 고객 시연) ──
  // Graph 메뉴는 샘플 환경만 보인다(2026-12-25) — 옛 화면이 기억해 둔 선택이 real 이어도 열리지 않게 지운다.
  // 실제 환경은 생산성 › OCI 환경 모니터링의 [그래프] 로 넘어온 주소에서만 잠깐 열리고, 그때는 언제나 가린다.
  try { localStorage.removeItem('db26ai.graph.source') } catch { /* 저장소를 못 쓰는 환경 */ }
  const env = createEnvSource('db26ai.graph.source', 'sample', resetData)
  const { meta, source, sourceInfo, lastError, init, setSource } = env
  const mask = computed(() => source.value === 'real' || env.mask.value)
  /** 넘어온 실제 환경을 닫고 샘플로 */
  const toSample = () => { if (source.value !== 'sample') setSource('sample', false) }

  // 출처 · 가림을 바꿀 때마다 올린다 — 그 전에 보낸 조회의 응답은 버린다(가림을 켠 뒤 늦게 온 가림 없는 응답이 화면을 덮지 않게)
  let epoch = 0
  let pgqInflight: Promise<void> | null = null

  function resetData() {
    epoch++; pgqInflight = null; busy.value = ''
    nodes.value = {}; edges.value = []; selectedId.value = null; center.value = null; neighbors.value = []; impact.value = null
    queryLog.value = []; seeded.value = false; fullLoaded.value = false; anchorId.value = null
    compareResults.value = {}; graphDef.value = null; manageResult.value = null; stats.value = null; statsError.value = null
    customResult.value = null; customError.value = null
  }

  const busy = ref<'' | 'seed' | 'expand' | 'impact' | 'full' | 'compare' | 'custom' | 'graph' | 'create' | 'drop'>('')

  /** 프로젝트 키 순서 — 색 배정의 기준. 시작 화면(seed)이 리소스 수 순으로 주고, 모니터링 현황도 같은 순서라 두 화면의 색이 같다 */
  const projectKeys = computed(() => Object.values(nodes.value).filter((n) => n.kind === 'project').map((n) => n.project))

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
    const my = epoch
    busy.value = 'seed'
    try {
      const r = await getGraphSeed(source.value)
      if (my !== epoch) return
      nodes.value = {}; edges.value = []; selectedId.value = null; center.value = null; neighbors.value = []; impact.value = null; anchorId.value = null
      merge(r.nodes, r.edges)
      seeded.value = true; fullLoaded.value = false
      log('시작 — 프로젝트와 리소스 수', r, r.nodes.length)
      lastError.value = null
    } catch (e) { if (my === epoch) lastError.value = errorMessage(e) } finally { if (my === epoch) busy.value = '' }
  }

  async function expand(id: string) {
    const my = epoch
    await seed()
    if (my !== epoch) return
    busy.value = 'expand'
    try {
      const r = await expandNode(source.value, id, mask.value, { include_system: includeSystem.value, include_compartment: includeCompartment.value })
      if (my !== epoch) return
      anchorId.value = id
      merge([r.center, ...r.nodes], r.edges)
      selectedId.value = id; center.value = r.center; neighbors.value = r.neighbors ?? []
      const what = r.center.kind === 'project' ? `프로젝트 「${r.center.name}」 의 리소스` : `「${r.center.name}」 의 이웃`
      log(`펼치기 — ${what}`, r, r.center.kind === 'project' ? r.nodes.length : (r.neighbors?.length ?? 0))
      lastError.value = null
    } catch (e) { if (my === epoch) lastError.value = errorMessage(e) } finally { if (my === epoch) busy.value = '' }
  }

  async function showImpact(hops: number, direction: 'in' | 'out') {
    const id = selectedId.value
    if (!id) return
    const my = epoch
    busy.value = 'impact'
    try {
      const r = await impactOf(source.value, id, mask.value, { hops, direction, include_system: includeSystem.value })
      if (my !== epoch) return
      anchorId.value = id
      merge([...r.origin, ...r.nodes], r.edges)
      const hopsById: Record<string, number> = {}
      for (const n of r.nodes) hopsById[n.id] = n.hops ?? 1
      const ids = new Set<string>([id, ...r.origin.map((n) => n.id), ...r.nodes.map((n) => n.id)])
      impact.value = { originId: id, originName: nodes.value[id]?.name ?? r.center.name, hops: r.hops, direction: r.direction, ids, hopsById, list: r.nodes }
      log(`영향 범위 「${impact.value.originName}」 — ${direction === 'in' ? '영향 대상(역방향)' : '의존 대상(정방향)'} (${r.hops}단계)`, r, r.nodes.length)
      lastError.value = null
    } catch (e) { if (my === epoch) lastError.value = errorMessage(e) } finally { if (my === epoch) busy.value = '' }
  }
  function clearImpact() { impact.value = null }

  async function full() {
    const my = epoch
    await seed()
    if (my !== epoch) return
    busy.value = 'full'
    try {
      const r = await getGraphFull(source.value, mask.value, { include_system: includeSystem.value, include_compartment: includeCompartment.value })
      if (my !== epoch) return
      anchorId.value = null
      merge(r.nodes, r.edges)
      fullLoaded.value = true
      log(`전체 펼치기 — 모든 리소스와 소속 프로젝트${r.truncated ? ` (상위 ${r.limit}건까지)` : ''}`, r, r.nodes.length)
      lastError.value = null
    } catch (e) { if (my === epoch) lastError.value = errorMessage(e) } finally { if (my === epoch) busy.value = '' }
  }

  // ── SQL/PGQ ──
  const compareQueries = ref<PgqQueryDef[]>([])
  const compareIndex = ref(0)
  const compareResults = ref<Record<number, PgqCompare>>({})
  const graphDef = ref<PgqGraphDef | null>(null)
  const manageResult = ref<ActionResult | null>(null)
  const currentCompare = computed(() => compareResults.value[compareIndex.value] ?? null)

  function loadPgq(force = false): Promise<void> {
    if (!force && compareQueries.value.length && graphDef.value) return Promise.resolve()
    if (pgqInflight) return pgqInflight
    const my = epoch
    pgqInflight = init()
      .then(async () => {
        const [qs, def] = await Promise.all([compareQueries.value.length ? compareQueries.value : getPgqQueries(), getGraphDef(source.value)])
        compareQueries.value = qs
        if (my === epoch) { graphDef.value = def; lastError.value = null }
      })
      .catch((e) => { if (my === epoch) lastError.value = errorMessage(e) })
      .finally(() => { if (my === epoch) pgqInflight = null })
    return pgqInflight
  }
  // 정의 — 노드 · 간선 건수(테이블 기준). 간선 = 리소스 사이 관계 + 프로젝트 소속
  const stats = ref<{ nodes: number; resources: number; projects: number; edges: number; relations: number; memberships: number } | null>(null)
  const statsError = ref<string | null>(null)
  async function loadStats() {
    await init()
    const my = epoch
    statsError.value = null
    try {
      const r = await getEnvOverview(source.value, mask.value)
      if (my !== epoch) return
      const resources = r.totals.resources, projects = r.projects.length, relations = r.relations.total
      const memberships = r.projects.reduce((n, p) => n + p.resources, 0)
      stats.value = { nodes: resources + projects, resources, projects, edges: relations + memberships, relations, memberships }
    } catch (e) { if (my === epoch) statsError.value = errorMessage(e) }
  }
  async function compare(index = compareIndex.value) {
    const my = epoch
    busy.value = 'compare'
    try {
      const r = await comparePgq(source.value, index, mask.value)
      if (my !== epoch) return
      compareResults.value = { ...compareResults.value, [index]: r }; lastError.value = null
    } catch (e) { if (my === epoch) lastError.value = errorMessage(e) } finally { if (my === epoch) busy.value = '' }
  }
  // 직접 입력 — 문장은 브라우저에 남긴다(출처 공통)
  const customSql = ref<PgqCustom>(loadCustom())
  const customResult = ref<PgqCompare | null>(null)
  const customError = ref<string | null>(null)
  watch(customSql, (v) => { localStorage.setItem(CUSTOM_KEY, JSON.stringify(v)) }, { deep: true })
  function useExample() {
    const q = compareQueries.value.find((x) => x.index === compareIndex.value)
    if (q) customSql.value = { sql: q.sql, pgq: q.pgq }
  }
  async function compareCustom() {
    if (busy.value === 'custom' || (!customSql.value.sql.trim() && !customSql.value.pgq.trim())) return
    await init()
    const my = epoch
    busy.value = 'custom'; customError.value = null; customResult.value = null
    try {
      const r = await comparePgq(source.value, { ...customSql.value }, mask.value)
      if (my === epoch) customResult.value = r
    } catch (e) { if (my === epoch) customError.value = errorMessage(e) } finally { if (my === epoch) busy.value = '' }
  }

  async function manageGraph(action: 'create' | 'drop') {
    busy.value = action
    try {
      manageResult.value = await (action === 'create' ? createSampleGraph() : dropSampleGraph())
      compareResults.value = {}; customResult.value = null; seeded.value = false
      graphDef.value = await getGraphDef(source.value)
    } catch (e) { manageResult.value = { success: false, error: errorMessage(e) } } finally { busy.value = '' }
  }

  return {
    meta, source, sourceInfo, mask, lastError, busy, init, setSource, toSample, projectKeys,
    nodes, nodeList, edges, selectedId, center, neighbors, impact, queryLog, lastQuery, seeded, fullLoaded, anchorId, includeSystem, includeCompartment,
    seed, expand, showImpact, clearImpact, full,
    compareQueries, compareIndex, compareResults, currentCompare, graphDef, manageResult, loadPgq, stats, statsError, loadStats, compare, manageGraph,
    customSql, customResult, customError, useExample, compareCustom,
  }
})
