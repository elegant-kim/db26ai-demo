<script setup lang="ts">
/** 패널 하나 — 서버가 정한 종류(stats · kv · table · line · bar · text)대로 그린다. 색은 토큰 이름으로 받아 여기서 푼다.
 *  제목 붙은 숫자 줄(stats)은 정기 점검 개요의 자료마다 한 줄 — 제목을 왼쪽에 둬 세 줄이 같은 자리에서 시작하게 한다. */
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
// 긴 값(SQL ID · "10.80 → 11.86")은 한 단계 작게 — 여섯 칸 줄의 카드 하나에 24px 로 12자 남짓이 들어간다
const statSize = (v: string | number) => (String(statValue(v)).length > 12 ? 'md' : 'lg')
// 제목 붙은 줄(정기 점검 개요 — 자료마다 한 줄)은 칸 수를 하나로 맞춘다: 줄마다 항목 수가 달라도(AWR 5 · sar 6 · EXAchk 2) 카드가 같은 자리에 선다
const statCols = computed(() => (props.panel.type === 'stats' && (props.panel.title || props.panel.items.length > 5) ? 'xl:grid-cols-6' : 'xl:grid-cols-5'))
</script>

<template>
  <div v-if="panel.type === 'stats'" class="flex flex-col lg:flex-row gap-x-4 gap-y-1.5">
    <div v-if="panel.title" class="lg:w-28 shrink-0 lg:pt-3 text-xs font-semibold" style="color: var(--text-muted);">{{ panel.title }}</div>
    <div class="grid gap-3 grid-cols-2 md:grid-cols-4 grow" :class="statCols">
      <Stat v-for="s in panel.items" :key="s.label" :label="s.label" :value="statValue(s.value)" :hint="s.hint" :size="statSize(s.value)" />
    </div>
  </div>
  <Card v-else :title="panel.title" compact>
    <template v-if="panel.type === 'line' || panel.type === 'bar'" #actions>
      <span v-if="panel.unit" class="text-xs" style="color: var(--text-muted);">{{ panel.unit }}</span>
    </template>
    <KvGrid v-if="panel.type === 'kv'" :data="panel.data" />
    <ResultTable v-else-if="panel.type === 'table'" :rows="rows" dense max-height="460px" />
    <LineChart v-else-if="panel.type === 'line'" :labels="labels" :datasets="datasets" :stacked="panel.stacked" :fill="panel.stacked" gaps
      :height="panel.wide ? '300px' : '200px'" :hide-legend="single" />
    <BarChart v-else-if="panel.type === 'bar'" :labels="labels" :datasets="(datasets as any)" :stacked="panel.stacked" :height="panel.wide ? '300px' : '200px'" :hide-legend="single" />
    <div v-else-if="panel.type === 'text'" class="flex flex-col gap-3">
      <section v-for="b in panel.blocks" :key="b.label">
        <div class="text-xs font-semibold mb-1" style="color: var(--text-muted);">{{ b.label }}</div>
        <pre v-if="b.mono" class="mono-block m-0">{{ b.body }}</pre>
        <p v-else class="text-sm m-0" style="white-space: pre-wrap; color: var(--text-primary); line-height: 1.6;">{{ b.body }}</p>
      </section>
    </div>
    <p v-if="panel.note" class="text-xs m-0 mt-2" style="color: var(--text-muted); line-height: 1.5;">{{ panel.note }}</p>
    <p v-if="panel.src?.length" class="text-xs m-0 mt-1 font-mono truncate" style="color: var(--text-muted); opacity: 0.8;" :title="panel.src.join('\n')">{{ panel.src.join(' · ') }}</p>
  </Card>
</template>

<style scoped>
/* 명령 출력 · 조치 명령 — 줄과 칸을 그대로(접지 않고 가로로 민다), 길면 안에서 내린다 */
.mono-block {
  font-family: var(--font-mono, ui-monospace, monospace); font-size: 12px; line-height: 1.55; white-space: pre; overflow: auto; max-height: 360px;
  padding: 10px 12px; border-radius: 6px; background: var(--bg-surface); border: 1px solid var(--border-default); color: var(--text-primary);
}
</style>
