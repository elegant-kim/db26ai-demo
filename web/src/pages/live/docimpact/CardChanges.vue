<script setup lang="ts">
/** 선택한 개정 조항의 변경 내역 — 바뀐 항 · 호마다 유형과 개정 전후 글. 조항이 셋 이상이면 접어 둔다. */
import { computed, ref, watch } from 'vue'
import { ChevronDown, ChevronRight } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import { CHANGE_TONE, type Card } from '@/lib/docimpact'
import TextDiff from './TextDiff.vue'

const props = defineProps<{ cards: Card[] }>()
const emit = defineEmits<{ open: [node: string] }>()
const said = ref<boolean | null>(null)
const opened = computed(() => said.value ?? props.cards.length <= 2)
watch(() => props.cards.map((c) => c.node).join(), () => { said.value = null })
const rows = computed(() => props.cards.flatMap((c) => [...c.rows].sort((a, b) => a.name.localeCompare(b.name, 'ko', { numeric: true }))))
</script>

<template>
  <div class="mt-3 flex items-start gap-3">
    <button type="button" class="head" :aria-expanded="opened" @click="said = !opened">변경 내역<component :is="opened ? ChevronDown : ChevronRight" :size="13" :stroke-width="2" /></button>
    <span v-if="!opened" class="count">{{ rows.length }}건</span>
    <ul v-else class="list">
      <li v-for="r in rows" :key="r.unit">
        <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Badge v-for="t in r.types" :key="t" :tone="CHANGE_TONE[t] ?? 'default'">{{ t }}</Badge>
          <button type="button" class="nm" @click="emit('open', r.unit)">{{ r.name }}</button>
          <span v-if="r.old_label && r.new_label && r.old_label !== r.new_label" class="mut">개정 전 {{ r.old_label }}</span>
        </div>
        <p v-if="r.old !== r.new"><TextDiff :before="r.old" :after="r.new" /></p>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.head { display: inline-flex; align-items: center; gap: 2px; padding: 2px 0; border: none; background: transparent; font-size: 12px; color: var(--text-muted); white-space: nowrap; }
.head:hover { color: var(--text-primary); }
.count { padding-top: 2px; font-size: 12px; color: var(--text-secondary); }
.list { flex: 1; min-width: 0; max-height: 236px; margin: 0; padding: 0; overflow-y: auto; list-style: none; }
.list li + li { margin-top: 9px; }
.nm { padding: 0; border: none; background: transparent; font-size: 13px; font-weight: 600; color: var(--text-primary); text-align: left; }
.nm:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.mut { font-size: 12.5px; color: var(--text-muted); }
p { margin: 3px 0 0; font-size: 13px; line-height: 1.7; color: var(--text-secondary); }
</style>
