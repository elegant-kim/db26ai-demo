<script setup lang="ts">
/** RDF 그래프 — 상태와 동기화, 그래프별 트리플 수, 트리플 조회, SPARQL, 생성 SQL. */
import { computed, ref, watch } from 'vue'
import { AlertTriangle, Check, Database, Loader2, RefreshCw, X as XIcon } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { errorMessage } from '@/lib/api'
import { fmtDateTime, fmtMs, fmtNum } from '@/lib/format'
import { getGraph, type GraphState } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import TripleBrowser from './TripleBrowser.vue'
import SparqlRunner from './SparqlRunner.vue'

const props = defineProps<{ store: DocImpactStore }>()
const s = props.store
const state = ref<GraphState | null>(null)
const error = ref('')
async function load() { try { state.value = await getGraph(s.space); error.value = '' } catch (e) { error.value = errorMessage(e, 'RDF 그래프의 상태를 조회하지 못했습니다.') } }
watch(() => [s.space, s.info?.graph.status, s.info?.graph.built_at], load, { immediate: true })      // 동기화가 도는 동안 다른 화면에 다녀와도 끝난 뒤의 상태를 본다

const STATUS: Record<string, { label: string; tone: 'positive' | 'warm' | 'negative' | 'default' }> = {
  READY: { label: '최신', tone: 'positive' }, STALE: { label: '동기화 필요', tone: 'warm' }, BUILDING: { label: '동기화 중', tone: 'warm' }, FAILED: { label: '동기화 실패', tone: 'negative' }, NONE: { label: '미생성', tone: 'default' },
}
const status = computed(() => STATUS[state.value?.graph_status ?? ''] ?? { label: state.value?.graph_status ?? '', tone: 'default' as const })
const total = computed(() => (state.value?.graphs ?? []).reduce((n, g) => n + (g.triples || 0), 0))

// ── 동기화 — 테이블과 비교해 달라진 만큼만. 단계와 결과는 스토어에 있다(다른 화면에 다녀와도 이어서 보인다) ──
const confirm = ref(false)
function rebuild() { confirm.value = false; void s.sync(true) }
watch(() => s.syncing, (on) => { if (!on) void load() })
const view = ref<'triples' | 'sparql' | 'ddl'>('triples')
</script>

