<script setup lang="ts">
/**
 * 공통 › 예제 둘러보기 — 결론 → 예제 다섯의 카드(Property Graph 셋 · RDF 둘) → 화면 구성(바로가기). 글은 TOUR.
 * 카드의 글은 정적이고, 건수 · 대표 질문 · 실행할 질의의 번호만 지금 서버에서 읽는다(읽기만 한다 — 예제를 만들거나 지우지 않는다).
 * OCI 환경은 샘플(source=sample — 가상 회사)의 건수만 읽는다.
 */
import { computed, onMounted, ref } from 'vue'
import { ArrowRight, Milestone } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import { REL_LABEL, getEnvOverview, type EnvOverview } from '@/lib/graph'
import { getRdfExamples, getRdfMeta, type RdfExamples, type RdfMeta } from '@/lib/rdf'
import { getLiveDemos, type LiveDemo } from '@/lib/live'
import { fmtNum } from '@/lib/format'
import { RDF_EXAMPLE, TOUR, type TourCard, type TourLink, type TourStep } from '@/lib/graphCommon'
import { getQueries, getSets, type CxQuery, type CxSet } from './commonApi'
import CommonLead from './CommonLead.vue'

const emit = defineEmits<{ go: [Record<string, string>] }>()
const L = TOUR.labels

const sets = ref<Record<string, CxSet>>({})
const setsFail = ref(false)
const queries = ref<Record<string, CxQuery[]>>({})
const ov = ref<EnvOverview | null>(null)
const ovFail = ref(false)
const meta = ref<RdfMeta | null>(null)
const metaFail = ref(false)
const examples = ref<RdfExamples | null>(null)
const demos = ref<LiveDemo[] | null>(null)

onMounted(() => {
  void getSets().then((list) => { sets.value = Object.fromEntries(list.map((s) => [s.id, s])) }).catch(() => { setsFail.value = true })
  for (const c of TOUR.cards) {
    if (!c.questionKeys) continue
    void getQueries(c.id).then((list) => { queries.value = { ...queries.value, [c.id]: list } }).catch(() => { /* 정적 질문을 그대로 보인다 */ })
  }
  void getEnvOverview('sample', null).then((d) => { ov.value = d }).catch(() => { ovFail.value = true })
  void getRdfMeta().then((d) => { meta.value = d }).catch(() => { metaFail.value = true })
  void getRdfExamples().then((d) => { examples.value = d }).catch(() => { /* 정적 질문을 그대로 보인다 */ })
  void getLiveDemos().then((d) => { demos.value = d.demos ?? [] }).catch(() => { demos.value = [] })
})

interface Chip { label: string; value: string }
interface CardView { sub: string; chips: Chip[]; nodesLive: string; edgesLive: string; questions: string[]; links: TourLink[]; note: string }
const n = (v: number) => `${fmtNum(v)}${L.unit}`

/** 그래프가 있는 문서 세트 — RDF 의 데이터 고르기에 나오는 것과 같은 조건 */
const docDemo = computed(() => (demos.value ?? []).find((d) => d.kind === 'docimpact' && d.space && d.graph) ?? null)

