<script setup lang="ts">
/**
 * 공통 › Oracle 의 그래프 — 결론 → 버전 · 표준 → 사용 순서(실제 문장) → 무엇이 다른가(표 + 실측 둘) → 알아 둘 것. 글은 ORACLE.
 * 문장은 이 앱의 대학 수강 예제 · RDF 기본 예제의 것을 읽어 온다(읽기만 — 만들거나 지우거나 실행하는 호출은 없다).
 */
import { computed, onMounted, ref } from 'vue'
import { ArrowRight, Combine, ListOrdered, MessageSquareText, RefreshCw, Scale, TriangleAlert } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import Stat from '@/components/ui/Stat.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { getRdfMeta } from '@/lib/rdf'
import { BASIS_LABEL, EXAMPLE, ORACLE, SEM_MATCH_SHAPE, TX_PROBE_SQL, type MiniTable, type Note } from '@/lib/graphCommon'
import { getQueries, getSets } from './commonApi'
import CommonLead from './CommonLead.vue'
import CommonFigure from './CommonFigure.vue'
import CommonCompare from './CommonCompare.vue'
import CommonMiniTable from './CommonMiniTable.vue'
import CommonText from './CommonText.vue'
import CommonStepCode, { type StepCode } from './CommonStepCode.vue'

const emit = defineEmits<{ go: [Record<string, string>] }>()
const u = ORACLE.use
const one = ORACLE.one

const pgLoading = ref(true)
const rdfLoading = ref(true)
const ddl = ref('')
const pgq = ref('')
const oneSql = ref('')
const rdfSql = ref<Record<string, string>>({})

onMounted(() => {
  void Promise.allSettled([
    getSets().then((sets) => { ddl.value = sets.find((x) => x.id === EXAMPLE.set)?.ddl ?? '' }),
    getQueries(EXAMPLE.set).then((list) => {
      pgq.value = list.find((q) => q.key === u.pgQueryKey)?.pgq ?? ''
      oneSql.value = list.find((q) => q.key === one.key)?.pgq ?? ''
    }),
  ]).finally(() => { pgLoading.value = false })
  void getRdfMeta()
    .then((m) => { rdfSql.value = Object.fromEntries((m.statements ?? []).map((s) => [s.key, s.sql])) })
    .catch(() => { rdfSql.value = {} })
    .finally(() => { rdfLoading.value = false })
})

const code = (c: string, label: string, lang: StepCode['lang'] = 'sql'): StepCode | undefined => (c ? { code: c, label, lang } : undefined)
const pgCodes = computed<Record<string, StepCode | undefined>>(() => ({
  ddl: code(ddl.value, u.pgLiveLabel),
  query: code(pgq.value, u.pgQueryLabel),
}))
const rdfCodes = computed<Record<string, StepCode | undefined>>(() => ({
  network: code(rdfSql.value.network ?? '', u.rdfLiveLabel),
  graph: code(rdfSql.value.graph ?? '', u.rdfLiveLabel),
  insert: code(rdfSql.value.insert ?? '', u.rdfLiveLabel),
  rdfs: code(rdfSql.value.rdfs ?? '', u.rdfLiveLabel),
  match: code(SEM_MATCH_SHAPE, u.matchLabel),
}))
const oneResult: MiniTable = { caption: one.resultLabel, head: one.resultHead, rows: one.result }
const tone = (n: Note) => (n.basis === 'measured' ? 'warm' : 'info')
</script>

