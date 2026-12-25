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
import { MessageSquareText, Sparkles, Wrench, AlertTriangle, Info } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Toggle from '@/components/ui/Toggle.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { useRunParam } from '@/composables/useRunParam'
import { errorMessage } from '@/lib/api'
import { fmtMs } from '@/lib/format'
import { fromAskAnswer } from '@/lib/normalize'
import { askEnv, getAskMeta, setupAsk, type AskAnswer, type AskMeta, type AskMode, type AskSetupResult, type EnvSource } from '@/lib/graph'

const props = defineProps<{ source: EnvSource; mask: boolean; mode: AskMode }>()
const route = useRoute()

const meta = ref<AskMeta | null>(null)
const answers = ref<AskAnswer[]>([])          // 이번 화면에서 물은 것 — 최근 것이 위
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
}, () => route.query.part === 'ask' && (props.mode !== 'pgq' || route.query.sub !== 'rdf'))

const examples = computed(() => (meta.value?.examples ?? []).filter((e) => e.mode === props.mode).map((e) => e.q))
const profileName = computed(() => meta.value?.profiles.find((p) => p.mode === props.mode)?.name ?? '')
const isPgq = computed(() => props.mode === 'pgq')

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
function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); void submit() }
}
const STAGE_TITLE: Record<string, string> = {
  generate: 'SQL 생성 실패',
  check: '실행하지 않은 SQL',
  run: 'SQL 실행 실패',
}
const rowsOf = (a: AskAnswer) => fromAskAnswer(a)
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card :title="isPgq ? '자연어 질문 — SQL/PGQ' : '자연어 질문'" :icon="MessageSquareText"
      subtitle="Select AI showsql → 앱 실행">
      <LoadingBlock v-if="busy === 'meta' && !meta" compact label="조회 중" />
      <template v-else-if="meta">
        <!-- 프로필이 없으면 만들기부터 -->
        <div v-if="!meta.ready" class="flex flex-col gap-2 px-3 py-3 rounded-md mb-4 text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
          <div class="flex items-center gap-2"><Wrench :size="15" :stroke-width="1.75" style="color: var(--accent-warm);" />
            질문용 Select AI 프로필이 없습니다 — {{ meta.profiles.filter((p) => !p.exists).map((p) => p.name).join(' · ') }}</div>
          <div class="text-xs" style="color: var(--text-secondary);">
            그래프용(ENV_GRAPH) · 테이블용(ENV 테이블 6건) 생성 — 기준 프로필 <span class="font-mono">{{ meta.base_profile ?? '(없음)' }}</span>
          </div>
          <div><Button size="sm" :busy="busy === 'setup'" :disabled="!meta.base_profile" @click="setup()">질문용 프로필 만들기</Button></div>
        </div>
        <SqlBlock v-if="setupResult?.sql_executed" class="mb-4" :code="setupResult.sql_executed" label="실행한 PL/SQL — 프로필 만들기" max-height="220px" />

        <div class="flex flex-wrap items-center gap-x-4 gap-y-2 mb-3">
          <Toggle v-model="useHint" label="안내문 붙이기" hint="질문에 스키마 설명 추가" />
          <button type="button" class="link" @click="showHint = !showHint">{{ showHint ? '안내문 접기' : '안내문 보기' }}</button>
          <span class="flex-1"></span>
          <span class="text-xs" style="color: var(--text-muted);"><template v-if="meta.model">모델 <span class="font-mono">{{ meta.model }}</span> · </template>프로필 <span class="font-mono">{{ profileName }}</span></span>
        </div>
        <pre v-if="showHint" class="hint">{{ meta.hints[mode] }}</pre>

        <div class="flex items-start gap-2">
          <textarea v-model="text" rows="2" class="q" :placeholder="isPgq ? '질문 입력' : '질문 입력'"
            :disabled="!meta.ready" maxlength="400" @keydown="onKey"></textarea>
          <Button :busy="busy === 'ask'" :disabled="!meta.ready || !text.trim()" @click="submit()"><Sparkles :size="14" :stroke-width="1.75" /> 묻기</Button>
        </div>

        <div class="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
          <span class="shrink-0 mr-1" style="color: var(--text-muted);">예시</span>
          <button v-for="q in examples" :key="q" type="button" class="chip" :disabled="!meta.ready || busy === 'ask'" @click="submit(q)">{{ q }}</button>
        </div>
      </template>
      <ErrorBox class="mt-3" :message="error"><Button size="sm" variant="ghost" :busy="busy === 'meta'" @click="metaLoading = loadMeta()">다시 조회</Button></ErrorBox>
    </Card>

    <LoadingBlock v-if="busy === 'ask'" compact label="SQL 생성 중" />
    <EmptyState v-if="!answers.length && busy !== 'ask'" :icon="MessageSquareText" title="질문 입력 또는 예시 선택" compact />

    <Card v-for="a in answers" :key="a.at" :title="a.question" :icon="a.mode === 'pgq' ? Sparkles : MessageSquareText" compact>
      <template #actions>
        <div class="flex flex-wrap items-center gap-1.5">
          <Badge :tone="a.mode === 'pgq' ? 'primary' : 'default'">{{ a.mode === 'pgq' ? 'SQL/PGQ' : 'SQL' }}</Badge>
          <Badge v-if="!a.hint_used" tone="warm">안내문 없이</Badge>
          <Badge v-if="a.model" tone="code">{{ a.model }}</Badge>
          <Badge tone="code" title="SQL 생성 소요 시간">생성 {{ fmtMs(a.gen_ms) }}</Badge>
          <Badge v-if="a.run_ms != null" tone="code" title="실행 소요 시간">실행 {{ fmtMs(a.run_ms) }}</Badge>
        </div>
      </template>
      <template v-if="a.stage !== 'done'">
        <div class="flex items-start gap-2 px-3 py-2.5 rounded-md text-sm mb-2" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
          <AlertTriangle :size="15" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-warm);" />
          <div class="min-w-0">
            <div class="font-medium">{{ STAGE_TITLE[a.stage] }}</div>
            <pre class="err">{{ a.error }}</pre>
            <div class="text-xs mt-1" style="color: var(--text-secondary);">다시 묻기, 또는 이름 · 단계 수를 구체적으로 입력</div>
          </div>
        </div>
        <Button variant="secondary" size="sm" :busy="busy === 'ask'" @click="submit(a.question)">다시 묻기</Button>
      </template>
      <SqlBlock v-if="a.sql" :code="a.sql" :label="a.mode === 'pgq' ? 'Select AI 가 만든 SQL/PGQ' : 'Select AI 가 만든 SQL'" :badge="a.mode === 'pgq' ? 'GRAPH_TABLE' : undefined" max-height="260px" />
      <template v-if="a.stage === 'done'">
        <div class="mt-2"><ResultTable :rows="rowsOf(a)" dense max-height="340px" empty-text="0건" /></div>
        <div class="mt-1.5 flex items-center gap-1.5 text-xs" style="color: var(--text-muted);">
          <Info :size="12" :stroke-width="1.75" />
          <span><template v-if="a.truncated">상위 {{ meta?.max_rows ?? 200 }}건 · </template><template v-if="a.masked">가림 켜짐 · </template>AI_QUERY_LOG #{{ a.log_id ?? '—' }} (NL2SQL › 이력)</span>
        </div>
      </template>
    </Card>
  </div>
</template>

<style scoped>
.q { flex: 1; min-height: 44px; padding: 8px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-primary); font-size: 14px; resize: vertical; }
.q:focus { outline: none; border-color: var(--accent-primary); }
.chip { padding: 2px 9px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-primary); font-size: 12px; }
.chip:hover:not(:disabled) { border-color: var(--accent-primary); color: var(--accent-primary); }
.chip:disabled { opacity: 0.5; }
.link { border: 0; background: transparent; padding: 0; font-size: 12px; color: var(--accent-primary); }
.hint { margin: 0 0 12px; padding: 10px 12px; border-radius: var(--radius-control); background: var(--bg-surface); border: 1px solid var(--border-default); color: var(--text-secondary); font-size: 12px; line-height: 1.6; white-space: pre-wrap; font-family: var(--font-mono); }
.err { margin: 4px 0 0; white-space: pre-wrap; word-break: break-all; font-size: 12px; font-family: var(--font-mono); color: var(--text-secondary); max-height: 220px; overflow: auto; }
</style>
