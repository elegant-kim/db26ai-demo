<script setup lang="ts">
/** JOIN · MATCH 비교의 한쪽 — 실행한 문장 · 리턴 결과 · 실행계획. */
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import type { PgqPlan } from '@/lib/graph'
import type { Rows } from '@/lib/normalize'

withDefaults(defineProps<{ rows: Rows; plan: PgqPlan; label: string; badge?: string; truncated?: boolean }>(), { badge: '', truncated: false })
</script>

<template>
  <div class="min-w-0">
    <SqlBlock :code="rows.sql" :label="label" :badge="badge || undefined" max-height="300px" />
    <div class="mt-2"><ResultTable :rows="rows" dense max-height="340px" /></div>
    <p v-if="truncated" class="text-xs m-0 mt-1" style="color: var(--text-muted);">200건까지만 표시</p>
    <details class="mt-2">
      <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">실행계획</summary>
      <ErrorBox v-if="plan.error" class="mt-2" mono :message="plan.error" />
      <div v-else-if="plan.text" class="mt-2"><SqlBlock :code="plan.text" label="DBMS_XPLAN" lang="text" max-height="300px" /></div>
    </details>
  </div>
</template>
