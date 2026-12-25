<script setup lang="ts">
/** 라이브 데모에서 넘겨받은 쿼리의 표시 줄 — 돌아갈 주소가 있을 때만 그린다. */
import { ArrowLeft } from 'lucide-vue-next'
defineProps<{ back: string }>()
</script>

<template>
  <div v-if="back" class="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 rounded-md text-xs" style="background: var(--accent-info-soft); color: var(--text-primary);">
    <span>라이브 데모 · 문서변경 영향도 (자연어)질의의 쿼리</span>
    <span class="flex-1"></span>
    <RouterLink :to="back" class="inline-flex items-center gap-1" style="color: var(--accent-primary);"><ArrowLeft :size="13" :stroke-width="1.75" /> 라이브 데모로 돌아가기</RouterLink>
  </div>
</template>
