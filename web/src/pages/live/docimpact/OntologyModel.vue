<script setup lang="ts">
/** 온톨로지 모델 — 도식(클래스 · 프로퍼티)과 고른 것의 상세, 프로퍼티 목록, 프로퍼티 체인, 공리. 건수는 RDF 그래프에서 센다. */
import { computed, ref, watch } from 'vue'
import { ArrowRight, GitBranch, Link2, Network, Sigma } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import { errorMessage } from '@/lib/api'
import { fmtNum } from '@/lib/format'
import { getOntology, type Ontology, type OntoRelation } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import OntologyDiagram from './OntologyDiagram.vue'

const props = defineProps<{ store: DocImpactStore }>()
const s = props.store
const model = ref<Ontology | null>(null)
const error = ref('')
watch(() => s.info?.graph.built_at, async () => {
  try { model.value = await getOntology(s.space); error.value = '' } catch (e) { error.value = errorMessage(e, '온톨로지 모델을 조회하지 못했습니다.') }
}, { immediate: true })

const selected = ref('Provision')
const classes = computed(() => Object.fromEntries((model.value?.classes ?? []).map((c) => [c.name, c])))
const rels = computed(() => Object.fromEntries((model.value?.relations ?? []).map((r) => [r.name, r])))
const cls = computed(() => classes.value[selected.value] ?? null)
const rel = computed(() => rels.value[selected.value] ?? null)
const end = (name: string) => classes.value[name]?.label ?? name            // 클래스가 아니면 자료형(코드 · 숫자 …)
const children = (name: string) => (model.value?.relations ?? []).filter((r) => r.parent === name)
const below = (name: string): OntoRelation[] => children(name).flatMap((r) => [r, ...below(r.name)])
const depth = (r: OntoRelation, top = ''): number => (r.parent && r.parent !== top && rels.value[r.parent] ? 1 + depth(rels.value[r.parent], top) : 0)
const subclasses = computed(() => (model.value?.classes ?? []).filter((c) => c.parent === selected.value && c.count))
const near = computed(() => (model.value?.relations ?? []).filter((r) => (r.subject === selected.value || r.object === selected.value) && (r.asserted || r.inferred) && !depth(r)))
const chainsOf = (name: string) => (model.value?.chains ?? []).filter((c) => c.result === name)

type Source = 'all' | 'asserted' | 'inferred'
const source = ref<Source>('all')
const listed = computed(() => {
  const all = model.value?.relations ?? []
  const tree = (parent: string): OntoRelation[] => all.filter((r) => (r.parent || '') === parent).flatMap((r) => [r, ...tree(r.name)])
  return tree('').filter((r) => source.value === 'all' || (source.value === 'asserted' ? r.layer !== 'INF' : r.inferred > 0))
})
const n = (v: number) => (v ? fmtNum(v) : '—')
</script>