<template>
  <div class="flex flex-col gap-5">
    <div v-for="x in [error, s.syncError].filter(Boolean)" :key="x" class="err"><AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" />{{ x }}</div>
    <Card v-if="!state && !error"><LoadingBlock label="RDF 그래프 조회 중" /></Card>
    <Card v-if="state" title="RDF 그래프" :subtitle="state.network_name" :icon="Database">
      <template #actions>
        <Button size="sm" variant="secondary" :disabled="s.syncing" @click="confirm = true">전체 재생성</Button>
        <Button size="sm" :busy="s.syncing" @click="s.sync(false)"><RefreshCw v-if="!s.syncing" :size="13" :stroke-width="2" /> 동기화</Button>
      </template>
      <dl class="facts">
        <div><dt>상태</dt><dd><Badge :tone="status.tone">{{ status.label }}</Badge></dd></div>
        <div><dt>마지막 동기화</dt><dd>{{ state.built_at ? fmtDateTime(state.built_at) : '—' }}</dd></div>
        <div><dt>트리플</dt><dd>적재 {{ fmtNum(total) }}, 추론 {{ fmtNum(state.inferred.triples) }}</dd></div>
        <div><dt>추론</dt><dd>{{ state.rulebase }} <Badge v-if="state.inferred.status" :tone="state.inferred.status === 'VALID' ? 'positive' : 'warm'">{{ state.inferred.status }}</Badge></dd></div>
        <div><dt>온톨로지 버전</dt><dd><code>{{ state.onto_version || '—' }}</code> <Badge v-if="state.onto_version && !state.onto_current" tone="warm">변경됨</Badge></dd></div>
      </dl>
      <p v-if="state.note" class="note">{{ state.note }}</p>

      <ol v-if="s.syncSteps.length" class="steps">
        <li v-for="(x, i) in s.syncSteps" :key="i" :class="x.status"><Loader2 v-if="x.status === 'running'" :size="13" :stroke-width="2" class="animate-spin" /><Check v-else-if="x.status === 'done'" :size="13" :stroke-width="2.5" /><XIcon v-else :size="13" :stroke-width="2.5" /><span>{{ x.label }}</span><em v-if="x.elapsed_ms != null">{{ fmtMs(x.elapsed_ms) }}</em></li>
      </ol>
      <p v-if="s.syncResult" class="note" style="color: var(--accent-positive);">{{ s.syncResult }}</p>

      <div class="overflow-x-auto mt-4">
        <table>
          <thead><tr><th>그래프</th><th>구분</th><th>추론 입력</th><th class="num">트리플</th></tr></thead>
          <tbody>
            <tr v-for="g in state.graphs" :key="g.name"><td><code>{{ g.name }}</code></td><td>{{ g.label }}</td><td>{{ g.inferred_from ? '포함' : '제외' }}</td><td class="num">{{ g.exists ? fmtNum(g.triples) : '미생성' }}</td></tr>
            <tr><td><code>{{ state.inferred.name }}</code></td><td>추론 그래프</td><td>—</td><td class="num">{{ state.inferred.exists ? fmtNum(state.inferred.triples) : '미생성' }}</td></tr>
            <tr><td><code>{{ state.collection.name }}</code></td><td>그래프 컬렉션 (질의 대상)</td><td>—</td><td class="num">{{ state.collection.exists ? fmtNum(total + state.inferred.triples) : '미생성' }}</td></tr>
          </tbody>
        </table>
      </div>
    </Card>

    <template v-if="state">
      <Segmented :options="[{ value: 'triples', label: '트리플 조회' }, { value: 'sparql', label: 'SPARQL' }, { value: 'ddl', label: '생성 SQL' }]" :model-value="view" @update:model-value="(v: string) => (view = v as typeof view)" />
      <TripleBrowser v-if="view === 'triples'" :space="s.space" :state="state" />
      <SparqlRunner v-else-if="view === 'sparql'" :space="s.space" :state="state" />
      <Card v-else title="생성 SQL" :icon="Database">
        <div class="flex flex-col gap-4"><SqlBlock v-for="x in state.statements" :key="x.key" :code="x.sql" :label="x.label" max-height="240px" /></div>
      </Card>
    </template>

    <ConfirmModal :open="confirm" title="RDF 그래프 전체 재생성" confirm-label="재생성" @cancel="confirm = false" @confirm="rebuild">그래프 {{ state?.graphs.length }}개와 추론 그래프를 삭제하고 테이블에서 다시 생성합니다. 완료될 때까지 영향도 분석과 비교를 실행할 수 없습니다.</ConfirmModal>
  </div>
</template>

<style scoped>
.err { display: flex; gap: 8px; padding: 10px 12px; border-left: 3px solid var(--accent-negative); border-radius: var(--radius-control); background: var(--accent-negative-soft); font-size: 13px; color: var(--text-primary); }
.facts { display: flex; flex-wrap: wrap; gap: 10px 36px; margin: 0; }
.facts dt { font-size: 12px; color: var(--text-muted); }
.facts dd { margin: 2px 0 0; font-size: 14px; color: var(--text-primary); font-variant-numeric: tabular-nums; }
code { font-family: var(--font-mono); font-size: 12.5px; }
.note { margin: 10px 0 0; font-size: 12.5px; color: var(--text-muted); }
.steps { margin: 14px 0 0; padding: 10px 14px; list-style: none; border-radius: var(--radius-control); background: var(--bg-surface); font-size: 13px; }
.steps li { display: flex; align-items: center; gap: 8px; padding: 2px 0; color: var(--text-primary); }
.steps li.done svg { color: var(--accent-positive); }
.steps li.failed { color: var(--accent-negative); }
.steps em { font-style: normal; font-size: 12px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
th { padding: 6px 10px; text-align: left; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); border-bottom: 1px solid var(--border-strong); }
td { padding: 6px 10px; border-bottom: 1px solid var(--border-default); color: var(--text-primary); }
.num { text-align: right; font-variant-numeric: tabular-nums; }
</style>
