import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { postSse } from '@/composables/useSse'
import { errorMessage } from '@/lib/api'
import { fmtMs } from '@/lib/format'
import {
  METHOD_IDS, askQuestion, getClause, getGraph, getImpact, getRun, getRuns, getSpace, pinRun, runImpact, spaceUrl,
  type AskKind, type Asked, type ClauseDetail, type CompareResult, type DocRef, type GraphState, type ImpactResponse, type MethodId, type RunHead, type SpaceInfo, type Step,
} from '@/lib/docimpact'
import { useSystemStore } from '@/stores/system'

/** 방식 하나의 실행 — 도는 동안은 단계(steps)가 개정 조항마다 쌓이고, 끝나면 결과(result)가 든다. saved = 저장된 결과를 연 것이면 실행 일시, graph = 결과가 쓴 그래프의 생성 일시 */
export interface MethodRun { status: 'idle' | 'running' | 'done' | 'error'; steps: Record<string, Step[]>; result: CompareResult | null; error: string; started: number; saved: string; graph: string; question: string }
const idle = (): MethodRun => ({ status: 'idle', steps: {}, result: null, error: '', started: 0, saved: '', graph: '', question: '' })
/** 그래프 동기화의 한 단계 */
export interface SyncStep { key: string; label: string; status: 'running' | 'done' | 'failed'; elapsed_ms?: number; error?: string }
const allIdle = (): Record<MethodId, MethodRun> => ({ nlp: idle(), vector: idle(), ontology: idle() })