<template>
  <Card v-if="error"><p class="m-0 text-sm" style="color: var(--accent-negative);">{{ error }}</p></Card>
  <Card v-else-if="!model"><LoadingBlock label="온톨로지 모델 조회 중" /></Card>
  <div v-else class="flex flex-col gap-5">
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <Card class="lg:col-span-8 min-w-0" title="클래스와 프로퍼티" :icon="Network">
        <template #actions>
          <span class="key"><i class="solid"></i>적재</span><span class="key"><i class="dash"></i>추론</span>
        </template>
        <OntologyDiagram :model="model" :selected="selected" @select="(v: string) => (selected = v)" />
      </Card>

      <Card class="lg:col-span-4 min-w-0">
        <template v-if="cls">
          <div class="flex items-center gap-2"><h3>{{ cls.label }}</h3><Badge>클래스</Badge></div>
          <code>:{{ cls.name }}</code>
          <dl><dt>인스턴스</dt><dd>{{ fmtNum(cls.count) }}</dd></dl>
          <template v-if="subclasses.length"><h4>하위 클래스</h4><div class="flex flex-wrap gap-1.5"><span v-for="c in subclasses" :key="c.name" class="chip">{{ c.label }}<b>{{ fmtNum(c.count) }}</b></span></div></template>
          <h4>프로퍼티</h4>
          <table>
            <tbody>
              <tr v-for="r in near" :key="r.name" @click="selected = r.name"><td><button type="button" class="ref">{{ r.label }}</button></td><td class="to">{{ r.subject === selected ? `→ ${end(r.object)}` : `← ${end(r.subject)}` }}</td><td class="num">{{ fmtNum(r.asserted + r.inferred) }}</td></tr>
            </tbody>
          </table>
        </template>
        <template v-else-if="rel">
          <div class="flex items-center gap-2"><h3>{{ rel.label }}</h3><Badge :tone="rel.layer === 'INF' ? 'info' : rel.layer === 'LLM' ? 'warm' : 'default'">{{ rel.layer_label }}</Badge></div>
          <code>:{{ rel.name }}</code>
          <dl>
            <dt>주어 → 목적어</dt><dd>{{ end(rel.subject) }} → {{ end(rel.object) }}</dd>
            <template v-if="rel.note"><dt>정의</dt><dd>{{ rel.note }}</dd></template>
            <template v-if="rel.parent"><dt>상위 프로퍼티</dt><dd><button type="button" class="ref" @click="selected = rel!.parent">{{ rels[rel.parent]?.label }}</button></dd></template>
            <dt>적재</dt><dd>{{ n(rel.asserted) }}<template v-if="rel.llm"> (LLM 추출 {{ fmtNum(rel.llm) }})</template></dd>
            <dt>추론</dt><dd>{{ n(rel.inferred) }}</dd>
          </dl>
          <template v-if="chainsOf(rel.name).length"><h4>프로퍼티 체인</h4><p v-for="(c, i) in chainsOf(rel.name)" :key="i" class="chain">{{ c.steps.map((x) => x.label).join(' ∘ ') }}</p></template>
          <template v-if="below(rel.name).length">
            <h4>하위 프로퍼티</h4>
            <table>
              <tbody>
                <tr v-for="r in below(rel.name)" :key="r.name" @click="selected = r.name"><td :style="{ paddingLeft: `${depth(r, rel.name) * 14}px` }"><button type="button" class="ref">{{ r.label }}</button></td><td class="to">{{ r.layer === 'INF' ? '추론' : r.layer === 'LLM' ? 'LLM 추출' : '적재' }}</td><td class="num">{{ n(r.asserted + r.inferred) }}</td></tr>
              </tbody>
            </table>
          </template>
        </template>
      </Card>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <Card class="lg:col-span-7 min-w-0" title="프로퍼티 체인" subtitle="owl:propertyChainAxiom" :icon="Link2">
        <table class="chains">
          <thead><tr><th>체인</th><th></th><th>추론 프로퍼티</th><th class="num">추론</th></tr></thead>
          <tbody>
            <tr v-for="(c, i) in model.chains" :key="i"><td><template v-for="(x, k) in c.steps" :key="k"><span v-if="k" class="op">∘</span><button type="button" class="ref" :title="`:${x.name}`" @click="selected = x.name">{{ x.label }}</button></template></td><td><ArrowRight :size="13" :stroke-width="1.75" style="color: var(--text-muted);" /></td><td><button type="button" class="ref strong" :title="`:${c.result}`" @click="selected = c.result">{{ c.result_label }}</button></td><td class="num">{{ n(c.inferred) }}</td></tr>
          </tbody>
        </table>
      </Card>
      <Card class="lg:col-span-5 min-w-0" title="공리" :subtitle="`${model.rulebase} · 온톨로지 버전 ${model.version}`" :icon="Sigma">
        <dl v-for="a in model.axioms" :key="a.type" class="axiom"><dt>{{ a.label }}<code>owl:{{ a.type }}</code></dt><dd><span v-for="o in a.of" :key="o.name" class="chip" :title="`:${o.name}`">{{ o.label }}</span></dd></dl>
      </Card>
    </div>

    <Card title="프로퍼티 목록" :subtitle="`${listed.length}개`" :icon="GitBranch">
      <template #actions><Segmented size="sm" :options="[{ value: 'all', label: '전체' }, { value: 'asserted', label: '적재' }, { value: 'inferred', label: '추론' }]" :model-value="source" @update:model-value="(v: string) => (source = v as Source)" /></template>
      <div class="scroll">
        <table class="props">
          <thead><tr><th>프로퍼티</th><th>이름</th><th>주어 → 목적어</th><th>구분</th><th>정의</th><th class="num">적재</th><th class="num">LLM 추출</th><th class="num">추론</th></tr></thead>
          <tbody>
            <tr v-for="r in listed" :key="r.name" :class="{ on: selected === r.name }" @click="selected = r.name">
              <td class="nw" :style="{ paddingLeft: `${10 + depth(r) * 16}px` }">{{ r.label }}</td><td><code>:{{ r.name }}</code></td><td class="nw to">{{ end(r.subject) }} → {{ end(r.object) }}</td><td class="nw">{{ r.layer_label }}</td><td class="to">{{ r.note }}</td><td class="num">{{ n(r.asserted) }}</td><td class="num">{{ n(r.llm) }}</td><td class="num">{{ n(r.inferred) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </Card>
  </div>
</template>

<style scoped>
.key { display: inline-flex; align-items: center; gap: 6px; margin-left: 14px; font-size: 12.5px; color: var(--text-secondary); font-variant-numeric: tabular-nums; }
.key i { width: 22px; border-top: 1.6px solid var(--text-secondary); }
.key i.dash { border-top-style: dashed; }
h3 { margin: 0; font-size: 17px; font-weight: 600; color: var(--text-primary); }
h4 { margin: 18px 0 6px; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); }
code { font-family: var(--font-mono); font-size: 12px; color: var(--text-muted); }
dl { display: grid; grid-template-columns: auto 1fr; gap: 5px 14px; margin: 12px 0 0; font-size: 13.5px; }
dt { color: var(--text-secondary); font-size: 12.5px; line-height: 1.7; white-space: nowrap; }
dd { margin: 0; color: var(--text-primary); }
.chip { display: inline-flex; gap: 5px; padding: 2px 9px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); font-size: 12.5px; color: var(--text-primary); }
.chip b { font-weight: 500; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.chain { margin: 0; font-size: 13px; color: var(--text-primary); line-height: 1.7; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { padding: 6px 10px; text-align: left; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); border-bottom: 1px solid var(--border-strong); white-space: nowrap; }
td { padding: 6px 10px 6px 0; border-bottom: 1px solid var(--border-default); color: var(--text-primary); vertical-align: top; line-height: 1.55; }
.props td, .chains td { padding: 6px 10px; }
.scroll { max-height: 620px; overflow: auto; }
.props { min-width: 980px; }
.props th { position: sticky; top: 0; background: var(--bg-elevated); }
.props tr { cursor: pointer; }
.props tbody tr:hover td { background: var(--bg-hover); }
.props tr.on td { background: var(--accent-primary-soft); }
.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.nw { white-space: nowrap; }
.to { color: var(--text-secondary); }
.op { margin: 0 6px; color: var(--text-muted); }
.ref { padding: 0; border: none; background: transparent; font-size: 13px; color: var(--text-primary); text-align: left; }
.ref:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.ref.strong { font-weight: 600; }
.axiom + .axiom { margin-top: 14px; }
.axiom { grid-template-columns: 160px 1fr; }
.axiom dt code { display: block; font-size: 11px; line-height: 1.3; white-space: normal; }
.axiom dd { display: flex; flex-wrap: wrap; align-items: flex-start; align-content: flex-start; gap: 6px; }
</style>
