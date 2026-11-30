<script setup lang="ts">
/**
 * 질문 — OCI 환경을 자연어로 묻는다. 요청서 화면 5 (2026-11-30). 정본 app/envask.py.
 * Select AI 가 문장을 만든다: 「그래프로」 = SQL/PGQ(GRAPH_TABLE … MATCH), 「표로」 = SQL. 앱이 그 문장을 실행하고 시연 모드면 결과를 가린다.
 * 그래프에는 표의 COMMENT 같은 설명이 없어 LLM 이 'VM = Instance'·관계 방향을 모른다 — 안내문을 질문 뒤에 붙여 보낸다(화면에 그대로 보인다).
 * 실측(샘플·실제, gpt-oss-120b): 안내문 없이 그래프 질문 6개 중 1~2개, 붙이면 거의 다 맞힌다. 그래도 LLM 이라 같은 질문에 다른 문장이 나올 수 있다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { MessageSquareText, Sparkles, Wrench, AlertTriangle, Info } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Toggle from '@/components/ui/Toggle.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import { fromAskAnswer } from '@/lib/normalize'
import type { AskAnswer, AskMode } from '@/lib/graph'
import { useGraphStore } from '@/stores/graph'

const g = useGraphStore()
const route = useRoute()
const text = ref('')
const showHint = ref(false)
onMounted(async () => {
  await g.loadAsk()
  // `?run=1` — 시연용: 첫 예시를 바로 묻는다 (설계서 05 §3.3)
  const first = g.askMeta?.examples[0]
  if (route.query.run !== undefined && g.askMeta?.ready && first && !g.answers.length) void submit(first.q, first.mode)
})
watch(() => g.source, () => { void g.loadAsk(true) })

const m = computed(() => g.askMeta)
const MODE_LABEL: Record<AskMode, string> = { pgq: '그래프로 (SQL/PGQ)', sql: '표로 (SQL)' }
const modeOptions = [
  { value: 'pgq', label: MODE_LABEL.pgq, hint: '관계를 묻는 질문 — 무엇이 무엇을 쓰나, 지우면 무엇이 영향받나' },
  { value: 'sql', label: MODE_LABEL.sql, hint: '상태를 묻는 질문 — 점검 결과·변경 이력·태그는 그래프에 없고 표에 있다' },
]
const exByMode = computed(() => (['pgq', 'sql'] as AskMode[]).map((mode) => ({ mode, list: (m.value?.examples ?? []).filter((e) => e.mode === mode) })))
const busy = computed(() => g.busy === 'ask')

async function submit(q?: string, mode?: AskMode) {
  const v = (q ?? text.value).trim()
  if (!v || busy.value) return
  if (mode) g.askMode = mode
  text.value = v
  await g.ask(v, g.askMode)
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); void submit() }
}
const STAGE_TITLE: Record<string, string> = {
  generate: 'Select AI 가 실행할 문장을 만들지 못했습니다',
  check: '만들어진 문장을 실행하지 않았습니다',
  run: '만들어진 문장이 실행 중에 실패했습니다',
}
const rowsOf = (a: AskAnswer) => fromAskAnswer(a)
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="자연어로 묻기" subtitle="Select AI 가 질문을 SQL/PGQ(그래프) 또는 SQL(표)로 바꾸고, 앱이 실행합니다 — 시연 모드면 결과의 OCID·IP·이메일을 가립니다" :icon="MessageSquareText">
      <LoadingBlock v-if="g.busy === 'askmeta' && !m" compact label="질문 준비 중…" />
      <template v-else-if="m">
        <!-- 프로필이 없으면 만들기부터 -->
        <div v-if="!m.ready" class="flex flex-col gap-2 px-3 py-3 rounded-md mb-4 text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
          <div class="flex items-center gap-2"><Wrench :size="15" :stroke-width="1.75" style="color: var(--accent-warm);" />
            질문용 Select AI 프로필이 없습니다 — {{ m.profiles.filter((p) => !p.exists).map((p) => p.name).join(' · ') }}</div>
          <div class="text-xs" style="color: var(--text-secondary);">
            그래프용(object_list = ENV_GRAPH)과 표용(ENV 표 6개) 두 개를 만듭니다. 모델·크리덴셜은 기준 프로필 <span class="font-mono">{{ m.base_profile ?? '(없음)' }}</span> 을 따릅니다.
          </div>
          <div><Button size="sm" :busy="g.busy === 'setup'" :disabled="!m.base_profile" @click="g.setupAskProfiles()">질문용 프로필 만들기</Button></div>
        </div>
        <SqlBlock v-if="g.askSetup?.sql_executed" class="mb-4" :code="g.askSetup.sql_executed" label="실행한 PL/SQL — 프로필 만들기" max-height="220px" />

        <div class="flex flex-wrap items-center gap-x-4 gap-y-2 mb-3">
          <Segmented :options="modeOptions" :model-value="g.askMode" @update:model-value="(v: string) => g.askMode = v as AskMode" />
          <Toggle v-model="g.useHint" label="안내문 붙이기" hint="질문 뒤에 스키마 설명(값의 뜻·관계 방향·예약어 주의)을 붙여 보낸다 — 끄면 그래프 쪽 정답률이 크게 떨어진다" />
          <button type="button" class="link" @click="showHint = !showHint">{{ showHint ? '안내문 접기' : '안내문 보기' }}</button>
          <span class="flex-1"></span>
          <span class="text-xs" style="color: var(--text-muted);"><template v-if="m.model">모델 <span class="font-mono">{{ m.model }}</span> · </template>프로필 <span class="font-mono">{{ m.profiles.find((p) => p.mode === g.askMode)?.name }}</span></span>
        </div>
        <pre v-if="showHint" class="hint">{{ m.hints[g.askMode] }}</pre>

        <div class="flex items-start gap-2">
          <textarea v-model="text" rows="2" class="q" :placeholder="g.askMode === 'pgq' ? '예: 이 DB 를 쓰는 리소스는?  ·  이 VCN 을 지우면 영향받는 것은?' : '예: 기한이 지난 리소스는?  ·  프로젝트별 리소스 수는?'"
            :disabled="!m.ready" maxlength="400" @keydown="onKey"></textarea>
          <Button :busy="busy" :disabled="!m.ready || !text.trim()" @click="submit()"><Sparkles :size="14" :stroke-width="1.75" /> 묻기</Button>
        </div>

        <div class="mt-3 flex flex-col gap-1.5">
          <div v-for="grp in exByMode" :key="grp.mode" class="flex flex-wrap items-center gap-1.5 text-xs">
            <span class="shrink-0" style="color: var(--text-muted); min-width: 92px;">{{ grp.mode === 'pgq' ? '그래프로 묻기' : '표로 묻기' }}</span>
            <button v-for="e in grp.list" :key="e.q" type="button" class="chip" :disabled="!m.ready || busy" @click="submit(e.q, e.mode)">{{ e.q }}</button>
          </div>
        </div>
      </template>
      <div v-if="g.lastError" class="mt-3 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ g.lastError }}</div>
    </Card>

    <LoadingBlock v-if="busy" compact label="Select AI 가 문장을 만드는 중… (보통 3~10초)" />
    <EmptyState v-if="!g.answers.length && !busy" :icon="MessageSquareText" title="질문을 입력하거나 예시를 누르세요"
      desc="관계는 그래프로(SQL/PGQ), 점검 결과·변경 이력 같은 상태는 표로(SQL) 묻는 것이 맞습니다. 만들어진 문장을 그대로 보여 주니, 결과가 이상하면 문장부터 보세요." compact />

    <Card v-for="a in g.answers" :key="a.at" :title="a.question" :icon="a.mode === 'pgq' ? Sparkles : MessageSquareText" compact>
      <template #actions>
        <div class="flex flex-wrap items-center gap-1.5">
          <Badge :tone="a.mode === 'pgq' ? 'primary' : 'default'">{{ a.mode === 'pgq' ? 'SQL/PGQ' : 'SQL' }}</Badge>
          <Badge v-if="!a.hint_used" tone="warm">안내문 없이</Badge>
          <Badge v-if="a.model" tone="code">{{ a.model }}</Badge>
          <Badge tone="code" title="Select AI 가 문장을 만드는 데 걸린 시간">생성 {{ fmtMs(a.gen_ms) }}</Badge>
          <Badge v-if="a.run_ms != null" tone="code" title="앱이 문장을 실행한 시간">실행 {{ fmtMs(a.run_ms) }}</Badge>
        </div>
      </template>
      <template v-if="a.stage !== 'done'">
        <div class="flex items-start gap-2 px-3 py-2.5 rounded-md text-sm mb-2" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
          <AlertTriangle :size="15" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-warm);" />
          <div class="min-w-0">
            <div class="font-medium">{{ STAGE_TITLE[a.stage] }}</div>
            <pre class="err">{{ a.error }}</pre>
            <div class="text-xs mt-1" style="color: var(--text-secondary);">LLM 이 만드는 문장이라 같은 질문도 다시 물으면 될 때가 있습니다. 질문을 더 구체적으로(이름·단계 수) 바꿔 보세요.</div>
          </div>
        </div>
        <Button variant="secondary" size="sm" :busy="busy" @click="submit(a.question, a.mode)">다시 묻기</Button>
      </template>
      <SqlBlock v-if="a.sql" :code="a.sql" :label="a.mode === 'pgq' ? 'Select AI 가 만든 SQL/PGQ' : 'Select AI 가 만든 SQL'" :badge="a.mode === 'pgq' ? 'GRAPH_TABLE' : undefined" max-height="260px" />
      <template v-if="a.stage === 'done'">
        <div class="mt-2"><ResultTable :rows="rowsOf(a)" dense max-height="340px" empty-text="0행 — 조건에 맞는 리소스가 없습니다." /></div>
        <div class="mt-1.5 flex items-center gap-1.5 text-xs" style="color: var(--text-muted);">
          <Info :size="12" :stroke-width="1.75" />
          <span><template v-if="a.truncated">앞 {{ fmtNum(m?.max_rows ?? 200) }}행만 · </template><template v-if="a.masked">가림 켜짐 · </template>AI_QUERY_LOG #{{ a.log_id ?? '—' }} — NL2SQL › 이력에서 다시 볼 수 있습니다</span>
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
