<script setup lang="ts">
/** JOIN · MATCH 비교의 직접 입력 — 문장 둘(채운 쪽만 실행). 검사 · 실행은 서버(app/envask.py `compare_custom`). ⌘/Ctrl+Enter = 실행. */
import { computed } from 'vue'
import { GitCompareArrows } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import PgqResult from './PgqResult.vue'
import { useGraphStore } from '@/stores/graph'

const g = useGraphStore()
const FIELDS = [
  { key: 'sql', label: '관계형 SQL', placeholder: 'SELECT … FROM env_resource …' },
  { key: 'pgq', label: 'SQL/PGQ', placeholder: 'SELECT … FROM GRAPH_TABLE (env_graph MATCH … COLUMNS (…))' },
] as const
const empty = computed(() => !g.customSql.sql.trim() && !g.customSql.pgq.trim())
const run = () => { void g.compareCustom() }
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-3">
      <label v-for="f in FIELDS" :key="f.key" class="flex flex-col gap-1 min-w-0">
        <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ f.label }}</span>
        <textarea v-model="g.customSql[f.key]" rows="12" spellcheck="false" maxlength="8000" :placeholder="f.placeholder"
          class="w-full rounded-md px-3 py-2 font-mono text-xs resize-y"
          style="background: var(--bg-surface); color: var(--text-primary); border: 1px solid var(--border-default);"
          @keydown.meta.enter.prevent="run" @keydown.ctrl.enter.prevent="run" />
      </label>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <Button :busy="g.busy === 'custom'" :disabled="empty" @click="run">비교 실행</Button>
      <span class="text-xs" style="color: var(--text-muted);">SELECT 한 문장 · ENV_ 테이블과 ENV_GRAPH · 200건 · 60초<template v-if="g.mask"> · 가림 중: 값 변환 함수와 || 제외</template></span>
    </div>
    <ErrorBox mono :message="g.customError" />
    <LoadingBlock v-if="g.busy === 'custom'" compact label="실행 중" />
    <PgqResult v-else-if="g.customResult" :result="g.customResult" />
    <EmptyState v-else-if="!g.customError" :icon="GitCompareArrows" title="비교 실행" desc="입력한 문장을 읽기 전용으로 실행 — 채운 쪽만" compact />
  </div>
</template>