function create(space: string) {
  return defineStore(`docimpact:${space}`, () => {
    // ── 문서 세트 ──
    const info = ref<SpaceInfo | null>(null)
    const error = ref('')
    const loading = ref(false)
    let inflight: Promise<void> | null = null
    function load(force = false): Promise<void> {
      if (info.value && !force) return Promise.resolve()
      if (inflight) return inflight
      loading.value = true
      inflight = getSpace(space)
        .then((d) => { info.value = d; error.value = '' })
        .catch((e) => { error.value = errorMessage(e, '문서 세트를 조회하지 못했습니다.') })
        .finally(() => { loading.value = false; inflight = null })
      return inflight
    }
    const cardOf = (node: string) => info.value?.cards.find((c) => c.node === node) ?? null

    // ── (자연어)질의 ──
    const question = ref('')
    const asked = ref<Asked | null>(null)
    const asking = ref(false)
    const askError = ref('')
    const cards = ref<string[]>([])                    // 분석할 개정 조항 — 질의 분석이 고르고 사용자가 바꾼다
    const docs = ref<DocRef[]>([])                     // 대상 내규 — 질문이 이름을 든 것. 비어 있으면 내규 전체
    const kind = ref<AskKind>('fix')
    const active = ref<MethodId>('nlp')
    const link = ref('')                               // 마지막으로 적용한 주소의 값(q · run · runs · method)
    const runs = ref(allIdle())
    const aborts: Partial<Record<MethodId, AbortController>> = {}
    const running = computed(() => METHOD_IDS.some((m) => runs.value[m].status === 'running'))
    /** 결과를 낸 뒤 그래프를 다시 만들었나 */
    const outdated = (m: MethodId) => !!runs.value[m].result && !!runs.value[m].graph && !!info.value?.graph.built_at && runs.value[m].graph !== info.value.graph.built_at

    function reset(which: MethodId[] = METHOD_IDS) {
      for (const m of which) { aborts[m]?.abort(); runs.value[m] = idle() }
    }
    /** 질문이 바뀌었으면 앞 질문의 결과를 비운다. Select AI 는 질문만으로 돌아 질의 분석을 다시 해도 결과가 그대로다 */
    const stale = (q: string) => METHOD_IDS.filter((m) => runs.value[m].question !== q)
    let turn = 0                                       // 질의 분석과 저장된 결과 열기의 차례 — 늦게 온 답이 나중 것을 덮지 않는다
    async function ask(text = question.value): Promise<boolean> {
      const q = text.trim()
      if (!q || asking.value) return false
      const my = ++turn
      question.value = q; asking.value = true; askError.value = ''
      reset(['vector', 'ontology', ...stale(q).filter((m) => m === 'nlp')])
      try {
        const got = await askQuestion(space, q)
        if (my !== turn) return false
        if (question.value.trim() === q) question.value = got.question      // 서버는 빈칸을 줄인다 — 다르면 실행할 때마다 다시 분석한다
        asked.value = got; kind.value = got.kind; cards.value = got.cards; docs.value = got.docs ?? []
        askError.value = got.error
      } catch (e) {
        if (my !== turn) return false
        asked.value = null; cards.value = []; docs.value = []; askError.value = errorMessage(e, '질의를 분석하지 못했습니다.')
      }
      asking.value = false
      return !askError.value
    }
    /** 개정 조항을 사용자가 바꾼다 — 앞의 실행 결과는 다른 조항의 것이므로 비운다 */
    function setCards(next: string[]) {
      cards.value = (info.value?.cards ?? []).map((c) => c.node).filter((n) => next.includes(n))
      if (kind.value === 'none') kind.value = 'fix'
      reset(['vector', 'ontology'])
    }
    /** 대상 내규를 해제한다 — 답의 범위가 달라지므로 앞의 실행 결과를 비운다 */
    function dropDoc(code: string) { docs.value = docs.value.filter((d) => d.code !== code); reset(['vector', 'ontology']) }
    async function run(method: MethodId) {
      active.value = method
      if (runs.value[method].status === 'running') return
      const alone = method === 'nlp'                     // 질문 원문만 쓴다 — 질의 분석을 기다리지 않는다
      if (alone) {
        const q = question.value = question.value.trim()
        if (!q) return
        reset(stale(q))
        if (asked.value && asked.value.question !== q) { asked.value = null; cards.value = []; docs.value = []; askError.value = '' }
      } else {
        if (asked.value?.question !== question.value.trim() && !(await ask())) return
        if (!cards.value.length) return
      }
      const mine: MethodRun = { ...idle(), status: 'running', started: Date.now(), graph: info.value?.graph.built_at ?? '', question: question.value.trim() }
      runs.value[method] = mine
      const at = () => runs.value[method]
      const ctrl = aborts[method] = new AbortController()
      const near = method === 'ontology' && runs.value.vector.result ? runs.value.vector.result.run_id : null
      try {
        await postSse(spaceUrl(space, '/compare'), alone ? { question: question.value, method } : { question: question.value, method, cards: cards.value, kind: kind.value, docs: docs.value.map((d) => d.code), near_run: near, asked: asked.value ? { ms: asked.value.ms, calls: asked.value.calls ?? 0, cards: asked.value.cards } : null }, (type, d) => {
          if (ctrl.signal.aborted) return
          if (type === 'step') {
            const key = alone ? '' : String(d.card || cards.value[0])
            const list = at().steps[key] ?? (at().steps[key] = [])
            const i = list.findIndex((s) => s.key === d.key)
            if (i >= 0) list[i] = d
            else list.push(d)
          } else if (type === 'done') { at().result = d; at().status = d.status === 'ERROR' ? 'error' : 'done' } else if (type === 'error') { at().status = 'error'; at().error = d.message || '실행하지 못했습니다.' }
        }, ctrl.signal)
        if (at().status === 'running' && !ctrl.signal.aborted) { at().status = 'error'; at().error = '응답이 중단되었습니다.' }
      } catch (e) {
        if (!ctrl.signal.aborted) { at().status = 'error'; at().error = errorMessage(e, '실행하지 못했습니다.') }
      }
    }
    function stop(method: MethodId) { aborts[method]?.abort(); runs.value[method] = idle() }

    // ── 실행 이력 ──
    const history = ref<RunHead[] | null>(null)
    const historyError = ref('')
    async function loadHistory() {
      try { history.value = await getRuns(space); historyError.value = '' } catch (e) { historyError.value = errorMessage(e, '실행 이력을 조회하지 못했습니다.') }
    }
    async function pin(r: RunHead) {
      try { await pinRun(space, r.run_id, !r.pinned); r.pinned = !r.pinned } catch (e) { historyError.value = errorMessage(e, '고정하지 못했습니다.') }
    }
    /** 저장된 실행 결과를 연다 — 같은 질문의 세 방식을 한꺼번에 */
    async function open(ids: number[]): Promise<boolean> {
      const my = ++turn
      asking.value = false; askError.value = ''
      try {
        const got = await Promise.all(ids.map((id) => getRun(space, id)))
        if (my !== turn) return false
        reset()                                        // 읽은 뒤에 비운다 — 읽지 못하면 화면의 결과를 그대로 둔다
        asked.value = null; cards.value = []; docs.value = []; kind.value = 'fix'
        for (const { run: head, result: r } of got) {
          question.value = r.question
          if (r.kind) {                                // 질의 분석을 거친 결과 — Select AI 의 것에는 없다
            kind.value = r.kind; cards.value = r.cards; docs.value = r.docs ?? []
            asked.value = { question: r.question, kind: r.kind, kind_label: r.kind_label, cards: r.asked?.cards ?? r.cards, docs: r.docs ?? [], ms: r.asked?.ms ?? 0, calls: r.asked?.calls ?? 0, error: '' }
          }
          runs.value[r.method] = { ...idle(), status: r.status === 'ERROR' ? 'error' : 'done', result: r, saved: head.created_at, graph: head.graph_built_at, question: r.question, steps: Object.fromEntries(r.answers.map((a) => [a.card, a.steps])) }
        }
        if (got.length) active.value = METHOD_IDS.find((m) => runs.value[m].result) ?? active.value
        return got.length > 0
      } catch (e) { if (my === turn) askError.value = errorMessage(e, '저장된 실행 결과를 조회하지 못했습니다.'); return false }
    }

    // ── 영향도 분석 ──
    const impact = ref<ImpactResponse | null>(null)    // 화면에 보이는 결과 — 실행했거나 [결과 조회] 로 연 것
    const saved = ref<ImpactResponse | null>(null)     // 저장된 마지막 결과. 열기 전에는 화면에 보이지 않는다
    const impactBusy = ref<'' | 'load' | 'run' | 'advice'>('')
    const impactError = ref('')
    const progress = ref<{ node: string; name: string; state: string }[]>([])      // 개정안 생성의 단계
    async function loadSaved(force = false) {
      if (saved.value && !force) return
      try { saved.value = await getImpact(space); impactError.value = '' } catch (e) { impactError.value = errorMessage(e, '저장된 분석 결과를 조회하지 못했습니다.') }
    }
    async function openSaved(): Promise<boolean> {
      if (impactBusy.value) return false
      impactBusy.value = 'load'
      await loadSaved()
      if (saved.value?.view) impact.value = saved.value
      impactBusy.value = ''
      return !!saved.value?.view
    }
    async function analyze(revisions: string[]) {
      if (impactBusy.value) return
      impactBusy.value = 'run'; impactError.value = ''; impact.value = null      // 앞의 결과를 비운다 — 새로 채워지는 것이 보이게. 실패하면 [결과 조회] 로 다시 연다
      try { impact.value = saved.value = await runImpact(space, revisions) } catch (e) { impactError.value = errorMessage(e, '영향도 분석을 실행하지 못했습니다.') }
      impactBusy.value = ''
    }
    async function draft(nodes: string[] = []) {
      if (impactBusy.value) return
      impactBusy.value = 'advice'; impactError.value = ''; progress.value = []
      try {
        await postSse(spaceUrl(space, '/advice'), { nodes }, (type, d) => {
          if (type === 'step' && d.todo) progress.value = d.todo.map((x: { node: string; name: string }) => ({ ...x, state: '' }))
          else if (type === 'step') {
            const i = progress.value.findIndex((p) => p.node === d.node)
            if (i >= 0) progress.value[i] = d
            else progress.value.push(d)
          } else if (type === 'done') {
            if (impact.value) impact.value = saved.value = { ...impact.value, advice: d.advice, advice_run: d.advice_run }
            useSystemStore().toast('개정안 생성 완료', 'success')
          } else if (type === 'error') impactError.value = d.message || '개정안을 생성하지 못했습니다.'
        })
      } catch (e) { impactError.value = errorMessage(e, '개정안을 생성하지 못했습니다.') }
      impactBusy.value = ''
    }

    // ── 조항 상세 — 세 화면이 함께 쓰는 옆 창 ──
    const trail = ref<string[]>([])                    // 연 차례 — 안에서 다른 조항으로 옮겨 가면 쌓인다
    const clause = ref<ClauseDetail | null>(null)
    const clauseError = ref('')
    const cache = new Map<string, ClauseDetail>()
    async function show(node: string) {
      if (trail.value[trail.value.length - 1] !== node) trail.value = [...trail.value, node]
      clauseError.value = ''
      const had = cache.get(node)
      if (had) { clause.value = had; return }
      clause.value = null
      try {
        const got = await getClause(space, node)
        cache.set(node, got)
        if (trail.value[trail.value.length - 1] === node) clause.value = got
      } catch (e) { if (trail.value[trail.value.length - 1] === node) clauseError.value = errorMessage(e, '조항을 조회하지 못했습니다.') }
    }
    function back() { const prev = trail.value[trail.value.length - 2]; trail.value = trail.value.slice(0, -2); if (prev) void show(prev) }
    function hide() { trail.value = []; clause.value = null; clauseError.value = '' }
    /** 그래프를 다시 만든 뒤 — 읽어 둔 것을 다시 읽는다 */
    async function refresh() { cache.clear(); hide(); await load(true); if (saved.value) await loadSaved(true); if (impact.value) impact.value = saved.value }

    // ── RDF 그래프의 상태 — Graph › RDF 의 「문서 온톨로지」 가 읽는다 ──
    const graph = ref<GraphState | null>(null)
    const graphError = ref('')
    async function loadGraph() { try { graph.value = await getGraph(space); graphError.value = '' } catch (e) { graphError.value = errorMessage(e, 'RDF 그래프의 상태를 조회하지 못했습니다.') } }

    // ── 그래프 동기화 — 화면을 떠나도 서버에서 끝까지 돈다. 다른 화면에 다녀와도 단계가 이어지게 여기 둔다 ──
    const syncSteps = ref<SyncStep[]>([])
    const syncing = ref(false)
    const syncResult = ref('')
    const syncError = ref('')
    async function sync(rebuild: boolean) {
      if (syncing.value) return
      syncing.value = true; syncSteps.value = []; syncResult.value = ''; syncError.value = ''
      try {
        await postSse(spaceUrl(space, '/graph/sync'), { rebuild }, (type, d) => {
          if (type === 'step') {
            const i = syncSteps.value.findIndex((x) => x.key === d.key && x.label === d.label && x.status === 'running')
            if (i >= 0) syncSteps.value[i] = d
            else syncSteps.value.push(d)
          } else if (type === 'done') syncResult.value = d.how === 'none' ? '변경 사항 없음' : `동기화 완료 (${fmtMs(d.elapsed_ms)})`
          else if (type === 'error') syncError.value = d.message || '동기화하지 못했습니다.'
        })
      } catch (e) { syncError.value = errorMessage(e, '동기화하지 못했습니다.') }
      await Promise.all([refresh(), loadGraph()])
      syncing.value = false
    }

    return {
      space, info, error, loading, load, cardOf, question, asked, asking, askError, cards, docs, kind, active, link, runs, running, outdated, ask, setCards, dropDoc, run, stop, reset,
      history, historyError, loadHistory, pin, open, impact, saved, impactBusy, impactError, progress, loadSaved, openSaved, analyze, draft,
      trail, clause, clauseError, show, back, hide, graph, graphError, loadGraph, syncSteps, syncing, syncResult, syncError, sync,
    }
  })
}

const made = new Map<string, ReturnType<typeof create>>()
/** 문서 세트마다 한 벌 — 데모를 바꿔도 앞의 것이 그대로 남는다 */
export function useDocImpact(space: string) {
  let make = made.get(space)
  if (!make) { make = create(space); made.set(space, make) }
  return make()
}
export type DocImpactStore = ReturnType<typeof useDocImpact>
