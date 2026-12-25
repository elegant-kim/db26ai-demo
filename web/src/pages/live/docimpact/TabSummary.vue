<script setup lang="ts">
/** 서브탭 상단 카드의 요약 두 줄 — 글의 정본은 lib/live.ts 의 DOCIMPACT_SUMMARY */
import { DOCIMPACT_SUMMARY } from '@/lib/live'

defineProps<{ tab: keyof typeof DOCIMPACT_SUMMARY }>()
</script>

<template>
  <div class="summary"><p v-for="t in DOCIMPACT_SUMMARY[tab]" :key="t">{{ t }}</p></div>
</template>

<style scoped>
.summary { margin-bottom: 16px; padding-bottom: 14px; border-bottom: 1px solid var(--border-default); }
p { margin: 0; font-size: 13.5px; line-height: 1.65; color: var(--text-secondary); word-break: keep-all; }
p:first-child { font-size: 14.5px; font-weight: 500; color: var(--text-primary); }
</style>
