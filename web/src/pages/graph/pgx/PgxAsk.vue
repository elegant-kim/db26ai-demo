<script setup lang="ts">
/**
 * 예제 세트에 자연어로 묻는다 — Select AI 가 SQL/PGQ 를 만들고 앱이 실행한다. 정본 app/pgxask.py.
 * 보이는 부분은 OCI 환경의 「질문」 과 같은 것(AskView). 상태는 stores/pgx 에 세트마다 둔다 — 다른 나눔에 다녀와도 남는다.
 * `&q=<질문>` 은 입력줄에 채우고 `&run=1` 이 같이 오면 묻는다. `&eval=1` 은 정확도 측정(PgxAskEval) — 없으면 질문.
 */
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Database } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import AskView from '@/components/demo/AskView.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Segmented from '@/components/demo/Segmented.vue'
import PgxAskEval from './PgxAskEval.vue'
import { useRunParam } from '@/composables/useRunParam'
import { usePgxStore } from '@/stores/pgx'

const props = defineProps<{ setId: string }>()
defineEmits<{ define: [] }>()
const route = useRoute()
const router = useRouter()
const px = usePgxStore()
const st = computed(() => px.askOf(props.setId))

// 처음 열 때, 그리고 예제를 생성 · 삭제해 비워진 뒤에 다시 읽는다
watch(() => [st.value.meta, px.rev[props.setId]] as const, () => {
  if (!st.value.meta && !st.value.busy) void px.loadAskMeta(props.setId)
}, { immediate: true })

const mine = () => route.query.sub === 'pg' && (route.query.data ?? 'social') === props.setId && route.query.part === 'ask'
// 질문 · 정확도 측정 — 이 나눔에 있을 때만 주소를 따른다(KeepAlive)
const VIEWS = [{ value: 'ask', label: '질문' }, { value: 'eval', label: '정확도 측정' }]
const view = ref('ask')
watch(() => [route.path, route.fullPath] as const, ([p]) => {
  if (p === '/graph' && mine()) view.value = route.query.eval === '1' ? 'eval' : 'ask'
}, { immediate: true })
function setView(v: string) {
  view.value = v
  void router.replace({ query: { ...route.query, eval: v === 'eval' ? '1' : undefined, run: undefined } })
}
watch(() => [route.path, route.fullPath] as const, ([p]) => {
  const q = route.query.q
  if (p === '/graph' && mine() && typeof q === 'string') st.value.text = q.slice(0, 400)
}, { immediate: true })
useRunParam('/graph', async () => {
  await px.askReady(props.setId)
  if (st.value.meta?.ready) void px.submitAsk(props.setId, typeof route.query.q === 'string' ? route.query.q : undefined)
}, () => mine() && route.query.eval !== '1')

const meta = computed(() => st.value.meta)
const missing = computed(() => meta.value?.profiles.filter((p) => !p.exists).map((p) => p.name) ?? [])
</script>

<template>
  <EmptyState v-if="meta && !meta.graph.exists" :icon="Database" title="예제 그래프가 없습니다" :desc="meta.graph.name">
    <Button size="sm" @click="$emit('define')">정의로 이동</Button>
  </EmptyState>
  <div v-else class="flex flex-col gap-4">
    <Segmented :options="VIEWS" :model-value="view" @update:model-value="setView" />
    <PgxAskEval v-if="view === 'eval'" :set-id="setId" />
    <AskView v-else v-model:text="st.text" v-model:use-hint="st.useHint" v-model:show-hint="st.showHint"
      title="자연어 질문 — SQL/PGQ" :meta="meta" :busy="st.busy" :error="st.error" :answers="st.answers"
      :missing="missing" :setup-note="`그래프용(${meta?.graph.name ?? ''}) 생성`" :setup-sql="st.setupResult?.sql_executed ?? null"
      :profile-name="meta?.profiles[0]?.name ?? ''" :hint="meta?.hints.pgq ?? ''" :examples="meta?.examples.map((e) => e.q) ?? []"
      @setup="px.setupAsk(setId)" @submit="(q) => px.submitAsk(setId, q)" @reload="px.loadAskMeta(setId)" />
  </div>
</template>
