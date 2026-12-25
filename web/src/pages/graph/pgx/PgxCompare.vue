<script setup lang="ts">
/** 예제 세트의 JOIN · SQL/PGQ 비교 — 대표 질의마다. 결과 표시는 OCI 의 비교와 같은 부품(PgqResult). `&q=<번호>` 로 고르고 `&run=1` 이면 실행. */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { GitCompareArrows } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import PgqResult from '../PgqResult.vue'
import { useRunParam } from '@/composables/useRunParam'
import { errorMessage } from '@/lib/api'
import { comparePgx } from '@/lib/pgx'
import type { PgqCompare } from '@/lib/graph'
import { usePgxStore } from '@/stores/pgx'

const props = defineProps<{ setId: string }>()
const p = usePgxStore()
const route = useRoute()
const index = ref(0)
const busy = ref(false)
const error = ref('')
const results = ref<Record<number, PgqCompare>>({})
let turn = 0

const mine = () => route.path === '/graph' && route.query.sub === 'pg' && (route.query.data ?? 'social') === props.setId && route.query.part === 'pgq'
const queries = computed(() => p.queries[props.setId] ?? [])
const options = computed(() => queries.value.map((q) => ({ value: String(q.index), label: q.title })))
const selected = computed({ get: () => String(index.value), set: (v: string) => { index.value = Number(v); error.value = '' } })
const query = computed(() => queries.value[index.value] ?? null)
const result = computed(() => results.value[index.value] ?? null)

function load() { void p.loadQueries(props.setId) }
onMounted(load)
watch(() => p.rev[props.setId], () => { turn++; results.value = {}; error.value = ''; busy.value = false })
watch(() => [route.path, route.query.q] as const, ([, q]) => {
  if (mine() && typeof q === 'string' && /^\d+$/.test(q)) index.value = Number(q)
}, { immediate: true })

async function compare() {
  const my = ++turn
  const i = index.value
  busy.value = true
  error.value = ''
  try {
    const r = await comparePgx(props.setId, i)
    if (my === turn) results.value = { ...results.value, [i]: r }
  } catch (e) { if (my === turn) error.value = errorMessage(e, '비교 실행 실패') }
  finally { if (my === turn) busy.value = false }
}
useRunParam('/graph', () => { void compare() }, mine)
</script>

<template>
  <Card title="JOIN · MATCH 비교" :icon="GitCompareArrows">
    <div class="flex flex-wrap items-center gap-2 mb-2">
      <div class="flex-1 min-w-[280px] max-w-[560px]"><SearchableSelect v-model="selected" :options="options" placeholder="질문 선택" :searchable="false" /></div>
      <Button :busy="busy" :disabled="!queries.length" @click="compare">비교 실행</Button>
    </div>
    <template v-if="query">
      <p class="text-sm m-0 font-medium" style="color: var(--text-primary);">{{ query.question }}</p>
      <p class="text-sm m-0 mt-1 mb-4" style="color: var(--text-secondary);">{{ query.what }}</p>
    </template>
    <ErrorBox class="mb-4" :message="error || p.queryErrors[setId]"><Button size="sm" variant="ghost" @click="queries.length ? compare() : load()">다시 조회</Button></ErrorBox>
    <LoadingBlock v-if="busy && !result" compact label="실행 중" />
    <EmptyState v-else-if="!result" :icon="GitCompareArrows" title="비교 실행" desc="질문을 선택해 JOIN · SQL/PGQ 를 함께 실행" compact />
    <PgqResult v-else :result="result" />
  </Card>
</template>
