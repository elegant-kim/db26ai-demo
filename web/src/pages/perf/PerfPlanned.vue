<script setup lang="ts">
/**
 * 아직 만들지 않은 서브탭의 자리 — 무엇이 들어오고 몇 단계에서 만드는지를 그대로 보여 준다.
 * `title` 을 주면 이미 있는 서브탭 아래에 "앞으로 더해질 것" 으로 붙는다(1.분석). `badge` 를 주면 "구축 N단계" 대신 그 글(단계가 아니라 받을 것을 기다리는 일).
 */
import { computed } from 'vue'
import { Hammer } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import { perfTab, type PerfTabId } from '@/lib/perf'

const props = defineProps<{ tab: PerfTabId; title?: string; phase?: number; badge?: string }>()
const def = computed(() => perfTab(props.tab))
const phase = computed(() => props.phase ?? def.value.phase)
</script>

<template>
  <Card :title="title || `${def.label} — 준비 중`" :icon="title ? undefined : Hammer"
    :subtitle="title ? undefined : '이 서브탭은 아직 자리만 있습니다. 아래가 여기에 들어올 내용입니다.'">
    <template #actions><Badge tone="info">{{ badge || `구축 ${phase}단계` }}</Badge></template>
    <ul class="m-0 p-0 list-none flex flex-col">
      <li v-for="(it, i) in def.items" :key="it.name" class="py-2.5 flex flex-col sm:flex-row sm:items-baseline gap-1 sm:gap-4"
        :style="{ borderTop: i ? '1px solid var(--border-default)' : 'none' }">
        <span class="text-sm font-medium shrink-0 sm:w-52" style="color: var(--text-primary);">{{ it.name }}</span>
        <span class="text-sm" style="color: var(--text-secondary); line-height: 1.55;">{{ it.desc }}</span>
      </li>
    </ul>
  </Card>
</template>
