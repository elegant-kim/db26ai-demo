<script setup lang="ts">
/** 내규 간 불일치 — 이번 개정과 무관하게 하위 내규의 기준 수치가 상위 내규의 기준에 못 미치는 것. */
import { Scale } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import type { ImpactView } from '@/lib/docimpact'

defineProps<{ view: ImpactView }>()
const emit = defineEmits<{ open: [node: string] }>()
</script>

<template>
  <Card title="내규 간 불일치" :icon="Scale">
    <EmptyState v-if="!view.conflicts.length" :icon="Scale" title="불일치 없음" compact />
    <div v-else class="overflow-x-auto">
      <table>
        <thead><tr><th>하위 내규 조항</th><th>요건</th><th>기준</th><th>상위 내규 조항</th><th>요건</th><th>기준</th><th>판정</th></tr></thead>
        <tbody>
          <tr v-for="(c, i) in view.conflicts" :key="i">
            <template v-for="x in [c.lower, c.upper]" :key="x.requirement"><td><button type="button" @click="emit('open', x.unit)">{{ x.name }}</button></td><td>{{ x.label }}</td><td class="nw">{{ x.amount }}</td></template>
            <td class="nw"><Badge tone="warm">{{ c.verdict_label }}</Badge><Badge v-if="c.in_worklist" tone="info" class="ml-1.5">정비 목록 포함</Badge></td>
          </tr>
        </tbody>
      </table>
    </div>
  </Card>
</template>

<style scoped>
table { width: 100%; min-width: 900px; border-collapse: collapse; font-size: 13.5px; }
th { padding: 7px 10px; text-align: left; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); border-bottom: 1px solid var(--border-strong); white-space: nowrap; }
td { padding: 9px 10px; border-bottom: 1px solid var(--border-default); vertical-align: top; color: var(--text-primary); }
.nw { white-space: nowrap; }
button { padding: 0; border: none; background: transparent; font-size: 13.5px; color: var(--text-primary); text-align: left; }
button:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
</style>
