<script setup lang="ts">
/** 화면의 숫자 · 목록을 만든 SQL — 접어 둔 「조회 SQL」. 문장의 글만 싣는다(값은 bind). */
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { fmtMs } from '@/lib/format'
import type { EnvSql } from '@/lib/graph'

withDefaults(defineProps<{ queries?: EnvSql[]; elapsedMs?: number | null }>(), { queries: () => [], elapsedMs: null })
</script>

<template>
  <details v-if="queries.length">
    <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">조회 SQL {{ queries.length }}건<template v-if="elapsedMs != null"> · 소요 시간 {{ fmtMs(elapsedMs) }}</template></summary>
    <div class="mt-2 flex flex-col gap-2">
      <SqlBlock v-for="q in queries" :key="q.label" :code="q.sql" :label="q.label" max-height="180px" />
    </div>
  </details>
</template>