function view(c: TourCard): CardView {
  const v: CardView = { sub: '', chips: [], nodesLive: '', edgesLive: '', questions: c.questions, links: c.links.filter((l) => !l.runKey), note: '' }
  if (c.id === 'social' || c.id === 'bank') {
    const s = sets.value[c.id]
    const qs = queries.value[c.id] ?? []
    const asked = (c.questionKeys ?? []).map((k) => qs.find((q) => q.key === k)?.question).filter((x): x is string => !!x)
    if (asked.length) v.questions = asked
    if (setsFail.value) v.note = L.fail
    if (s && !s.exists) {
      v.note = L.missing
      v.links = [{ label: TOUR.pg[0].label, query: { sub: 'pg', data: c.id, part: 'define' }, primary: true }]
    } else {
      if (s) {
        v.chips = [{ label: L.count.nodes, value: fmtNum(s.counts.nodes) }, { label: L.count.edges, value: fmtNum(s.counts.edges) }]
        v.nodesLive = s.kinds.nodes.map((k) => `${k.label} ${fmtNum(k.n)}`).join(' · ')
        v.edgesLive = s.kinds.edges.map((k) => `${k.label} ${fmtNum(k.n)}`).join(' · ')
      }
      // 실행 단추는 그 질의의 번호를 알 때만
      v.links = c.links.flatMap((l) => {
        if (!l.runKey) return [l]
        const q = qs.find((x) => x.key === l.runKey)
        return q ? [{ ...l, query: { ...l.query, run: String(q.index) } }] : []
      })
    }
  } else if (c.id === 'oci') {
    const o = ov.value
    if (ovFail.value) v.note = L.fail
    if (o) {
      v.chips = [{ label: L.count.resources, value: fmtNum(o.totals.resources) }, { label: L.count.relations, value: fmtNum(o.relations.total) }]
      v.edgesLive = [...o.relations.by_type].sort((a, b) => b.count - a.count).slice(0, 3).map((r) => `${REL_LABEL[r.rel_type] ?? r.rel_type} ${fmtNum(r.count)}`).join(' · ')
    }
  } else if (c.id === 'family') {
    const m = meta.value
    v.sub = m?.desc || RDF_EXAMPLE.desc
    if (metaFail.value) v.note = L.fail
    if (m && !m.graph) {
      v.note = L.rdfMissing
      v.links = [{ label: TOUR.rdfSteps[0].label, query: TOUR.rdfSteps[0].query, primary: true }]
    } else if (m) {
      const inf = (rb: string) => m.inferred.find((i) => i.rulebase === rb && i.exists)
      v.chips = [{ label: L.count.triples, value: n(m.triples) }]
      const rdfs = inf('RDFS')
      const owl = inf('OWLPRIME')
      if (rdfs) v.chips.push({ label: L.count.rdfs, value: n(rdfs.triples) })
      if (owl) v.chips.push({ label: L.count.owl, value: n(owl.triples) })
    }
    const asked = TOUR.familyQuestions.map((i) => examples.value?.infer.find((q) => q.index === i)?.title).filter((x): x is string => !!x)
    if (asked.length) v.questions = asked
  } else {
    const d = docDemo.value
    if (d?.space) {
      v.sub = d.label
      v.chips = [{ label: L.count.state, value: d.graph ?? '' }]
      v.links = c.links.map((l) => ({ ...l, query: { ...l.query, set: d.space as string } }))
    } else {
      v.links = []
      if (demos.value) v.note = L.docMissing
    }
  }
  return v
}
const views = computed<Record<string, CardView>>(() => Object.fromEntries(TOUR.cards.map((c) => [c.id, view(c)])))
const sections = [
  { model: 'pg', title: TOUR.pgTitle, note: TOUR.pgNote, cards: TOUR.cards.filter((c) => c.model === 'pg') },
  { model: 'rdf', title: TOUR.rdfTitle, note: TOUR.rdfNote, cards: TOUR.cards.filter((c) => c.model === 'rdf') },
]
const groups: { title: string; note: string; steps: TourStep[] }[] = [
  { title: TOUR.pgTitle, note: TOUR.pgOrderNote, steps: TOUR.pg },
  { title: TOUR.rdfTitle, note: TOUR.rdfOrderNote, steps: TOUR.rdfSteps },
]
</script>

