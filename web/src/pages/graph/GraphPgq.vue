<script setup lang="ts">
/**
 * SQL/PGQ — 같은 질문을 JOIN 과 MATCH 로 나란히. 그래프의 정의(DDL · 생성 · 삭제)는 「정의」(GraphDefine).
 * 질문 셋은 app/envgraph.py 의 COMPARE_QUERIES 가 정본.
 * 비교는 [예시 | 직접 입력] — `&input=custom` 이면 직접 입력(PgqCustom)으로 연다.
 */
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { GitCompareArrows } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import PgqCustom from './PgqCustom.vue'
import PgqResult from './PgqResult.vue'
import { useRunParam } from '@/composables/useRunParam'
import { useSubTab } from '@/composables/useSubTab'
import { useGraphStore } from '@/stores/graph'

const g = useGraphStore()
const route = useRoute()
onMounted(() => { void g.loadPgq() })
const INPUTS = [{ value: 'example', label: '예시' }, { value: 'custom', label: '직접 입력' }]
const { sub: input, set: setInput } = useSubTab<'example' | 'custom'>(['example', 'custom'], 'example', 'input', '/graph')
// `?run=1` 이면 한 번 실행한다 — 기능 지도 딥링크·헤드리스 캡처·시연용 (설계서 05 §3.3)
useRunParam('/graph', () => { void g.loadPgq().then(() => { if (input.value === 'example' && !g.currentCompare) void g.compare() }) },
  () => route.query.sub === 'pg' && route.query.data === 'oci' && route.query.part === 'pgq')
watch(() => [g.source, g.mask], () => { void g.loadPgq(true) })

const options = computed(() => g.compareQueries.map((q) => ({ value: String(q.index), label: q.label })))
const selected = computed({ get: () => String(g.compareIndex), set: (v: string) => { g.compareIndex = Number(v) } })
const why = computed(() => g.compareQueries[g.compareIndex]?.why ?? '')
const result = computed(() => g.currentCompare)
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="JOIN · MATCH 비교" :icon="GitCompareArrows">
      <div class="mb-3"><Segmented size="sm" :options="INPUTS" :model-value="input" @update:model-value="setInput($event as 'example' | 'custom')" /></div>
      <div class="flex flex-wrap items-center gap-2 mb-2">
        <div class="flex-1 min-w-[280px] max-w-[560px]"><SearchableSelect v-model="selected" :options="options" placeholder="질문 선택" :searchable="false" /></div>
        <Button v-if="input === 'example'" :busy="g.busy === 'compare'" :disabled="!g.compareQueries.length" @click="g.compare()">비교 실행</Button>
        <Button v-else variant="ghost" :disabled="!g.compareQueries.length" @click="g.useExample()">예시 가져오기</Button>
      </div>

      <template v-if="input === 'example'">
        <p v-if="why" class="text-sm m-0 mb-4" style="color: var(--text-secondary);">{{ why }}</p>
        <ErrorBox class="mb-4" :message="g.lastError"><Button size="sm" variant="ghost" @click="g.compareQueries.length ? g.compare() : g.loadPgq(true)">다시 조회</Button></ErrorBox>
        <LoadingBlock v-if="g.busy === 'compare' && !result" compact label="실행 중" />
        <EmptyState v-else-if="!result" :icon="GitCompareArrows" title="비교 실행" desc="질문을 선택해 JOIN · MATCH 를 함께 실행" compact />
        <PgqResult v-else :result="result" />
      </template>
      <PgqCustom v-else />
    </Card>
  </div>
</template>
