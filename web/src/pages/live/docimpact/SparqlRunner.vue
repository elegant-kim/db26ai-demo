<script setup lang="ts">
/** SPARQL — SELECT · ASK 를 SEM_MATCH 로 실행한다. 예시는 영향도 분석이 쓰는 질의다. ⌘Enter = 실행. */
import { computed, ref } from 'vue'
import { AlertTriangle, Play, TerminalSquare } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { errorMessage } from '@/lib/api'
import { fmtMs, fmtNum } from '@/lib/format'
import { runSparql, type GraphState, type SparqlResult } from '@/lib/docimpact'

const props = defineProps<{ space: string; state: GraphState }>()
const text = ref(props.state.examples[0]?.sparql ?? '')
const busy = ref(false)
const error = ref('')
const result = ref<SparqlResult | null>(null)
const lines = computed(() => Math.min(18, Math.max(5, text.value.split('\n').length + 1)))
async function run() {
  if (busy.value || !text.value.trim()) return
  busy.value = true; error.value = ''
  try { result.value = await runSparql(props.space, text.value); if (!result.value.ok) error.value = result.value.error ?? 'SPARQL 실행 실패' } catch (e) { result.value = null; error.value = errorMessage(e, 'SPARQL 실행 실패') }
  busy.value = false
}
function pick(sparql: string) { text.value = sparql; void run() }
function onKey(e: KeyboardEvent) { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); void run() } }
</script>

<template>
  <Card title="SPARQL" :subtitle="state.collection.name" :icon="TerminalSquare">
    <div class="flex flex-wrap items-center gap-1.5 mb-3"><button v-for="e in state.examples" :key="e.title" type="button" class="chip" :disabled="busy" @click="pick(e.sparql)">{{ e.title }}</button></div>
    <textarea v-model="text" :rows="lines" spellcheck="false" maxlength="4000" aria-label="SPARQL" @keydown="onKey"></textarea>
    <div class="flex items-center gap-3 mt-3"><span class="hint">SELECT, ASK · 최대 {{ state.row_limit }}건</span><span class="flex-1"></span><Button :busy="busy" :disabled="!text.trim() || !state.ready" @click="run()"><Play v-if="!busy" :size="14" :stroke-width="1.75" /> 실행</Button></div>
    <div v-if="error" class="err"><AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" /><span class="break-all">{{ error }}</span></div>
    <template v-if="result?.ok">
      <div class="flex items-center gap-1.5 mt-5 mb-2"><b>리턴 결과</b><Badge>{{ fmtNum(result.count) }}건{{ result.limited ? ' (최대)' : '' }}</Badge><Badge tone="code">{{ fmtMs(result.elapsed_ms) }}</Badge></div>
      <div class="table">
        <table>
          <thead><tr><th v-for="c in result.columns" :key="c">?{{ c }}</th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in result.rows" :key="i"><td v-for="(c, k) in r" :key="k"><span v-if="c.literal">{{ c.t }}</span><template v-else><code>{{ c.t }}</code><span v-if="result.names?.[c.t]" class="nm">{{ result.names[c.t] }}</span></template></td></tr>
            <tr v-if="!result.rows?.length"><td :colspan="result.columns?.length || 1" class="none">리턴 결과 없음</td></tr>
          </tbody>
        </table>
      </div>
      <div class="mt-4"><SqlBlock :code="result.sql" label="실행 쿼리 — SQL(SEM_MATCH)" max-height="260px" /></div>
    </template>
  </Card>
</template>

<style scoped>
.chip { padding: 3px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-secondary); font-size: 12.5px; }
.chip:hover:not(:disabled) { border-color: var(--accent-primary); color: var(--accent-primary); }
.chip:disabled { opacity: 0.5; }
textarea { width: 100%; padding: 12px 14px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-primary); font-family: var(--font-mono); font-size: 13px; line-height: 1.6; resize: vertical; }
textarea:focus { outline: none; border-color: var(--accent-primary); }
.hint { font-size: 12.5px; color: var(--text-muted); }
.err { display: flex; gap: 8px; margin-top: 12px; padding: 10px 12px; border-left: 3px solid var(--accent-negative); border-radius: var(--radius-control); background: var(--accent-negative-soft); font-family: var(--font-mono); font-size: 12.5px; color: var(--text-primary); }
b { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.table { max-height: 480px; overflow: auto; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { position: sticky; top: 0; padding: 7px 10px; text-align: left; font-family: var(--font-mono); font-size: 12.5px; font-weight: 600; color: var(--text-secondary); background: var(--bg-surface); border-bottom: 1px solid var(--border-strong); }
td { padding: 5px 10px; border-bottom: 1px solid var(--border-default); color: var(--text-primary); vertical-align: top; }
code { font-family: var(--font-mono); font-size: 12.5px; }
.nm { display: block; font-size: 12.5px; line-height: 1.5; color: var(--text-secondary); }
.none { text-align: center; color: var(--text-muted); padding: 18px; }
</style>
