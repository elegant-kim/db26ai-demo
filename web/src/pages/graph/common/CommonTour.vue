<script setup lang="ts">
/**
 * 공통 › 예제 둘러보기 — 결론 → 샘플 환경의 건수 → 「쓴다」 관계의 그림 → RDF 기본 예제 → 보는 순서(바로가기). 글은 TOUR.
 * 건수와 그림은 지금 DB 의 샘플 환경에서 읽는다(source=sample — 가상 회사). 읽기만 한다.
 */
import { computed, onMounted, ref } from 'vue'
import { ArrowRight, Boxes, Map as MapIcon, Milestone, Share2 } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Stat from '@/components/ui/Stat.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { REL_LABEL, getEnvOverview, getGraphFull, type EnvGraphData, type EnvOverview } from '@/lib/graph'
import { getRdfMeta, type RdfMeta } from '@/lib/rdf'
import { fmtNum } from '@/lib/format'
import { RDF_EXAMPLE, TOUR, type TourStep } from '@/lib/graphCommon'
import CommonLead from './CommonLead.vue'
import CommonFigure from './CommonFigure.vue'
import FigUses from './FigUses.vue'

const emit = defineEmits<{ go: [Record<string, string>] }>()

const ov = ref<EnvOverview | null>(null)
const ovFail = ref(false)
const full = ref<EnvGraphData | null>(null)
const fullFail = ref(false)
const meta = ref<RdfMeta | null>(null)
const metaFail = ref(false)

onMounted(() => {
  void getEnvOverview('sample', null).then((d) => { ov.value = d }).catch(() => { ovFail.value = true })
  void getGraphFull('sample', null, { include_system: false, include_compartment: false }).then((d) => { full.value = d }).catch(() => { fullFail.value = true })
  void getRdfMeta().then((d) => { meta.value = d }).catch(() => { metaFail.value = true })
})

const e = TOUR.env
const stats = computed(() => {
  const o = ov.value
  if (!o) return []
  return [
    { label: e.stats.resources, value: fmtNum(o.totals.resources), hint: e.hints.resources },
    { label: e.stats.relations, value: fmtNum(o.relations.total), hint: e.hints.relations },
    { label: e.stats.projects, value: fmtNum(o.projects.length), hint: e.hints.projects },
    { label: e.stats.types, value: fmtNum(o.totals.types), hint: e.hints.types },
  ]
})
const relMax = computed(() => Math.max(1, ...(ov.value?.relations.by_type ?? []).map((r) => r.count)))
const projectNames = computed<Record<string, string>>(() => Object.fromEntries((ov.value?.projects ?? []).map((p) => [p.project_key, p.name])))

const inferred = (rb: string) => meta.value?.inferred.find((i) => i.rulebase === rb)
const rdfStats = computed(() => {
  const m = meta.value
  if (!m || !m.graph) return []
  return [
    { label: TOUR.rdf.stats.triples, value: m.triples },
    { label: TOUR.rdf.stats.rdfs, value: inferred('RDFS')?.triples ?? null },
    { label: TOUR.rdf.stats.owl, value: inferred('OWLPRIME')?.triples ?? null },
  ].filter((s) => s.value !== null && s.value !== undefined)
})
const groups: { title: string; note: string; steps: TourStep[] }[] = [
  { title: TOUR.pgTitle, note: TOUR.pgNote, steps: TOUR.pg },
  { title: TOUR.rdfTitle, note: RDF_EXAMPLE.desc, steps: TOUR.rdfSteps },
]
</script>

