<script setup lang="ts">
/**
 * RDF › 추론 — 같은 SPARQL 을 「추론 없이」 와 「추론 포함」 으로 나란히. 더 나온 줄이 규칙이 만든 사실이다.
 * 예시의 정본은 app/rdf.py 의 INFER_QUERIES. `?run=1` 이면 들어오자마자 한 번 실행한다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { GitCompareArrows, Sparkles, AlertTriangle } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import CompareView from '@/components/demo/CompareView.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { errorMessage } from '@/lib/api'
import { rdfInferCompare, type RdfCompare } from '@/lib/rdf'
import { useRdfStore } from '@/stores/rdf'
import RdfTermTable from './RdfTermTable.vue'

const r = useRdfStore()
const route = useRoute()
const index = ref(0)
const results = ref<Record<number, RdfCompare>>({})
const busy = ref(false)
const error = ref('')
const list = computed(() => r.examples?.infer ?? [])
const cur = computed(() => list.value[index.value] ?? null)
const result = computed(() => results.value[index.value] ?? null)

async function run() {
  if (busy.value || !cur.value) return
  const i = index.value
  busy.value = true; error.value = ''
  try { results.value = { ...results.value, [i]: await rdfInferCompare(i) } } catch (e) { error.value = errorMessage(e, '비교를 실행하지 못했습니다.') }
  busy.value = false
}
onMounted(() => { if (route.query.run !== undefined && r.meta?.ready) void run() })
watch(() => r.rev, () => { results.value = {} })      // 그래프를 다시 만들었으면 옛 결과를 버린다
</script>

<template>
  <Card title="같은 질문을 추론 없이 · 추론과 함께" subtitle="질의는 한 글자도 바꾸지 않습니다 — 달라지는 것은 규칙을 붙였느냐입니다" :icon="GitCompareArrows">
    <div class="flex flex-col gap-1.5">
      <button v-for="q in list" :key="q.index" type="button" class="pick" :class="{ on: q.index === index }" @click="index = q.index">
        <span class="text-sm font-medium" style="color: var(--text-primary);">{{ q.title }}</span>
        <Badge :tone="q.index === index ? 'primary' : 'default'">{{ q.rule }}</Badge>
      </button>
    </div>

    <template v-if="cur">
      <p class="text-sm m-0 mt-4" style="color: var(--text-secondary); line-height: 1.7;">{{ cur.what }}</p>
      <div class="mt-3"><SqlBlock :code="cur.sparql" label="SPARQL" lang="text" max-height="120px" /></div>
      <div class="mt-3 flex items-center gap-2">
        <Button :busy="busy" :disabled="!r.meta?.ready" @click="run()"><Sparkles :size="14" :stroke-width="1.75" /> 비교 실행</Button>
        <span class="text-xs" style="color: var(--text-muted);">이름 공간 선언(<span class="font-mono">PREFIX : …</span>)은 실행할 때 앞에 붙입니다.</span>
      </div>
    </template>

    <div v-if="error" class="mt-4 flex items-start gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">
      <AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-negative);" />{{ error }}
    </div>
    <div class="mt-4">
      <LoadingBlock v-if="busy && !result" compact label="두 번 실행하는 중…" />
      <EmptyState v-else-if="!result" :icon="GitCompareArrows" title="예시를 고르고 [비교 실행] 을 누르세요" desc="세 번째 「표준기준 제45조가 바뀌면 영향 받는 조항은?」 이 하이라이트입니다 — 직접 인용한 조항 하나가 세 조항이 됩니다." compact />
      <template v-else>
        <div v-if="result.plain.ok && result.inferred.ok" class="flex items-center gap-2 px-3 py-2 rounded-md text-sm mb-3"
          style="background: var(--accent-positive-soft); border-left: 3px solid var(--accent-positive); color: var(--text-primary);">
          <Sparkles :size="16" :stroke-width="1.75" style="color: var(--accent-positive);" />
          <span>추론 없이 <strong>{{ result.plain.count }}건</strong> → 추론과 함께 <strong>{{ result.inferred.count }}건</strong>.
            더 나온 {{ result.added }}건은 어디에도 적지 않은 사실입니다 — 규칙 「{{ result.rule }}」 이 만들었습니다.</span>
        </div>
        <div v-for="side in [result.plain, result.inferred]" :key="side.sql">
          <div v-if="side.hint" class="px-3 py-2 rounded-md text-sm mb-3" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">{{ side.hint }}</div>
        </div>
        <CompareView
          :left="{ title: '추론 없이', elapsedMs: result.plain.elapsed_ms, error: result.plain.error, rowCount: result.plain.count }"
          :right="{ title: `추론과 함께 — ${result.rulebase}`, elapsedMs: result.inferred.elapsed_ms, error: result.inferred.error, rowCount: result.inferred.count, badge: 'SEM_RULEBASES' }">
          <template #left>
            <div v-if="result.plain.error" class="text-xs font-mono break-all" style="color: var(--accent-negative);">{{ result.plain.error }}</div>
            <RdfTermTable v-else :columns="result.plain.columns" :rows="result.plain.rows" empty-text="0건 — 적힌 사실만으로는 답이 없습니다." />
            <div class="mt-2"><SqlBlock :code="result.plain.sql" label="실행한 SQL (SEM_MATCH)" max-height="220px" /></div>
          </template>
          <template #right>
            <div v-if="result.inferred.error" class="text-xs font-mono break-all" style="color: var(--accent-negative);">{{ result.inferred.error }}</div>
            <RdfTermTable v-else :columns="result.inferred.columns" :rows="result.inferred.rows" />
            <div class="mt-2"><SqlBlock :code="result.inferred.sql" label="실행한 SQL (SEM_MATCH)" max-height="220px" :badge="result.rulebase" /></div>
          </template>
        </CompareView>
      </template>
    </div>
  </Card>
</template>

<style scoped>
.pick { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 8px 12px; text-align: left; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-elevated); }
.pick:hover { border-color: var(--border-strong); }
.pick.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
</style>
