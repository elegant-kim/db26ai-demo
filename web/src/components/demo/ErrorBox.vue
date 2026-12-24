<script setup lang="ts">
/**
 * 오류 상자 — 화면 안에 오류 원문을 보이는 한 가지 모양 (2026-12-25, 메뉴마다 인라인 style 로 복사돼 있던 것을 모았다).
 * message 가 비면 아무것도 그리지 않는다. 슬롯에는 다음 행동(다시 시도 단추 · 안내 한 줄)을 둔다.
 */
import { AlertTriangle } from 'lucide-vue-next'

withDefaults(defineProps<{ message?: string | null; title?: string; mono?: boolean }>(), { message: '', title: '', mono: false })
</script>

<template>
  <div v-if="message" role="alert" class="flex items-start gap-2 px-3 py-2.5 rounded-md text-sm"
    style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">
    <AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-negative);" />
    <div class="min-w-0 flex-1">
      <div v-if="title" class="font-semibold mb-0.5">{{ title }}</div>
      <div :class="mono ? 'font-mono text-xs break-all' : 'break-words'" style="white-space: pre-wrap;">{{ message }}</div>
      <div v-if="$slots.default" class="mt-1.5 text-xs" style="color: var(--text-secondary);"><slot /></div>
    </div>
  </div>
</template>
