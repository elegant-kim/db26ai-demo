<script setup lang="ts">
/**
 * 예제 세트의 그래프 탐색 — 세트 전체를 그리고, 대표 질의(SQL/PGQ)의 결과를 그 위에 강조한다. 노드 · 간선을 누르면 오른쪽에 속성과 이웃.
 * 3D 인지 2D 인지는 세트의 정의(`view`)를 따르고, 3D 를 못 쓰면 2D 로 보인다.
 * 낱말(종류 · 속성 · 열)은 서버의 정의에서 온다. 키보드로는 질의 단추와 노드 목록으로 같은 일을 한다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ArrowRight, GitCompareArrows, Maximize, MousePointerClick, RotateCcw, Scan } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import PgxCanvas from './PgxCanvas.vue'
import Graph3D from '@/components/demo/Graph3D.vue'
import { useRunParam } from '@/composables/useRunParam'
import { errorMessage } from '@/lib/api'
import { fmtMs, fmtNum } from '@/lib/format'
import { expandPgxNode, runPgxQuery, type PgxExpand, type PgxRun } from '@/lib/pgx'
import { usePgxStore } from '@/stores/pgx'
import { fmtProp, kindColor, kindShape, scene } from './canvas'

const props = defineProps<{ setId: string }>()
const p = usePgxStore()
const route = useRoute()
const router = useRouter()
const canvas = ref<InstanceType<typeof PgxCanvas> | null>(null)
const three = ref<InstanceType<typeof Graph3D> | null>(null)
const no3d = ref('')                        // 3D 를 못 쓰는 까닭 — 있으면 2D 로 보인다
const failed = ref('')

const graph = computed(() => p.graphs[props.setId] ?? null)
const set = computed(() => p.setOf(props.setId))
const queries = computed(() => p.queries[props.setId] ?? [])

const picked = ref<number | null>(null)      // 고른 대표 질의
const run = ref<PgxRun | null>(null)
const running = ref(false)
const runError = ref('')
const shown = ref<'all' | 'lit'>('all')
const selectedId = ref<string | null>(null)
const detail = ref<PgxExpand | null>(null)
const detailError = ref('')
let runSeq = 0
let detailSeq = 0

function load(force = false) { void p.loadMeta(); void p.loadGraph(props.setId, force); void p.loadQueries(props.setId) }
onMounted(() => load())
watch(() => p.rev[props.setId], () => { clearAll(); load(true) })

async function ask(index: number) {
  const my = ++runSeq
  picked.value = index
  running.value = true
  runError.value = ''
  run.value = null
  clearSelection()
  try {
    const r = await runPgxQuery(props.setId, index)
    if (my === runSeq) run.value = r
  } catch (e) { if (my === runSeq) runError.value = errorMessage(e, '질의 실행 실패') }
  finally { if (my === runSeq) running.value = false }
}
// `&run=<번호>` — 들어오자마자 그 대표 질의를 실행한다
useRunParam('/graph', (v) => { const i = Number(v); if (Number.isInteger(i) && i >= 0) void ask(i) },
  () => route.query.sub === 'pg' && (route.query.data ?? 'social') === props.setId && (route.query.part ?? 'explore') === 'explore')

function clearSelection() { detailSeq++; selectedId.value = null; detail.value = null; detailError.value = '' }
function clearAll() { runSeq++; picked.value = null; run.value = null; running.value = false; runError.value = ''; shown.value = 'all'; clearSelection() }
function reset() { clearAll(); canvas.value?.fit(); three.value?.home() }
function fitView() { canvas.value?.fit(); three.value?.fit() }

const is3d = computed(() => set.value?.view === '3d' && !no3d.value)
// 3D 의 「결과만」 은 강조한 것만 남겨 다시 놓는다(강조가 바뀌지 않으면 다시 만들지 않는다)
const only = computed(() => (shown.value === 'lit' && run.value?.highlight.nodes.length ? run.value.highlight : null))
const world = computed(() => {
  const gr = graph.value
  if (!gr || !is3d.value) return { nodes: [], links: [] }
  const keep = only.value && new Set([...only.value.nodes, ...only.value.edges])
  return scene(keep ? gr.nodes.filter((n) => keep.has(n.id)) : gr.nodes, keep ? gr.edges.filter((e) => keep.has(e.id)) : gr.edges, gr.kinds)
})

const nodeById = computed(() => new Map((graph.value?.nodes ?? []).map((n) => [n.id, n])))
const edgeById = computed(() => new Map((graph.value?.edges ?? []).map((e) => [e.id, e])))
const node = computed(() => (selectedId.value ? nodeById.value.get(selectedId.value) ?? null : null))
const edge = computed(() => (selectedId.value ? edgeById.value.get(selectedId.value) ?? null : null))
const nodeKind = (k: string) => graph.value?.kinds.nodes.find((x) => x.kind === k)
const edgeKind = (k: string) => graph.value?.kinds.edges.find((x) => x.kind === k)
const name = (id: string) => nodeById.value.get(id)?.label ?? id
const edgeText = (id: string) => {
  const e = edgeById.value.get(id)
  return e ? (edgeKind(e.kind)?.props ?? []).map((x) => `${x.label} ${fmtProp(e.props[x.key])}`).join(' · ') : ''
}

async function pick(id: string) {
  clearSelection()
  selectedId.value = id
  if (!nodeById.value.has(id)) return
  const my = detailSeq
  try {
    const d = await expandPgxNode(props.setId, id)
    if (my === detailSeq) detail.value = d
  } catch (e) { if (my === detailSeq) detailError.value = errorMessage(e, '이웃 조회 실패') }
}
const groups = computed(() => (['OUT', 'IN'] as const).map((dir) => ({
  dir, title: dir === 'OUT' ? '나가는 간선' : '들어오는 간선', icon: dir === 'OUT' ? ArrowRight : ArrowLeft,
  list: (detail.value?.neighbors ?? []).filter((n) => n.direction === dir),
})))
const listed = computed(() => (graph.value?.kinds.nodes ?? []).map((k) => ({
  ...k, list: (graph.value?.nodes ?? []).filter((n) => n.kind === k.kind),
})))
const litCount = computed(() => (run.value ? `노드 ${fmtNum(run.value.highlight.nodes.length)} · 간선 ${fmtNum(run.value.highlight.edges.length)}` : ''))

function toCompare() { void router.push({ path: '/graph', query: { ...route.query, sub: 'pg', data: props.setId, part: 'pgq', q: String(picked.value ?? 0), run: '1' } }) }
const toDefine = () => router.replace({ query: { ...route.query, part: 'define' } })
</script>

<template>
  <div>
    <Card v-if="set && !set.exists">
      <EmptyState :icon="Scan" title="예제 생성" :desc="set.reason ?? '예제 없음'">
        <Button size="sm" @click="toDefine">정의로 이동</Button>
      </EmptyState>
    </Card>
    <div v-else class="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_420px] gap-5 items-start">
      <div class="flex flex-col gap-5 min-w-0">
        <Card title="그래프 탐색" :subtitle="graph ? `노드 ${fmtNum(graph.nodes.length)} · 간선 ${fmtNum(graph.edges.length)}` : undefined" :icon="Scan">
          <template #actions>
            <Button variant="secondary" size="sm" title="전체가 보이게" @click="fitView"><Maximize :size="13" :stroke-width="1.75" /> 맞춤</Button>
            <Button variant="ghost" size="sm" title="질의 · 선택 해제" @click="reset"><RotateCcw :size="13" :stroke-width="1.75" /> 처음으로</Button>
          </template>

          <div class="flex flex-wrap items-center gap-1.5 mb-2">
            <span class="text-xs mr-1" style="color: var(--text-muted);">대표 질의</span>
            <button v-for="q in queries" :key="q.key" type="button" class="chip" :class="{ on: picked === q.index }" :aria-pressed="picked === q.index" :title="q.question" @click="ask(q.index)">{{ q.title }}</button>
          </div>
          <div v-if="picked !== null" class="flex flex-wrap items-center gap-x-3 gap-y-1.5 mb-3">
            <span class="text-sm font-medium" style="color: var(--text-primary);">{{ queries[picked]?.question }}</span>
            <span class="flex-1"></span>
            <Segmented size="sm" :options="[{ value: 'all', label: '전체' }, { value: 'lit', label: '결과만' }]" :model-value="shown" @update:model-value="(v: string) => shown = v as 'all' | 'lit'" />
          </div>

          <ErrorBox class="mb-3" :message="p.graphErrors[setId] || p.queryErrors[setId] || failed"><Button size="sm" variant="ghost" @click="load(true)">다시 조회</Button></ErrorBox>
          <LoadingBlock v-if="(!graph && !p.graphErrors[setId]) || (graph && !p.meta && !p.error)" compact label="그래프 조회 중" />
          <template v-else-if="graph">
            <Graph3D v-if="is3d" ref="three" :nodes="world.nodes" :links="world.links" :highlight="run?.highlight ?? null" :selected-id="selectedId"
              @pick="pick" @clear="clearSelection" @unsupported="(m: string) => no3d = m" />
            <PgxCanvas v-else ref="canvas" :nodes="graph.nodes" :edges="graph.edges" :kinds="graph.kinds" :highlight="run?.highlight ?? null" :only-lit="shown === 'lit'"
              :selected-id="selectedId" @pick="pick" @clear="clearSelection" @failed="(m: string) => failed = m" />
            <div v-if="no3d" class="mt-1.5 text-xs" style="color: var(--text-muted);">{{ no3d }} — 2D 표시</div>
            <div class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs" style="color: var(--text-secondary);">
              <span v-for="k in graph.kinds.nodes" :key="k.kind" class="inline-flex items-center gap-1.5">
                <span class="inline-block w-2.5 h-2.5" :class="{ 'rounded-full': is3d || kindShape(graph.kinds, k.kind) === 'ellipse', 'rounded-sm': !is3d && kindShape(graph.kinds, k.kind) !== 'ellipse' }" :style="{ background: `var(${kindColor(graph.kinds, k.kind)})` }"></span>{{ k.label }} {{ fmtNum(k.n) }}
              </span>
              <span v-for="k in graph.kinds.edges" :key="k.kind" class="inline-flex items-center gap-1.5"><span class="inline-block w-4" style="border-top: 2px solid var(--cat-7);"></span>{{ k.label }} {{ fmtNum(k.n) }}</span>
              <span v-if="run" class="inline-flex items-center gap-1.5"><span class="inline-block w-4" style="border-top: 3px solid var(--accent-primary);"></span>결과 — {{ litCount }}</span>
            </div>
            <details class="mt-3">
              <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">노드 목록 {{ fmtNum(graph.nodes.length) }}건</summary>
              <div v-for="k in listed" :key="k.kind" class="mt-2 flex flex-wrap items-center gap-1.5">
                <span class="text-xs mr-1" style="color: var(--text-muted);">{{ k.label }}</span>
                <button v-for="n in k.list" :key="n.id" type="button" class="chip" :class="{ on: n.id === selectedId }" :aria-pressed="n.id === selectedId" @click="pick(n.id)">{{ n.label }}</button>
              </div>
            </details>
          </template>
        </Card>
      </div>

      <div class="flex flex-col gap-5 min-w-0">
        <Card :title="run ? run.title : '리턴 결과'" :subtitle="run ? `${fmtNum(run.rowCount)}건 · ${fmtMs(run.elapsedMs)}` : '질의 선택 전'" compact>
          <ErrorBox :message="runError" mono><Button size="sm" variant="ghost" @click="ask(picked ?? 0)">다시 실행</Button></ErrorBox>
          <LoadingBlock v-if="running" compact label="실행 중" />
          <template v-else-if="run">
            <ResultTable :rows="run.result" dense hide-footer max-height="300px" />
            <div class="mt-3"><SqlBlock :code="run.sql" label="실행한 SQL/PGQ" badge="GRAPH_TABLE" max-height="220px" /></div>
            <div class="mt-3"><Button size="sm" variant="secondary" @click="toCompare"><GitCompareArrows :size="13" :stroke-width="1.75" /> SQL/PGQ 에서 JOIN 과 비교</Button></div>
          </template>
          <EmptyState v-else-if="!runError" :icon="MousePointerClick" title="대표 질의 선택" desc="결과 = 그래프에서 강조" compact />
        </Card>

        <Card :title="node ? node.label : edge ? edgeKind(edge.kind)?.label ?? edge.kind : '고른 노드'" :subtitle="node ? nodeKind(node.kind)?.label : edge ? '간선' : undefined" compact>
          <EmptyState v-if="!node && !edge" :icon="MousePointerClick" title="노드 · 간선 선택" desc="속성 · 이웃" compact />
          <div v-else-if="edge" class="flex flex-col gap-3 text-sm">
            <div class="flex flex-wrap items-center gap-2">
              <button type="button" class="chip" @click="pick(edge.s)">{{ name(edge.s) }}</button>
              <ArrowRight :size="14" :stroke-width="2" style="color: var(--text-muted);" />
              <button type="button" class="chip" @click="pick(edge.t)">{{ name(edge.t) }}</button>
            </div>
            <dl class="m-0 flex flex-col gap-1 text-xs">
              <div v-for="x in edgeKind(edge.kind)?.props ?? []" :key="x.key" class="flex gap-2">
                <dt class="shrink-0 w-20" style="color: var(--text-muted);">{{ x.label }}</dt>
                <dd class="m-0 tabular-nums" style="color: var(--text-primary);">{{ fmtProp(edge.props[x.key]) }}</dd>
              </div>
            </dl>
          </div>
          <div v-else-if="node" class="flex flex-col gap-3 text-sm">
            <dl class="m-0 flex flex-col gap-1 text-xs">
              <div v-for="x in nodeKind(node.kind)?.props ?? []" :key="x.key" class="flex gap-2">
                <dt class="shrink-0 w-20" style="color: var(--text-muted);">{{ x.label }}</dt>
                <dd class="m-0 min-w-0" style="color: var(--text-primary);">{{ fmtProp(node.props[x.key]) }}</dd>
              </div>
            </dl>
            <ErrorBox :message="detailError" />
            <LoadingBlock v-if="!detail && !detailError" compact label="이웃 조회 중" />
            <template v-else-if="detail">
              <div v-for="grp in groups" :key="grp.dir">
                <div class="text-xs mb-1 flex items-center gap-1" style="color: var(--text-muted);"><component :is="grp.icon" :size="12" :stroke-width="2" /> {{ grp.title }} · {{ grp.list.length }}</div>
                <div class="max-h-[220px] overflow-auto">
                  <button v-for="n in grp.list" :key="n.edge" type="button" class="nb" @click="pick(n.id)">
                    <Badge>{{ n.edge_label }}</Badge>
                    <span class="min-w-0 flex-1">
                      <span class="block truncate" style="color: var(--text-primary);">{{ n.label }}</span>
                      <span class="block text-[11px] tabular-nums" style="color: var(--text-muted);">{{ edgeText(n.edge) }}</span>
                    </span>
                  </button>
                </div>
                <div v-if="!grp.list.length" class="text-xs pl-4" style="color: var(--text-muted);">없음</div>
              </div>
              <details>
                <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">실행한 SQL/PGQ · {{ fmtMs(detail.elapsed_ms) }}</summary>
                <div class="mt-2"><SqlBlock :code="detail.sql_executed" label="SQL/PGQ" badge="GRAPH_TABLE" max-height="240px" /></div>
                <div class="mt-1 text-xs font-mono" style="color: var(--text-muted);">:key = {{ detail.binds.key }}</div>
              </details>
            </template>
          </div>
        </Card>
      </div>
    </div>
  </div>
</template>

<style scoped>
.nb { display: flex; align-items: center; gap: 8px; width: 100%; padding: 4px 8px; border: 0; border-radius: var(--radius-control); background: transparent; font-size: 13px; text-align: left; }
.nb:hover { background: var(--bg-hover); }
.chip { padding: 3px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-primary); font-size: 12px; }
.chip:hover { border-color: var(--accent-primary); }
.chip.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
</style>