<template>
  <div class="flex flex-col gap-5">
    <CommonLead :lead="ORACLE.lead" />

    <div>
      <div class="grid grid-cols-2 xl:grid-cols-4 gap-3">
        <Stat v-for="f in ORACLE.facts" :key="f.label" :label="f.label" :value="f.value" :hint="f.note" size="md" />
      </div>
      <p class="gc-caption">{{ ORACLE.factsNote }}</p>
    </div>

    <Card :title="u.title" :subtitle="u.subtitle" :icon="ListOrdered">
      <div class="flex flex-col gap-6">
        <CommonStepCode :title="u.pgTitle" :steps="u.pg" :codes="pgCodes" :loading="pgLoading" :fail="u.pgFail" />
        <CommonStepCode :title="u.rdfTitle" :steps="u.rdf" :codes="rdfCodes" :loading="rdfLoading" :fail="u.rdfFail" />
      </div>
      <p class="gc-caption">{{ u.caption }}</p>
    </Card>

    <Card :title="ORACLE.diff.title" :subtitle="ORACLE.diff.subtitle" :icon="Scale">
      <CommonCompare :data="ORACLE.diff.table" :accent="1" />
    </Card>

    <Card :title="one.title" :subtitle="one.subtitle" :icon="Combine">
      <template #actions><Badge tone="warm">{{ BASIS_LABEL.measured }}</Badge></template>
      <p class="gc-one-q">{{ one.question }}</p>
      <ul class="gc-one-parts">
        <li v-for="p in one.parts" :key="p.tag">
          <code class="gc-one-tag">{{ p.tag }}</code>
          <span class="gc-one-label">{{ p.label }}</span>
          <span class="gc-one-body">{{ p.body }}</span>
        </li>
      </ul>
      <div class="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start mt-4">
        <div class="xl:col-span-2 min-w-0">
          <LoadingBlock v-if="pgLoading && !oneSql" />
          <SqlBlock v-else-if="oneSql" :code="oneSql" :label="one.sqlLabel" max-height="360px" />
          <p v-else class="gc-fail">{{ one.fail }}</p>
        </div>
        <div class="min-w-0">
          <CommonMiniTable :table="oneResult" :empty="one.empty" />
          <p class="gc-caption"><CommonText :text="one.resultNote" /></p>
        </div>
      </div>
      <p class="gc-caption">{{ one.note }}</p>
    </Card>

    <Card :title="ORACLE.tx.title" :subtitle="ORACLE.tx.subtitle" :icon="RefreshCw">
      <template #actions><Badge tone="warm">{{ BASIS_LABEL.measured }}</Badge></template>
      <CommonFigure :caption="ORACLE.tx.caption">
        <div class="gc-tx" role="img" :aria-label="ORACLE.tx.aria">
          <template v-for="(s, i) in ORACLE.tx.steps" :key="s.label">
            <div v-if="i > 0" class="gc-tx-arrow" aria-hidden="true"><ArrowRight :size="20" :stroke-width="1.75" /></div>
            <div class="gc-tx-step" :class="{ 'gc-tx-hit': i === 1 }">
              <div class="gc-tx-label">{{ s.label }}</div>
              <div class="gc-tx-value">{{ s.value }}</div>
              <div class="gc-tx-body">{{ s.body }}</div>
            </div>
          </template>
        </div>
      </CommonFigure>
      <div class="mt-3"><SqlBlock :code="TX_PROBE_SQL" :label="ORACLE.tx.sqlLabel" max-height="240px" /></div>
      <p class="gc-caption">{{ ORACLE.tx.note }}</p>
    </Card>

    <div class="gc-ai">
      <MessageSquareText :size="18" :stroke-width="1.75" class="gc-ai-icon" aria-hidden="true" />
      <div class="min-w-0 flex-1">
        <span class="gc-ai-title">{{ ORACLE.selectAi.title }}</span>
        <span class="gc-ai-body">{{ ORACLE.selectAi.body }}</span>
      </div>
      <Button variant="secondary" size="sm" @click="emit('go', ORACLE.selectAi.goQuery)">{{ ORACLE.selectAi.go }} <ArrowRight :size="14" :stroke-width="1.75" /></Button>
    </div>

    <Card :title="ORACLE.notes.title" :subtitle="ORACLE.notes.subtitle" :icon="TriangleAlert">
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-x-6 gap-y-5">
        <section v-for="col in [{ t: ORACLE.notes.pgTitle, list: ORACLE.notes.pg }, { t: ORACLE.notes.rdfTitle, list: ORACLE.notes.rdf }]" :key="col.t" class="min-w-0">
          <h4 class="gc-sub-title">{{ col.t }}</h4>
          <ul class="gc-notes">
            <li v-for="n in col.list" :key="n.title">
              <div class="gc-note-head"><span class="gc-note-title">{{ n.title }}</span><Badge :tone="tone(n)">{{ BASIS_LABEL[n.basis] }}</Badge></div>
              <div class="gc-note-body"><CommonText :text="n.body" /></div>
            </li>
          </ul>
        </section>
      </div>
      <p class="gc-caption">{{ ORACLE.notes.foot }}</p>
    </Card>
  </div>
</template>

<style scoped>
.gc-caption { margin: 10px 0 0; font-size: 12px; line-height: 1.6; color: var(--text-muted); }
.gc-sub-title { margin: 0 0 8px; font-size: 14px; font-weight: 600; color: var(--text-primary); }

.gc-one-parts { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 8px; }
.gc-one-parts li { padding: 8px 12px; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-surface); min-width: 0; }
.gc-one-tag { display: inline-block; font-family: var(--font-mono); font-size: 11.5px; font-weight: 600; padding: 1px 6px; border-radius: 4px; background: var(--accent-primary-soft); color: var(--accent-primary); }
.gc-one-label { margin-left: 8px; font-size: 13px; font-weight: 600; color: var(--text-primary); }
.gc-one-body { display: block; margin-top: 4px; font-size: 12.5px; line-height: 1.5; color: var(--text-secondary); }
.gc-one-q { margin: 0 0 10px; font-size: 14px; font-weight: 600; line-height: 1.5; color: var(--text-primary); }
.gc-fail { margin: 0; padding: 14px; font-size: 13px; color: var(--text-muted); border: 1px dashed var(--border-strong); border-radius: var(--radius-control); }

.gc-tx { display: flex; flex-wrap: wrap; align-items: stretch; justify-content: center; gap: 10px; }
.gc-tx-step { flex: 1 1 200px; max-width: 300px; padding: 12px 16px; border-radius: var(--radius-control); background: var(--bg-elevated); border: 1px solid var(--border-strong); }
.gc-tx-hit { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.gc-tx-label { font-size: 12px; font-weight: 600; color: var(--text-secondary); }
.gc-tx-value { margin-top: 2px; font-size: 26px; font-weight: 700; line-height: 1.2; color: var(--text-primary); }
.gc-tx-hit .gc-tx-value { color: var(--accent-primary); }
.gc-tx-body { margin-top: 2px; font-size: 12.5px; color: var(--text-secondary); }
.gc-tx-arrow { flex: none; display: flex; align-items: center; color: var(--text-muted); }

.gc-ai { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding: 12px 16px; border: 1px solid var(--border-default); border-radius: var(--radius-card); background: var(--bg-elevated); }
.gc-ai-icon { flex: none; color: var(--accent-primary); }
.gc-ai-title { margin-right: 10px; font-size: 14px; font-weight: 600; color: var(--text-primary); }
.gc-ai-body { font-size: 13px; line-height: 1.6; color: var(--text-secondary); }

.gc-notes { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.gc-notes li { padding: 10px 0; border-bottom: 1px solid var(--border-default); }
.gc-notes li:first-child { padding-top: 2px; }
.gc-notes li:last-child { border-bottom: 0; }
.gc-note-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
.gc-note-title { font-size: 14px; font-weight: 600; line-height: 1.5; color: var(--text-primary); }
.gc-note-body { margin-top: 2px; font-size: 13px; line-height: 1.6; color: var(--text-secondary); }
</style>
