<script setup lang="ts">
/** 나눔마다 맨 위의 결론 한 문장 + 받치는 한 줄. */
import type { Lead } from '@/lib/graphCommon'

defineProps<{ lead: Lead }>()
</script>

<template>
  <div class="gc-lead">
    <p class="gc-lead-text">{{ lead.text }}</p>
    <p class="gc-lead-sub">{{ lead.sub }}</p>
  </div>
</template>

<style scoped>
.gc-lead {
  border-left: 3px solid var(--accent-primary); background: var(--accent-primary-soft);
  border-radius: 0 var(--radius-card) var(--radius-card) 0; padding: 16px 20px;
}
.gc-lead-text { margin: 0; font-size: 19px; font-weight: 600; line-height: 1.5; color: var(--text-primary); letter-spacing: -0.01em; }
.gc-lead-sub { margin: 6px 0 0; font-size: 14px; line-height: 1.6; color: var(--text-secondary); }
</style>
