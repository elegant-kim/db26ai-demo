<script setup lang="ts">
/**
 * 자연어 질문 화면의 보이는 부분 — 프로필 상태 · 안내문 · 입력줄 · 예시 · 생성된 문장 · 결과 (2026-12-25, EnvAsk 에서 갈라냈다).
 * 호출과 상태는 쓰는 쪽이 갖는다: EnvAsk(OCI 환경 — ③ · ⑤), pages/graph/pgx/PgxAsk(Property Graph 의 예제 세트).
 */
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
import { fmtMs } from '@/lib/format'
import { fromAskAnswer } from '@/lib/normalize'
import type { AskItem, AskViewMeta } from '@/lib/ask'

defineProps<{
  title: string
  meta: AskViewMeta | null
  busy: '' | 'meta' | 'setup' | 'ask'
  error: string | null
  answers: AskItem[]
  missing: string[]           // 없는 프로필의 이름
  setupNote: string           // 프로필을 만들면 생기는 것
  setupSql: string | null     // 방금 실행한 PL/SQL
  profileName: string
  hint: string
  examples: string[]
}>()
const emit = defineEmits<{ setup: []; submit: [q?: string]; reload: [] }>()
const text = defineModel<string>('text', { required: true })
const useHint = defineModel<boolean>('useHint', { required: true })
const showHint = defineModel<boolean>('showHint', { required: true })

function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); emit('submit') }
}
const STAGE_TITLE: Record<string, string> = {
  generate: 'SQL 생성 실패',
  check: '실행하지 않은 SQL',
  run: 'SQL 실행 실패',
}
const rowsOf = (a: AskItem) => fromAskAnswer(a)
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card :title="title" :icon="MessageSquareText"
      subtitle="Select AI showsql → 앱 실행">
      <LoadingBlock v-if="busy === 'meta' && !meta" compact label="조회 중" />
      <template v-else-if="meta">
        <!-- 프로필이 없으면 만들기부터 -->
        <div v-if="!meta.ready" class="flex flex-col gap-2 px-3 py-3 rounded-md mb-4 text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
          <div class="flex items-center gap-2"><Wrench :size="15" :stroke-width="1.75" style="color: var(--accent-warm);" />
            질문용 Select AI 프로필이 없습니다 — {{ missing.join(' · ') }}</div>
          <div class="text-xs" style="color: var(--text-secondary);">
            {{ setupNote }} — 기준 프로필 <span class="font-mono">{{ meta.base_profile ?? '(없음)' }}</span>
          </div>
          <div><Button size="sm" :busy="busy === 'setup'" :disabled="!meta.base_profile" @click="emit('setup')">질문용 프로필 만들기</Button></div>
        </div>
        <SqlBlock v-if="setupSql" class="mb-4" :code="setupSql" label="실행한 PL/SQL — 프로필 만들기" max-height="220px" />

        <div class="flex flex-wrap items-center gap-x-4 gap-y-2 mb-3">
          <Toggle v-model="useHint" label="안내문 붙이기" hint="질문에 스키마 설명 추가" />
          <button type="button" class="link" @click="showHint = !showHint">{{ showHint ? '안내문 접기' : '안내문 보기' }}</button>
          <span class="flex-1"></span>
          <span class="text-xs" style="color: var(--text-muted);"><template v-if="meta.model">모델 <span class="font-mono">{{ meta.model }}</span> · </template>프로필 <span class="font-mono">{{ profileName }}</span></span>
        </div>
        <pre v-if="showHint" class="hint">{{ hint }}</pre>

        <div class="flex items-start gap-2">
          <textarea v-model="text" rows="2" class="q" placeholder="질문 입력"
            :disabled="!meta.ready" maxlength="400" @keydown="onKey"></textarea>
          <Button :busy="busy === 'ask'" :disabled="!meta.ready || !text.trim()" @click="emit('submit')"><Sparkles :size="14" :stroke-width="1.75" /> 묻기</Button>
        </div>

        <div v-if="examples.length" class="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
          <span class="shrink-0 mr-1" style="color: var(--text-muted);">예시</span>
          <button v-for="q in examples" :key="q" type="button" class="chip" :disabled="!meta.ready || busy === 'ask'" @click="emit('submit', q)">{{ q }}</button>
        </div>
      </template>
      <ErrorBox class="mt-3" :message="error"><Button size="sm" variant="ghost" :busy="busy === 'meta'" @click="emit('reload')">다시 조회</Button></ErrorBox>
    </Card>

    <LoadingBlock v-if="busy === 'ask'" compact label="SQL 생성 중" />
    <EmptyState v-if="!answers.length && busy !== 'ask'" :icon="MessageSquareText" :title="examples.length ? '질문 입력 또는 예시 선택' : '질문 입력'" compact />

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
        <Button variant="secondary" size="sm" :busy="busy === 'ask'" @click="emit('submit', a.question)">다시 묻기</Button>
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
