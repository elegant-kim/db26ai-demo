<script setup lang="ts">
/** RDF › 추론(문서 온톨로지) — 같은 SPARQL 을 추론 그래프 없이, 추론 그래프와 함께 실행한다. `?run=1` 이면 첫 질의를 바로 실행한다. */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { AlertTriangle, ArrowRight, GitCompareArrows, Play } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import CompareView from '@/components/demo/CompareView.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { errorMessage } from '@/lib/api'
import { fmtNum } from '@/lib/format'
import { getInferExamples, runInfer, type GraphState, type InferExample, type InferResult } from '@/lib/docimpact'
import DocTerms from './DocTerms.vue'

const props = defineProps<{ space: string; state: GraphState }>()
const route = useRoute()
const examples = ref<InferExample[] | null>(null)
const index = ref(0)
const results = ref<Record<number, InferResult>>({})
const busy = ref(false)
const error = ref('')
const current = computed(() => examples.value?.find((e) => e.index === index.value) ?? null)
const result = computed(() => results.value[index.value] ?? null)

async function load() {
  try { examples.value = await getInferExamples(props.space); error.value = '' } catch (e) { error.value = errorMessage(e, '질의를 조회하지 못했습니다.') }
}
async function run() {
  if (busy.value || !current.value) return
  const i = index.value
  busy.value = true; error.value = ''
  try { results.value = { ...results.value, [i]: await runInfer(props.space, i) } } catch (e) { error.value = errorMessage(e, '비교를 실행하지 못했습니다.') }
  busy.value = false
}
function pick(i: number) { index.value = i; error.value = '' }
onMounted(async () => { await load(); if (route.path === '/graph' && route.query.run !== undefined) void run() })
watch(() => props.state.built_at, () => { results.value = {}; void load() })      // 동기화한 뒤에는 앞의 결과를 버린다
</script>

<template>
  <Card title="추론 전후 비교" :subtitle="state.rulebase" :icon="GitCompareArrows">
    <LoadingBlock v-if="!examples && !error" compact label="조회 중" />
    <div v-if="examples" class="flex flex-col gap-1.5">
      <button v-for="e in examples" :key="e.index" type="button" class="pick" :class="{ on: e.index === index }" @click="pick(e.index)"><span>{{ e.title }}</span><Badge :tone="e.index === index ? 'primary' : 'default'">{{ e.rule }}</Badge></button>
    </div>
    <template v-if="current">
      <div class="mt-4"><SqlBlock :code="current.sparql" label="SPARQL" lang="sparql" max-height="220px" /></div>
      <div class="mt-3"><Button :busy="busy" @click="run()"><Play v-if="!busy" :size="14" :stroke-width="1.75" /> 비교 실행</Button></div>
    </template>
    <div v-if="error" class="err"><AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" />{{ error }}</div>

    <LoadingBlock v-if="busy && !result" compact label="실행 중" />
    <div v-else-if="result" class="mt-5 flex flex-col gap-4" :style="{ opacity: busy ? 0.6 : 1 }">
      <div v-if="result.plain.ok && result.inferred.ok" class="sum">
        <span>추론 없이<b>{{ fmtNum(result.plain.count) }}건</b></span><ArrowRight :size="18" :stroke-width="1.75" /><span>추론 포함<b class="up">{{ fmtNum(result.inferred.count) }}건</b></span>
      </div>
      <CompareView :left="{ title: '추론 없이', elapsedMs: result.plain.elapsed_ms, error: result.plain.error, rowCount: result.plain.count }"
        :right="{ title: '추론 포함', elapsedMs: result.inferred.elapsed_ms, error: result.inferred.error, rowCount: result.inferred.count, badge: result.rulebase }">
        <template v-for="side in (['left', 'right'] as const)" :key="side" #[side]>
          <template v-for="x in [side === 'left' ? result.plain : result.inferred]" :key="side">
            <p v-if="!x.ok" class="m-0 text-xs font-mono break-all" style="color: var(--accent-negative);">{{ x.error }}</p>
            <template v-else>
              <DocTerms :columns="x.columns" :rows="x.rows" :names="result.names" :marks="x.new" max-height="560px" />
              <p v-if="x.limited" class="cut">{{ fmtNum(x.count) }}건 중 {{ fmtNum(x.rows?.length) }}건 표시</p>
              <SqlBlock :code="x.sql" label="실행 쿼리 — SQL(SEM_MATCH)" max-height="420px" />
            </template>
          </template>
        </template>
      </CompareView>
    </div>
  </Card>
</template>

<style scoped>
.pick { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 8px 12px; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-elevated); font-size: 14px; font-weight: 500; color: var(--text-primary); text-align: left; }
.pick:hover { border-color: var(--border-strong); }
.pick.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.err { display: flex; gap: 8px; margin-top: 12px; padding: 10px 12px; border-left: 3px solid var(--accent-negative); border-radius: var(--radius-control); background: var(--accent-negative-soft); font-size: 13px; color: var(--text-primary); }
.sum { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; padding: 12px 16px; border-radius: var(--radius-control); background: var(--bg-surface); color: var(--text-muted); }
.sum span { display: inline-flex; align-items: baseline; gap: 8px; font-size: 13px; color: var(--text-secondary); }
.sum b { font-size: 22px; font-weight: 600; color: var(--text-primary); font-variant-numeric: tabular-nums; }
.sum b.up { color: var(--accent-positive); }
.cut { margin: 0; font-size: 12.5px; color: var(--text-muted); }
</style>
