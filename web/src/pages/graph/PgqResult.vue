<script setup lang="ts">
/** JOIN · MATCH 비교의 결과 — 예시와 직접 입력이 같이 쓴다. 한쪽만 실행했으면 그쪽만 보인다. */
import { computed } from 'vue'
import CompareView from '@/components/demo/CompareView.vue'
import Badge from '@/components/ui/Badge.vue'
import PgqSide from './PgqSide.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import type { PgqCompare } from '@/lib/graph'
import { rowsEqual } from '@/lib/normalize'

const props = defineProps<{ result: PgqCompare }>()
const equal = computed(() => (!props.result.sql.error && !props.result.pgq.error) ? rowsEqual(props.result.sql, props.result.pgq) : null)
const lines = (s?: string) => (s ? s.split('\n').length : 0)
const one = computed(() => {
  const r = props.result
  if (r.has.sql && r.has.pgq) return null
  return r.has.sql
    ? { title: '관계형 SQL', rows: r.sql, plan: r.sqlPlan, label: 'SQL', badge: '', truncated: r.truncated.sql }
    : { title: 'SQL/PGQ', rows: r.pgq, plan: r.pgqPlan, label: 'SQL/PGQ', badge: 'GRAPH_TABLE', truncated: r.truncated.pgq }
})
</script>

<template>
  <div v-if="one" class="flex flex-col gap-2">
    <div class="flex items-center justify-between gap-2">
      <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ one.title }}</span>
      <div class="flex items-center gap-1.5">
        <Badge v-if="!one.rows.error" tone="default">{{ fmtNum(one.rows.rows.length) }}건</Badge>
        <Badge v-if="one.rows.elapsedMs != null" tone="code" title="소요 시간">{{ fmtMs(one.rows.elapsedMs) }}</Badge>
        <Badge v-if="one.rows.error" tone="negative">오류</Badge>
      </div>
    </div>
    <PgqSide :rows="one.rows" :plan="one.plan" :label="one.label" :badge="one.badge" :truncated="one.truncated" />
  </div>
  <CompareView v-else
    :left="{ title: `기존 SQL (JOIN) · ${lines(result.sql.sql)}줄`, elapsedMs: result.sql.elapsedMs, error: result.sql.error, rowCount: result.sql.rows.length }"
    :right="{ title: `SQL/PGQ (MATCH) · ${lines(result.pgq.sql)}줄`, elapsedMs: result.pgq.elapsedMs, error: result.pgq.error, rowCount: result.pgq.rows.length, badge: '26ai' }"
    :equal="equal">
    <template #left><PgqSide :rows="result.sql" :plan="result.sqlPlan" label="SQL" :truncated="result.truncated.sql" /></template>
    <template #right><PgqSide :rows="result.pgq" :plan="result.pgqPlan" label="SQL/PGQ" badge="GRAPH_TABLE" :truncated="result.truncated.pgq" /></template>
  </CompareView>
</template>
