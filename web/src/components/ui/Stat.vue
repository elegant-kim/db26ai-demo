<script setup lang="ts">
import type { LucideIcon } from 'lucide-vue-next'

// size: md = 값을 한 단계 작게(SQL ID 처럼 긴 값 — ⑥ DB성능관리가 쓴다). 그래도 넘치면 줄을 바꾼다(잘려 카드 밖으로 나가지 않게)
interface Props { label: string; value: string | number; hint?: string; tone?: 'default' | 'positive' | 'negative' | 'warm'; icon?: LucideIcon; size?: 'md' | 'lg' }
const props = withDefaults(defineProps<Props>(), { tone: 'default', size: 'lg' })
const toneColor: Record<string, string> = {
  default: 'var(--text-primary)', positive: 'var(--accent-positive)', negative: 'var(--accent-negative)', warm: 'var(--accent-warm)',
}
</script>

<template>
  <div class="border" style="background: var(--bg-elevated); border-color: var(--border-default); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: var(--space-5);">
    <div class="flex items-center gap-2 mb-2">
      <component v-if="props.icon" :is="props.icon" :size="16" :stroke-width="1.75" style="color: var(--text-secondary);" />
      <span class="text-sm" style="color: var(--text-secondary);">{{ props.label }}</span>
    </div>
    <div class="font-semibold tabular-nums" :class="props.size === 'md' ? 'text-lg' : 'text-2xl'" :style="{ color: toneColor[props.tone], overflowWrap: 'anywhere' }">{{ props.value }}</div>
    <div v-if="props.hint" class="text-xs mt-1" style="color: var(--text-muted);">{{ props.hint }}</div>
  </div>
</template>
