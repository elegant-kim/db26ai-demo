<script setup lang="ts">
/** 선택한 개정 조항의 변경 내역 — 바뀐 항 · 호마다 유형과 개정 전후 글. */
import { computed } from 'vue'
import Badge from '@/components/ui/Badge.vue'
import { CHANGE_TONE, type Card } from '@/lib/docimpact'
import TextDiff from './TextDiff.vue'

const props = defineProps<{ cards: Card[] }>()
const emit = defineEmits<{ open: [node: string] }>()
const rows = computed(() => props.cards.flatMap((c) => [...c.rows].sort((a, b) => a.name.localeCompare(b.name, 'ko', { numeric: true }))))
</script>

<template>
  <ul>
    <li v-for="r in rows" :key="r.unit">
      <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Badge v-for="t in r.types" :key="t" :tone="CHANGE_TONE[t] ?? 'default'">{{ t }}</Badge>
        <button type="button" @click="emit('open', r.unit)">{{ r.name }}</button>
        <span v-if="r.old_label && r.new_label && r.old_label !== r.new_label" class="was">개정 전 {{ r.old_label }}</span>
      </div>
      <p v-if="r.old !== r.new"><TextDiff :before="r.old" :after="r.new" /></p>
    </li>
  </ul>
</template>

<style scoped>
ul { margin: 0; padding: 0; list-style: none; }
li { padding: 9px 12px; }
li + li { border-top: 1px solid var(--border-default); }
button { padding: 0; border: none; background: transparent; font-size: 13px; font-weight: 600; color: var(--text-primary); text-align: left; }
button:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.was { font-size: 12.5px; color: var(--text-muted); }
p { margin: 4px 0 0; font-size: 13px; line-height: 1.7; color: var(--text-secondary); }
</style>
