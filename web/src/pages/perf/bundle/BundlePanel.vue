<script setup lang="ts">
/** 패널 하나 — 서버가 정한 종류(stats · kv · table · line · bar)대로 그린다. 색은 토큰 이름으로 받아 여기서 푼다. */
import { computed } from 'vue'
import Card from '@/components/ui/Card.vue'
import Stat from '@/components/ui/Stat.vue'
import LineChart from '@/components/ui/LineChart.vue'
import BarChart from '@/components/ui/BarChart.vue'
import KvGrid from '@/components/demo/KvGrid.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import type { Rows } from '@/lib/normalize'
import { fmtNum } from '@/lib/format'
import type { Panel } from '@/lib/perfBundle'

const props = defineProps<{ panel: Panel }>()

// 계열 색 — 서버가 준 토큰(대기 class)이 있으면 그것, 없으면 범주 색을 차례로
const PALETTE = ['cat-2', 'cat-1', 'cat-3', 'cat-4', 'cat-5', 'cat-6', 'cat-7', 'cat-8', 'wait-system-io', 'wait-other', 'wait-configuration', 'wait-scheduler']
const cssVar = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim()

const rows = computed<Rows>(() => {
  const p = props.panel
  if (p.type !== 'table') return { columns: [], rows: [] }
  const seen = new Map<string, number>()
  const cols = p.columns.map((c) => { const n = (seen.get(c) ?? 0) + 1; seen.set(c, n); return n > 1 ? `${c} (${n})` : c })   // 같은 이름의 열이 둘이어도 값이 겹치지 않게
  return { columns: cols, rows: p.rows.map((r) => Object.fromEntries(cols.map((c, i) => [c, r[i] ?? null]))) }
})
const datasets = computed(() => {
  const p = props.panel
  if (p.type !== 'line' && p.type !== 'bar') return []
  return p.series.map((s, i) => ({ label: s.name, data: s.data, color: cssVar(s.color || PALETTE[i % PALETTE.length]) || undefined }))
})
// x 라벨이 전부 같은 날이면 시각만 — 좁은 차트에서 눈금이 읽힌다
const labels = computed(() => {
  const p = props.panel
  if (p.type !== 'line' && p.type !== 'bar') return []
  const isTime = p.labels.length > 0 && p.labels.every((l) => /^\d{4}-\d\d-\d\d \d\d:\d\d/.test(l))
  if (!isTime) return p.labels
  const oneDay = new Set(p.labels.map((l) => l.slice(0, 10))).size === 1
  return p.labels.map((l) => (oneDay ? l.slice(11, 16) : l.slice(5, 16)))
})
const single = computed(() => (props.panel.type === 'line' || props.panel.type === 'bar') && props.panel.series.length === 1)
const statValue = (v: string | number) => (typeof v === 'number' ? fmtNum(v, 2) : v)
</script>

<template>
  <div v-if="panel.type === 'stats'" class="grid gap-3 grid-cols-2 md:grid-cols-4 xl:grid-cols-5">
    <Stat v-for="s in panel.items" :key="s.label" :label="s.label" :value="statValue(s.value)" :hint="s.hint" />
  </div>
  <Card v-else :title="panel.title" compact>
    <template v-if="panel.type === 'line' || panel.type === 'bar'" #actions>
      <span v-if="panel.unit" class="text-xs" style="color: var(--text-muted);">{{ panel.unit }}</span>
    </template>
    <KvGrid v-if="panel.type === 'kv'" :data="panel.data" />
    <ResultTable v-else-if="panel.type === 'table'" :rows="rows" dense max-height="460px" />
    <LineChart v-else-if="panel.type === 'line'" :labels="labels" :datasets="datasets" :stacked="panel.stacked" :fill="panel.stacked"
      :height="panel.wide ? '300px' : '200px'" :hide-legend="single" />
    <BarChart v-else-if="panel.type === 'bar'" :labels="labels" :datasets="(datasets as any)" height="200px" :hide-legend="single" />
    <p v-if="panel.note" class="text-xs m-0 mt-2" style="color: var(--text-muted); line-height: 1.5;">{{ panel.note }}</p>
    <p v-if="panel.src?.length" class="text-xs m-0 mt-1 font-mono truncate" style="color: var(--text-muted); opacity: 0.8;" :title="panel.src.join('\n')">{{ panel.src.join(' · ') }}</p>
  </Card>
</template>
