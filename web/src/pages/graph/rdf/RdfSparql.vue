<script setup lang="ts">
/**
 * RDF › SPARQL — 예시 또는 직접 쓴 질의(SELECT · ASK 만)를 SQL 안에서 SEM_MATCH 로 실행한다.
 * 추론 그래프를 붙일지 고르고, 그 SPARQL 이 DB 안에서 바뀐 SQL(SEM_APIS.SPARQL_TO_SQL)도 펼쳐 본다. ⌘Enter = 실행.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { TerminalSquare, Play, AlertTriangle } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Toggle from '@/components/ui/Toggle.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import { errorMessage } from '@/lib/api'
import { fmtMs } from '@/lib/format'
import { RULE_LABEL, rdfSparql, type RdfRulebase, type RdfSparqlResult } from '@/lib/rdf'
import { useRdfStore } from '@/stores/rdf'
import RdfTermTable from './RdfTermTable.vue'

const r = useRdfStore()
const route = useRoute()
const text = ref('')
const rulebase = ref<RdfRulebase>('')
const translate = ref(false)
const busy = ref(false)
const error = ref('')
const result = ref<RdfSparqlResult | null>(null)
const examples = computed(() => r.examples?.sparql ?? [])
const RULES = (['', 'RDFS', 'OWLPRIME'] as RdfRulebase[]).map((v) => ({ value: v || 'none', label: RULE_LABEL[v] }))

function pick(i: number, andRun = true) {
  const e = examples.value[i]
  if (!e) return
  text.value = e.sparql; rulebase.value = e.rulebase
  if (andRun) void run()
}
async function run() {
  if (busy.value || !text.value.trim()) return
  busy.value = true; error.value = ''
  try { result.value = await rdfSparql(text.value, rulebase.value, translate.value) } catch (e) { result.value = null; error.value = errorMessage(e, 'SPARQL 을 실행하지 못했습니다.') }
  busy.value = false
}
function onKey(e: KeyboardEvent) { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); void run() } }
function seed() { if (!text.value && examples.value.length) pick(1, route.query.run !== undefined && !!r.meta?.ready) }
onMounted(seed)
watch(examples, seed)
watch(() => r.rev, () => { result.value = null })
</script>

<template>
  <Card title="SPARQL" subtitle="RDF 의 질의 언어 — 이 DB 에서는 SQL 안의 표 함수 SEM_MATCH 로 실행합니다" :icon="TerminalSquare">
    <div class="flex flex-wrap items-center gap-1.5 text-xs mb-3">
      <span class="mr-1" style="color: var(--text-muted);">예시</span>
      <button v-for="(e, i) in examples" :key="e.title" type="button" class="chip" :disabled="busy" @click="pick(i)">{{ e.title }}</button>
    </div>
    <textarea v-model="text" class="q" rows="4" spellcheck="false" maxlength="4000" placeholder="SELECT ?s ?p ?o WHERE { ?s ?p ?o } LIMIT 20" @keydown="onKey"></textarea>
    <div class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
      <Segmented :options="RULES" :model-value="rulebase || 'none'" @update:model-value="(v: string) => (rulebase = (v === 'none' ? '' : v) as RdfRulebase)" />
      <Toggle v-model="translate" label="바뀐 SQL 도 보기" hint="DB 가 이 SPARQL 을 어떤 SQL 로 바꿔 실행하는지 (SEM_APIS.SPARQL_TO_SQL)" />
      <span class="flex-1"></span>
      <Button :busy="busy" :disabled="!text.trim() || !r.meta?.ready" @click="run()"><Play :size="14" :stroke-width="1.75" /> 실행</Button>
    </div>
    <p class="text-xs m-0 mt-2" style="color: var(--text-muted);">
      SELECT · ASK 만 실행합니다({{ r.examples?.row_limit ?? 200 }}줄까지). <span class="font-mono">:</span> · <span class="font-mono">rdf:</span> · <span class="font-mono">rdfs:</span> ·
      <span class="font-mono">owl:</span> 은 선언 없이 씁니다 — 실행할 때 앞에 붙입니다. ⌘Enter 로도 실행합니다.
    </p>

    <div v-if="error" class="mt-4 flex items-start gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">
      <AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-negative);" />{{ error }}
    </div>
    <div class="mt-4">
      <EmptyState v-if="!result && !error" :icon="TerminalSquare" title="예시를 누르거나 질의를 쓰고 [실행] 을 누르세요" compact />
      <template v-else-if="result">
        <div class="flex flex-wrap items-center gap-1.5 mb-2">
          <span class="text-sm font-semibold" style="color: var(--text-primary);">결과</span>
          <Badge tone="default">{{ RULE_LABEL[result.rulebase] }}</Badge>
          <Badge v-if="result.ok" tone="default">{{ result.count }}줄{{ result.truncated ? ' (한도까지)' : '' }}</Badge>
          <Badge tone="code">{{ fmtMs(result.elapsed_ms) }}</Badge>
          <Badge v-if="!result.ok" tone="negative">오류</Badge>
        </div>
        <template v-if="!result.ok">
          <div v-if="result.hint" class="px-3 py-2 rounded-md text-sm mb-2" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">{{ result.hint }}</div>
          <div class="px-3 py-2.5 rounded-md text-xs font-mono break-all" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ result.error }}</div>
        </template>
        <RdfTermTable v-else :columns="result.columns" :rows="result.rows" max-height="440px" />
        <div class="mt-3"><SqlBlock :code="result.sql" label="실행한 SQL (SEM_MATCH)" max-height="220px" /></div>
        <div v-if="result.translated_sql" class="mt-3"><SqlBlock :code="result.translated_sql" label="이 SPARQL 이 바뀐 SQL (SPARQL_TO_SQL)" max-height="320px" badge="DB 가 만든 것" badge-tone="info" /></div>
        <p v-else-if="result.translate_error" class="text-xs m-0 mt-2" style="color: var(--text-muted);">바뀐 SQL 을 받지 못했습니다 — {{ result.translate_error }}</p>
      </template>
    </div>
  </Card>
</template>

<style scoped>
.q { width: 100%; padding: 10px 12px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-primary); font-family: var(--font-mono); font-size: 13px; line-height: 1.6; resize: vertical; }
.q:focus { outline: none; border-color: var(--accent-primary); }
.chip { padding: 2px 9px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-primary); font-size: 12px; }
.chip:hover:not(:disabled) { border-color: var(--accent-primary); color: var(--accent-primary); }
.chip:disabled { opacity: 0.5; }
</style>