<template>
  <div class="flex flex-col gap-5">
    <CommonLead :lead="TOUR.lead" />

    <section v-for="s in sections" :key="s.model" class="min-w-0">
      <h3 class="gc-sec-title">{{ s.title }} <span class="gc-sec-note">{{ s.note }}</span></h3>
      <div class="gc-cards" :class="s.model === 'pg' ? 'gc-cards-3' : 'gc-cards-2'">
        <article v-for="c in s.cards" :key="c.id" class="gc-ex">
          <header class="gc-ex-head">
            <Badge :tone="c.model === 'pg' ? 'primary' : 'info'">{{ c.role }}</Badge>
            <h4 class="gc-ex-name">{{ c.name }}</h4>
            <span v-if="views[c.id].sub" class="gc-ex-sub">{{ views[c.id].sub }}</span>
          </header>
          <p class="gc-ex-what">{{ c.what }}</p>
          <dl class="gc-ex-kv">
            <dt>{{ L.nodes }}</dt>
            <dd>{{ c.nodes }}<span v-if="views[c.id].nodesLive" class="gc-ex-live">{{ views[c.id].nodesLive }}</span></dd>
            <dt>{{ L.edges }}</dt>
            <dd>{{ c.edges }}<span v-if="views[c.id].edgesLive" class="gc-ex-live">{{ views[c.id].edgesLive }}</span></dd>
          </dl>
          <div class="gc-ex-q-title">{{ L.questions }}</div>
          <ul class="gc-ex-q">
            <li v-for="q in views[c.id].questions" :key="q">{{ q }}</li>
          </ul>
          <footer class="gc-ex-foot">
            <div class="gc-ex-chips">
              <span v-for="ch in views[c.id].chips" :key="ch.label" class="gc-ex-chip"><span class="gc-ex-chip-label">{{ ch.label }}</span><span class="gc-ex-chip-value">{{ ch.value }}</span></span>
              <span v-if="views[c.id].note" class="gc-ex-note">{{ views[c.id].note }}</span>
            </div>
            <div class="gc-ex-links">
              <Button v-for="l in views[c.id].links" :key="l.label" :variant="l.primary ? 'secondary' : 'ghost'" size="sm" :aria-label="`${c.name} ${l.label}`" @click="emit('go', l.query)">
                {{ l.label }} <ArrowRight :size="14" :stroke-width="1.75" />
              </Button>
            </div>
          </footer>
        </article>
      </div>
    </section>

    <div class="gc-tour-notes">
      <p>{{ TOUR.courseNote }}</p>
      <p>{{ TOUR.sourceNote }}</p>
    </div>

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
.gc-sec-title { margin: 0 0 10px; font-size: 15px; font-weight: 600; color: var(--text-primary); }
.gc-sec-note { margin-left: 8px; font-size: 12px; font-weight: 400; color: var(--text-muted); }
.gc-sub-title { margin: 0 0 8px; font-size: 14px; font-weight: 600; color: var(--text-primary); }
.gc-sub-note { margin-left: 8px; font-size: 12px; font-weight: 400; color: var(--text-muted); }

.gc-cards { display: grid; grid-template-columns: minmax(0, 1fr); gap: 14px; }
@media (min-width: 1100px) {
  .gc-cards-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .gc-cards-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
.gc-ex {
  display: flex; flex-direction: column; min-width: 0; padding: 16px 18px;
  background: var(--bg-elevated); border: 1px solid var(--border-default); border-radius: var(--radius-card); box-shadow: var(--shadow-card);
}
.gc-ex-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; }
.gc-ex-name { margin: 0; font-size: 17px; font-weight: 600; color: var(--text-primary); }
.gc-ex-sub { font-size: 12px; color: var(--text-muted); }
.gc-ex-what { margin: 8px 0 0; font-size: 13.5px; line-height: 1.6; color: var(--text-secondary); }
.gc-ex-kv { margin: 12px 0 0; display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 6px 12px; font-size: 13px; }
.gc-ex-kv dt { color: var(--text-muted); white-space: nowrap; }
.gc-ex-kv dd { margin: 0; color: var(--text-primary); line-height: 1.5; }
.gc-ex-live { display: block; font-family: var(--font-mono); font-size: 11.5px; color: var(--text-muted); }
.gc-ex-q-title { margin-top: 12px; font-size: 12px; color: var(--text-muted); }
.gc-ex-q { list-style: none; margin: 4px 0 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
.gc-ex-q li { padding-left: 10px; border-left: 2px solid var(--accent-primary); font-size: 13.5px; line-height: 1.5; color: var(--text-primary); }
.gc-ex-foot { margin-top: auto; padding-top: 14px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
.gc-ex-chips { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.gc-ex-chip { display: inline-flex; align-items: baseline; gap: 6px; padding: 3px 9px; border-radius: 999px; background: var(--bg-surface); border: 1px solid var(--border-default); font-size: 12px; }
.gc-ex-chip-label { color: var(--text-muted); }
.gc-ex-chip-value { font-family: var(--font-mono); font-weight: 600; color: var(--text-primary); }
.gc-ex-note { font-size: 12px; color: var(--text-muted); }
.gc-ex-links { display: flex; flex-wrap: wrap; gap: 6px; margin-left: auto; }

.gc-tour-notes { display: flex; flex-direction: column; gap: 4px; }
.gc-tour-notes p { margin: 0; font-size: 12px; line-height: 1.6; color: var(--text-muted); }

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
