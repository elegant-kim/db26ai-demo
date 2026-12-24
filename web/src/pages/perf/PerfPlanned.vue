<script setup lang="ts">
/**
 * 아직 만들지 않은 서브탭의 자리 — 무엇이 들어올지 보여 준다.
 * 이미 있는 서브탭 아래에 붙이던 「앞으로 더해질 것」 은 2026-12-07 에 뺐다(화면 글 줄이기) — 그 목록은 설계서 07 과 사용 설명서 ⑤ 에 있다.
 */
import { computed } from 'vue'
import { Hammer } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import { perfTab, type PerfTabId } from '@/lib/perf'

const props = defineProps<{ tab: PerfTabId }>()
const def = computed(() => perfTab(props.tab))
</script>

<template>
  <Card :title="`${def.label} — 준비 중`" :icon="Hammer">
    <ul class="m-0 p-0 list-none flex flex-col">
      <li v-for="(it, i) in def.items ?? []" :key="it.name" class="py-2.5 flex flex-col sm:flex-row sm:items-baseline gap-1 sm:gap-4"
        :style="{ borderTop: i ? '1px solid var(--border-default)' : 'none' }">
        <span class="text-sm font-medium shrink-0 sm:w-52" style="color: var(--text-primary);">{{ it.name }}</span>
        <span class="text-sm" style="color: var(--text-secondary); line-height: 1.55;">{{ it.desc }}</span>
      </li>
    </ul>
  </Card>
</template>
