<script setup lang="ts">
/**
 * RDF › 그래프 탐색 — IRI = 노드, 목적어가 IRI 인 트리플 = 간선, 글자 값 = 노드 속성. 원본은 실선, 추론이 더한 간선은 점선.
 * Property Graph 의 그래프 탐색과 같은 자리 구성: 왼쪽 그래프, 오른쪽 실행한 SQL 과 고른 노드.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowLeft, ArrowRight, Maximize, MousePointerClick, RotateCcw, Rows3, Scan } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Toggle from '@/components/ui/Toggle.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import { RULE_LABEL, type RdfGraphEdge, type RdfRulebase } from '@/lib/rdf'
import { INFERRED_COLOR, PLAIN_COLOR, buildView } from '@/lib/rdfGraph'
import { useRdfStore } from '@/stores/rdf'
import RdfCanvas from './RdfCanvas.vue'

const r = useRdfStore()
const route = useRoute()
const router = useRouter()
const canvas = ref<InstanceType<typeof RdfCanvas> | null>(null)
const showTypes = ref(false)
const selectedId = ref<string | null>(null)
const failed = ref('')
const only = ref<string | null>(null)      // 추론 간선의 술어 — null 은 자동(많으면 하나만)

const RULES = [
  { value: '', label: '원본' },
  { value: 'RDFS', label: '+ RDFS' },
  { value: 'OWLPRIME', label: '+ OWLPRIME' },
]
const KIND_LABEL = { class: '종류(class)', property: '술어(property)', resource: '리소스' } as const

onMounted(() => { void r.loadGraph() })
watch(() => r.rev, () => { selectedId.value = null; void r.loadGraph() })

const g = computed(() => r.graph)
const view = computed(() => (g.value ? buildView(g.value, showTypes.value, only.value) : null))
watch(() => g.value?.rulebase, () => { only.value = null })
const byId = computed(() => new Map((g.value?.nodes ?? []).map((n) => [n.id, n])))
const node = computed(() => (selectedId.value ? byId.value.get(selectedId.value) ?? null : null))
const name = (id: string) => byId.value.get(id)?.label ?? id
const outs = computed(() => (g.value?.edges ?? []).filter((e) => e.s === selectedId.value))
const ins = computed(() => (g.value?.edges ?? []).filter((e) => e.o === selectedId.value && e.s !== e.o))
const literalTotal = computed(() => (g.value?.nodes ?? []).reduce((n, x) => n + x.literals.length, 0))
const listed = computed(() => [...(view.value?.nodes ?? [])].sort((a, b) => a.label.localeCompare(b.label, 'ko')))
const bindText = computed(() => Object.entries(g.value?.binds ?? {}).map(([k, v]) => `:${k} = '${v}'`).join('\n'))

function pick(id: string) {
  // 감춰 둔 노드(종류)를 이웃 목록에서 고르면 종류 표시를 켠다
  if (view.value && !view.value.nodes.some((n) => n.id === id)) showTypes.value = true
  selectedId.value = id
}
const neighbor = (e: RdfGraphEdge, out: boolean) => (out ? e.o : e.s)
function reset() {
  selectedId.value = null; showTypes.value = false; only.value = null
  void r.loadGraph('')
  canvas.value?.fit()
}
function openTriples() {
  if (node.value) void router.push({ path: '/graph', query: { ...route.query, sub: 'rdf', part: 'triples', q: node.value.short } })
}
</script>

<template>
  <div class="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_400px] gap-5 items-start">
    <Card title="그래프 탐색" subtitle="IRI = 노드 · 트리플 = 간선" :icon="Scan">
      <template #actions>
        <Button variant="secondary" size="sm" title="전체가 보이게" @click="canvas?.fit()"><Maximize :size="13" :stroke-width="1.75" /> 맞춤</Button>
        <Button variant="ghost" size="sm" title="원본 · 선택 해제" @click="reset"><RotateCcw :size="13" :stroke-width="1.75" /> 처음으로</Button>
      </template>

      <div class="flex flex-wrap items-center gap-x-4 gap-y-2 mb-3">
        <Segmented size="sm" :options="RULES" :model-value="r.graphRulebase" @update:model-value="(v: string) => r.loadGraph(v as RdfRulebase)" />
        <Toggle v-model="showTypes" label="rdf:type 간선 · 종류 노드" />
        <span class="flex-1"></span>
        <span v-if="g && view" class="text-xs" style="color: var(--text-muted);">
          원본 {{ fmtNum(g.counts.asserted) }}건<template v-if="g.rulebase"> · <strong :style="{ color: `var(${INFERRED_COLOR})` }">추론으로 더해진 간선 {{ fmtNum(g.counts.inferred) }}건</strong></template>
          · 표시 {{ fmtNum(view.edges.length) }}<template v-if="view.hidden"> · 감춤 {{ fmtNum(view.hidden) }}</template><template v-if="view.loops"> · 자기 참조 {{ fmtNum(view.loops) }}</template>
        </span>
      </div>

      <div v-if="view && view.inferredPreds.length > 1" class="mb-3 flex flex-wrap items-center gap-1.5">
        <span class="text-xs mr-1" style="color: var(--text-muted);">추론 간선</span>
        <button type="button" class="chip" :class="{ on: view.only === '' }" :aria-pressed="view.only === ''" @click="only = ''">전체</button>
        <button v-for="x in view.inferredPreds" :key="x.p" type="button" class="chip font-mono" :class="{ on: view.only === x.p }" :aria-pressed="view.only === x.p" @click="only = x.p">
          {{ x.p }} {{ fmtNum(x.n) }}
        </button>
      </div>

      <ErrorBox class="mb-3" :message="r.graphError || failed"><Button size="sm" variant="ghost" :busy="r.graphLoading" @click="r.loadGraph()">다시 조회</Button></ErrorBox>
      <div v-if="g?.truncated" class="px-3 py-2 rounded-md text-sm mb-3" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
        간선 {{ fmtNum(g.edge_limit) }}건까지 표시
      </div>
      <LoadingBlock v-if="!view && !r.graphError" compact label="그래프 조회 중" />
      <template v-else-if="view">
        <div :style="{ opacity: r.graphLoading ? 0.6 : 1 }">
          <RdfCanvas ref="canvas" :view="view" :selected-id="selectedId" @node-click="pick" @failed="(m: string) => failed = m" />
        </div>
        <div class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs" style="color: var(--text-secondary);">
          <span style="color: var(--text-muted);">색 = 종류</span>
          <span v-for="t in view.types" :key="t.id" class="inline-flex items-center gap-1.5" :title="t.id"><span class="inline-block w-2.5 h-2.5 rounded-sm" :style="{ background: `var(${t.colorVar})` }"></span>{{ t.label }}</span>
          <span class="inline-flex items-center gap-1.5"><span class="inline-block w-2.5 h-2.5 rounded-sm" :style="{ background: `var(${PLAIN_COLOR})` }"></span>종류 없음 · 술어 · 종류 노드</span>
        </div>
        <div class="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs" style="color: var(--text-secondary);">
          <span class="inline-flex items-center gap-1.5"><span class="inline-block w-4" :style="{ borderTop: `2px solid var(${PLAIN_COLOR})` }"></span>원본</span>
          <span class="inline-flex items-center gap-1.5"><span class="inline-block w-4" :style="{ borderTop: `2px dashed var(${INFERRED_COLOR})` }"></span>추론</span>
          <span style="color: var(--text-muted);">점선 테두리 = 추론으로 붙은 종류 · 타원 = 술어 · 리터럴 {{ fmtNum(literalTotal) }}건 = 노드 속성</span>
        </div>
        <details class="mt-3">
          <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">노드 목록 {{ fmtNum(listed.length) }}건</summary>
          <div class="mt-2 flex flex-wrap gap-1.5">
            <button v-for="n in listed" :key="n.id" type="button" class="chip" :class="{ on: n.id === selectedId }" :aria-pressed="n.id === selectedId" :title="n.id" @click="pick(n.id)">{{ n.label }}</button>
          </div>
        </details>
      </template>
    </Card>

    <div class="flex flex-col gap-5">
      <Card title="실행한 SQL" :subtitle="g ? `${RULE_LABEL[g.rulebase]} · ${fmtMs(g.elapsed_ms)}` : '조회 전'" compact>
        <details v-if="g">
          <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">조회 SQL</summary>
          <div class="mt-2"><SqlBlock :code="g.sql" label="SQL" :elapsed-ms="g.elapsed_ms" max-height="260px" /></div>
          <div class="mt-2"><SqlBlock :code="bindText" label="bind" lang="text" max-height="140px" /></div>
        </details>
      </Card>

      <Card :title="node ? node.label : '고른 노드'" :subtitle="node ? KIND_LABEL[node.kind] : undefined" compact>
        <EmptyState v-if="!node" :icon="MousePointerClick" title="노드 선택" desc="이름 · 종류 · 속성 · 트리플" compact />
        <div v-else class="flex flex-col gap-3 text-sm">
          <div class="text-xs font-mono break-all" style="color: var(--text-muted);" :title="node.id">{{ node.short }}</div>
          <div v-if="node.types.length" class="flex flex-wrap items-center gap-1.5">
            <template v-for="t in node.types" :key="t">
              <Badge :tone="outs.some((e) => e.o === t && !e.inferred && e.p_short === 'rdf:type') ? 'default' : 'primary'">
                {{ name(t) }}{{ outs.some((e) => e.o === t && !e.inferred && e.p_short === 'rdf:type') ? '' : ' · 추론' }}
              </Badge>
            </template>
          </div>
          <dl v-if="node.literals.length" class="m-0 flex flex-col gap-1 text-xs">
            <div v-for="(a, i) in node.literals" :key="i" class="flex gap-2">
              <dt class="font-mono shrink-0" style="color: var(--text-muted);">{{ a.p }}</dt>
              <dd class="m-0 min-w-0" style="color: var(--text-primary);">{{ a.v }}<span v-if="a.lang" style="color: var(--text-muted);"> @{{ a.lang }}</span><Badge v-if="a.inferred" tone="primary">추론</Badge></dd>
            </div>
          </dl>
          <div v-for="grp in [{ t: '나가는 트리플', list: outs, out: true, icon: ArrowRight }, { t: '들어오는 트리플', list: ins, out: false, icon: ArrowLeft }]" :key="grp.t">
            <div class="text-xs mb-1 flex items-center gap-1" style="color: var(--text-muted);"><component :is="grp.icon" :size="12" :stroke-width="2" /> {{ grp.t }} · {{ grp.list.length }}</div>
            <button v-for="e in grp.list" :key="`${e.s} ${e.p} ${e.o}`" type="button" class="nb" @click="pick(neighbor(e, grp.out))">
              <span class="font-mono text-[11px] shrink-0" style="color: var(--text-secondary);">{{ e.p_short }}</span>
              <span class="min-w-0 flex-1 truncate" style="color: var(--text-primary);">{{ name(neighbor(e, grp.out)) }}</span>
              <Badge v-if="e.inferred" tone="primary">추론</Badge>
            </button>
            <div v-if="!grp.list.length" class="text-xs pl-4" style="color: var(--text-muted);">없음</div>
          </div>
          <div><Button size="sm" variant="secondary" @click="openTriples"><Rows3 :size="13" :stroke-width="1.75" /> 트리플에서 보기</Button></div>
        </div>
      </Card>
    </div>
  </div>
</template>

<style scoped>
.nb { display: flex; align-items: center; gap: 8px; width: 100%; padding: 5px 8px; border: 0; border-radius: var(--radius-control); background: transparent; font-size: 13px; text-align: left; }
.nb:hover { background: var(--bg-hover); }
.chip { padding: 2px 9px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-primary); font-size: 12px; }
.chip:hover { border-color: var(--accent-primary); }
.chip.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
</style>
