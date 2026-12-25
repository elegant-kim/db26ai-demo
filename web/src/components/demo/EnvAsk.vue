<script setup lang="ts">
/**
 * OCI 환경을 자연어로 묻는다 — Select AI 가 문장을 만들고 앱이 실행한다(결과는 시연 모드면 가림). 정본 app/envask.py.
 * 두 화면이 방식 하나씩 쓴다 (2026-11-30):
 *   ③ Property Graph › 질문        mode="pgq" — 관계 질문 → SQL/PGQ(GRAPH_TABLE … MATCH). 그래프 기능의 시연
 *   ⑤ 생산성 › OCI 환경 모니터링 › 질문  mode="sql" — 상태 질문(기한 지남·변경·집계) → SQL
 * 그래프에는 표의 COMMENT 같은 설명이 없어 LLM 이 'VM = Instance'·관계 방향을 모른다 — 안내문을 질문 뒤에 붙여 보낸다(화면에 그대로 보인다).
 * 실측(2026-11-30, gpt-oss-120b): 안내문 없이 그래프 질문 6개 중 1~2개, 붙이면 20회 중 18회 정답. LLM 이라 같은 질문에 다른 문장이 나올 수 있다.
 * 상태(물은 것·결과)는 이 컴포넌트가 갖는다 — 출처나 가림이 바뀌면 비운다.
 */
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AskView from '@/components/demo/AskView.vue'
import { useRunParam } from '@/composables/useRunParam'
import { errorMessage } from '@/lib/api'
import { askEnv, getAskMeta, setupAsk, type AskAnswer, type AskMeta, type AskMode, type AskSetupResult, type EnvSource } from '@/lib/graph'

const props = defineProps<{ source: EnvSource; mask: boolean; mode: AskMode }>()
const route = useRoute()

const meta = ref<AskMeta | null>(null)
const answers = ref<(AskAnswer & { at: number })[]>([])          // 이번 화면에서 물은 것 — 최근 것이 위
const setupResult = ref<AskSetupResult | null>(null)
const useHint = ref(true)
const showHint = ref(false)
const text = ref('')
const busy = ref<'' | 'meta' | 'setup' | 'ask'>('')
const error = ref<string | null>(null)

// 출처 · 가림을 바꿀 때마다 올린다 — 그 전에 보낸 조회의 응답은 버린다(가림을 켠 뒤 늦게 온 가림 없는 응답이 화면을 덮지 않게)
let epoch = 0
async function loadMeta() {
  const my = epoch
  busy.value = 'meta'
  try {
    const m = await getAskMeta(props.source)
    if (my !== epoch) return
    meta.value = m; error.value = null
  } catch (e) { if (my === epoch) error.value = errorMessage(e) } finally { if (my === epoch && busy.value === 'meta') busy.value = '' }
}
let metaLoading = loadMeta()
watch(() => [props.source, props.mask], () => {
  epoch++; answers.value = []; setupResult.value = null; meta.value = null; error.value = null; busy.value = ''
  metaLoading = loadMeta()
})
// `?run=1` — 시연용: 첫 예시를 바로 묻는다 (설계서 05 §3.3)
useRunParam(props.mode === 'pgq' ? '/graph' : '/productivity', async () => {
  await metaLoading
  const first = examples.value[0]
  if (meta.value?.ready && first && !answers.value.length) void submit(first)
}, () => route.query.part === 'ask' && (props.mode !== 'pgq' || (route.query.sub !== 'rdf' && route.query.data === 'oci')))

const examples = computed(() => (meta.value?.examples ?? []).filter((e) => e.mode === props.mode).map((e) => e.q))
const profileName = computed(() => meta.value?.profiles.find((p) => p.mode === props.mode)?.name ?? '')
const isPgq = computed(() => props.mode === 'pgq')
const missing = computed(() => meta.value?.profiles.filter((p) => !p.exists).map((p) => p.name) ?? [])

async function setup() {
  const my = epoch
  busy.value = 'setup'
  try {
    const r = await setupAsk(props.source)
    const m = await getAskMeta(props.source)
    if (my !== epoch) return
    setupResult.value = r; meta.value = m; error.value = null
  } catch (e) { if (my === epoch) error.value = errorMessage(e) } finally { if (my === epoch) busy.value = '' }
}
async function submit(q?: string) {
  const v = (q ?? text.value).trim()
  if (!v || busy.value === 'ask') return
  text.value = v
  const my = epoch
  busy.value = 'ask'
  try {
    const a = await askEnv(props.source, props.mode, v, props.mask, useHint.value)
    if (my !== epoch) return
    answers.value = [{ ...a, at: Date.now() }, ...answers.value].slice(0, 12)
    error.value = null
  } catch (e) { if (my === epoch) error.value = errorMessage(e) } finally { if (my === epoch) busy.value = '' }
}
</script>

<template>
  <AskView v-model:text="text" v-model:use-hint="useHint" v-model:show-hint="showHint"
    :title="isPgq ? '자연어 질문 — SQL/PGQ' : '자연어 질문'" :meta="meta" :busy="busy" :error="error" :answers="answers"
    :missing="missing" setup-note="그래프용(ENV_GRAPH) · 테이블용(ENV 테이블 6건) 생성" :setup-sql="setupResult?.sql_executed ?? null"
    :profile-name="profileName" :hint="meta?.hints[mode] ?? ''" :examples="examples"
    @setup="setup" @submit="submit" @reload="metaLoading = loadMeta()" />
</template>