<template>
  <div class="flex flex-col gap-5">
    <CommonLead :lead="TOUR.lead" />

    <Card :title="e.title" :subtitle="e.subtitle" :icon="Boxes">
      <LoadingBlock v-if="!ov && !ovFail" />
      <p v-if="ovFail" class="gc-caption">{{ e.fail }}</p>
      <template v-if="ov">
        <div class="grid grid-cols-2 xl:grid-cols-4 gap-3">
          <Stat v-for="s in stats" :key="s.label" :label="s.label" :value="s.value" :hint="s.hint" />
        </div>
        <div class="grid grid-cols-1 xl:grid-cols-2 gap-x-8 gap-y-5 mt-5">
          <section class="min-w-0">
            <h4 class="gc-sub-title">{{ e.projectsTitle }}</h4>
            <ul class="gc-bars">
              <li v-for="p in ov.projects" :key="p.project_key">
                <span class="gc-bar-name">{{ p.name }}</span>
                <span class="gc-bar-track"><span class="gc-bar-fill" :style="{ width: `${(p.resources / Math.max(1, ov.totals.resources)) * 100}%` }"></span></span>
                <span class="gc-bar-num">{{ fmtNum(p.resources) }}</span>
              </li>
            </ul>
          </section>
          <section class="min-w-0">
            <h4 class="gc-sub-title">{{ e.relationsTitle }}</h4>
            <ul class="gc-bars">
              <li v-for="r in ov.relations.by_type" :key="r.rel_type">
                <span class="gc-bar-name"><code>{{ r.rel_type }}</code> <span class="gc-bar-ko">{{ REL_LABEL[r.rel_type] ?? '' }}</span></span>
                <span class="gc-bar-track"><span class="gc-bar-fill" :style="{ width: `${(r.count / relMax) * 100}%` }"></span></span>
                <span class="gc-bar-num">{{ fmtNum(r.count) }}</span>
              </li>
            </ul>
          </section>
        </div>
      </template>
    </Card>

    <Card :title="TOUR.map.title" :subtitle="TOUR.map.subtitle" :icon="MapIcon">
      <template #actions>
        <Button variant="secondary" size="sm" @click="emit('go', { sub: 'pg', part: 'explore' })">{{ TOUR.pg[1].label }} <ArrowRight :size="14" :stroke-width="1.75" /></Button>
      </template>
      <LoadingBlock v-if="!full && !fullFail" />
      <p v-if="fullFail" class="gc-caption">{{ TOUR.map.fail }}</p>
      <CommonFigure v-if="full" :caption="TOUR.map.caption">
        <FigUses :nodes="full.nodes" :edges="full.edges" :rel="TOUR.map.rel" :label="TOUR.map.aria" :project-names="projectNames" />
      </CommonFigure>
    </Card>

    <Card :title="TOUR.rdf.title" :subtitle="RDF_EXAMPLE.desc" :icon="Share2">
      <template #actions>
        <Button variant="secondary" size="sm" @click="emit('go', { sub: 'rdf', part: 'define' })">RDF › {{ TOUR.rdfSteps[0].label }} <ArrowRight :size="14" :stroke-width="1.75" /></Button>
      </template>
      <LoadingBlock v-if="!meta && !metaFail" />
      <p v-if="metaFail" class="gc-caption">{{ TOUR.rdf.fail }}</p>
      <template v-if="meta">
        <div v-if="rdfStats.length" class="grid grid-cols-3 gap-3">
          <Stat v-for="s in rdfStats" :key="s.label" :label="s.label" :value="`${fmtNum(s.value as number)}건`" size="md" />
        </div>
        <p v-else class="gc-caption" style="margin-top: 0;">{{ TOUR.rdf.missing }}</p>
        <p class="gc-caption">{{ TOUR.rdf.more }}</p>
      </template>
    </Card>

    <Card :title="TOUR.orderTitle" :subtitle="TOUR.orderSubtitle" :icon="Milestone">
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-x-8 gap-y-6">
        <section v-for="g in groups" :key="g.title" class="min-w-0">
          <h4 class="gc-sub-title">{{ g.title }} <span class="gc-sub-note">{{ g.note }}</span></h4>
          <ol class="gc-order">
            <li v-for="(s, i) in g.steps" :key="s.label">
              <span class="gc-order-no" aria-hidden="true">{{ i + 1 }}</span>
              <div class="min-w-0 flex-1">
                <div class="gc-order-label">{{ s.label }}</div>
                <div class="gc-order-body">{{ s.body }}</div>
              </div>
              <Button variant="secondary" size="sm" :aria-label="`${g.title} ${s.label} ${TOUR.open}`" @click="emit('go', s.query)">{{ TOUR.open }} <ArrowRight :size="14" :stroke-width="1.75" /></Button>
            </li>
          </ol>
        </section>
      </div>
    </Card>
  </div>
</template>

<style scoped>
.gc-caption { margin: 10px 0 0; font-size: 12px; line-height: 1.6; color: var(--text-muted); }
.gc-sub-title { margin: 0 0 8px; font-size: 14px; font-weight: 600; color: var(--text-primary); }
.gc-sub-note { margin-left: 8px; font-size: 12px; font-weight: 400; color: var(--text-muted); }

.gc-bars { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.gc-bars li { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 6fr) 36px; align-items: center; gap: 10px; font-size: 13px; }
.gc-bar-name { color: var(--text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gc-bar-name code { font-family: var(--font-mono); font-size: 12px; }
.gc-bar-ko { font-size: 12px; color: var(--text-muted); }
.gc-bar-track { height: 8px; border-radius: 999px; background: var(--bg-surface); border: 1px solid var(--border-default); overflow: hidden; }
.gc-bar-fill { display: block; height: 100%; border-radius: 999px; background: var(--accent-primary); min-width: 2px; }
.gc-bar-num { text-align: right; font-family: var(--font-mono); font-size: 12px; color: var(--text-secondary); }

.gc-order { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.gc-order li { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-bottom: 1px solid var(--border-default); }
.gc-order li:last-child { border-bottom: 0; }
.gc-order-no {
  flex: none; width: 22px; height: 22px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 600; background: var(--accent-primary-soft); color: var(--accent-primary);
}
.gc-order-label { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.gc-order-body { margin-top: 1px; font-size: 13px; line-height: 1.55; color: var(--text-secondary); }
</style>
