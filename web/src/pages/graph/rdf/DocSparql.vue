<script setup lang="ts">
/** RDF › SPARQL(문서 온톨로지) — SELECT · ASK 를 SEM_MATCH 로 실행한다. 예시는 영향도 분석이 쓰는 질의다. ⌘Enter = 실행. */
import { computed, ref } from 'vue'
import { AlertTriangle, Play, TerminalSquare, X as XIcon } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import HandoffBar from '@/components/demo/HandoffBar.vue'
import { useHandoff } from '@/composables/useHandoff'
import { useRoute } from 'vue-router'
import { errorMessage } from '@/lib/api'
import { fmtMs, fmtNum } from '@/lib/format'
import { runSparql, type GraphState, type SparqlResult } from '@/lib/docimpact'
import DocTerms from './DocTerms.vue'

const props = defineProps<{ space: string; state: GraphState }>()
const text = ref(props.state.examples[0]?.sparql ?? '')
const busy = ref(false)
const error = ref('')
const result = ref<SparqlResult | null>(null)
const lines = computed(() => Math.min(18, Math.max(5, text.value.split('\n').length + 1)))
// 라이브 데모에서 넘겨받은 SPARQL — 채우기만 한다. 깊이를 정해 실행한 경로 질의는 그 깊이도 같이 온다
const depth = ref<number | null>(null)
const route = useRoute()
const back = useHandoff('sparql', '/graph', () => route.query.sub === 'rdf' && route.query.part === 'sparql' && route.query.set === props.space, (v, p) => { text.value = v; depth.value = p.depth ?? null; result.value = null; error.value = '' })
async function run() {
  if (busy.value || !text.value.trim()) return
  busy.value = true; error.value = ''
  try { result.value = await runSparql(props.space, text.value, depth.value); if (!result.value.ok) error.value = result.value.error ?? 'SPARQL 실행 실패' } catch (e) { result.value = null; error.value = errorMessage(e, 'SPARQL 실행 실패') }
  busy.value = false
}
function pick(sparql: string) { text.value = sparql; depth.value = null; void run() }
function onKey(e: KeyboardEvent) { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); void run() } }
</script>

<template>
  <HandoffBar :back="back" />
  <Card title="SPARQL" :subtitle="state.collection.name" :icon="TerminalSquare">
    <div class="flex flex-wrap items-center gap-1.5 mb-3"><button v-for="e in state.examples" :key="e.title" type="button" class="chip" :disabled="busy" @click="pick(e.sparql)">{{ e.title }}</button></div>
    <textarea v-model="text" :rows="lines" spellcheck="false" maxlength="4000" aria-label="SPARQL" @keydown="onKey"></textarea>
    <div class="flex items-center gap-3 mt-3"><span class="hint">SELECT, ASK · 최대 {{ state.row_limit }}건</span><span v-if="depth" class="depth">경로 깊이 {{ result?.depth ?? depth }}<button type="button" aria-label="경로 깊이 해제" title="경로 깊이 해제" :disabled="busy" @click="depth = null"><XIcon :size="12" :stroke-width="2" /></button></span><span class="flex-1"></span><Button :busy="busy" :disabled="!text.trim() || !state.ready" @click="run()"><Play v-if="!busy" :size="14" :stroke-width="1.75" /> 실행</Button></div>
    <div v-if="error" class="err"><AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" /><span class="break-all">{{ error }}</span></div>
    <template v-if="result?.ok">
      <div class="flex items-center gap-1.5 mt-5 mb-2"><b>리턴 결과</b><Badge>{{ fmtNum(result.count) }}건{{ result.limited ? ' (최대)' : '' }}</Badge><Badge tone="code">{{ fmtMs(result.elapsed_ms) }}</Badge></div>
      <DocTerms :columns="result.columns" :rows="result.rows" :names="result.names" />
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
.depth { display: inline-flex; align-items: center; gap: 4px; padding: 2px 4px 2px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); font-size: 12.5px; color: var(--text-secondary); }
.depth button { display: inline-flex; padding: 2px; border: none; border-radius: var(--radius-pill); background: transparent; color: var(--text-muted); }
.depth button:hover:not(:disabled) { color: var(--text-primary); background: var(--bg-hover); }
.err { display: flex; gap: 8px; margin-top: 12px; padding: 10px 12px; border-left: 3px solid var(--accent-negative); border-radius: var(--radius-control); background: var(--accent-negative-soft); font-family: var(--font-mono); font-size: 12.5px; color: var(--text-primary); }
b { font-size: 14px; font-weight: 600; color: var(--text-primary); }
</style>
