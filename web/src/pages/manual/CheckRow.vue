<script setup lang="ts">
/** 점검 항목 한 줄 — 상태 아이콘 · 이름 · 값 · (문제 · 주의) 사유 · 열기. */
import { CircleCheck, CircleMinus, CircleX, TriangleAlert, type LucideIcon } from 'lucide-vue-next'
import { STATUS_COLOR, STATUS_LABEL, type CheckItem, type CheckStatus } from '@/lib/selfcheck'

defineProps<{ item: CheckItem; group?: string }>()

const ICON: Record<CheckStatus, LucideIcon> = { fail: CircleX, warn: TriangleAlert, ok: CircleCheck, skip: CircleMinus }
</script>

<template>
  <li class="flex items-start gap-2 py-2 text-sm" style="border-bottom: 1px solid var(--border-default);">
    <component :is="ICON[item.status]" :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" :style="{ color: STATUS_COLOR[item.status] }" role="img" :aria-label="STATUS_LABEL[item.status]" />
    <div class="min-w-0 flex-1 flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
      <span class="font-medium" style="color: var(--text-primary);"><template v-if="group">{{ group }} · </template>{{ item.label }}</span>
      <span class="tabular-nums break-all" style="color: var(--text-secondary);">{{ item.value }}</span>
      <span v-if="item.status !== 'ok' && item.detail" class="basis-full text-xs break-all" style="color: var(--text-muted);">{{ item.detail }}</span>
    </div>
    <RouterLink v-if="item.link && item.link !== '/manual?sub=check'" :to="item.link" class="shrink-0 text-xs underline" style="color: var(--accent-primary);">열기</RouterLink>
  </li>
</template>
