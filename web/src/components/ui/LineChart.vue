<script setup lang="ts">
import { CategoryScale, Chart, Filler, Legend, LinearScale, LineController, LineElement, PointElement, Tooltip, type ChartConfiguration } from 'chart.js'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

Chart.register(CategoryScale, LinearScale, LineElement, LineController, PointElement, Tooltip, Legend, Filler)

interface Dataset { label: string; data: (number | null)[]; color?: string; width?: number }
// gaps = 값 없음(null)에서 선을 끊는다 — ⑥ 의 규칙(없는 구간은 빈칸, 이어 그리면 없던 값이 보인다). 끄면(기본) 빈 곳을 건너 잇는다(쌓은 차트는 늘 끊는다)
interface Props { labels: string[]; datasets: Dataset[]; height?: string; dualAxis?: boolean; showPoints?: boolean; stacked?: boolean; fill?: boolean; hideLegend?: boolean; gaps?: boolean }
const props = withDefaults(defineProps<Props>(), { height: '240px', dualAxis: false, showPoints: false, stacked: false, fill: false, hideLegend: false, gaps: false })

/** 선이 하나도 지나지 않는 값 — 점으로라도 보이게 한다(한 구간에만 있는 값이 통째로 사라지지 않게). 끊는 차트면 양옆이 빈 값, 잇는 차트면 계열에 하나뿐인 값 */
function lone(data: (number | null)[], i: number, span: boolean): boolean {
  if (data[i] == null) return false
  if (span) return data.filter((v) => v != null).length === 1
  return (i === 0 || data[i - 1] == null) && (i === data.length - 1 || data[i + 1] == null)
}

/** #rrggbb → rgba — 쌓은 영역의 채움색(선보다 옅게). hex 가 아니면 그대로 쓴다 */
function withAlpha(c: string, a: number): string {
  const m = /^#([0-9a-f]{6})$/i.exec(c.trim())
  if (!m) return c
  const n = parseInt(m[1], 16)
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`
}

function readVar(name: string, fallback: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback
}
function palette(): string[] {
  // 첫 색 = 브랜드 액센트(테마에 따라 값이 다르므로 렌더 시점에 읽는다)
  return [readVar('--accent-primary', '#C74634'), '#0a84ff', '#00a82d', '#ff9500', '#7c75ff', '#34c759', '#ffcc00', '#af52de', '#5ac8fa']
}

const canvasRef = ref<HTMLCanvasElement | null>(null)
let chart: Chart | null = null

function buildConfig(): ChartConfiguration {
  const text = readVar('--text-secondary', '#425466')
  const grid = readVar('--border-default', '#eef1f6')
  const pal = palette()
  return {
    type: 'line',
    data: {
      labels: props.labels,
      datasets: props.datasets.map((d, i) => { const span = !props.stacked && !props.gaps; return {
        label: d.label, data: d.data, borderColor: d.color ?? pal[i % pal.length],
        backgroundColor: props.fill ? withAlpha(d.color ?? pal[i % pal.length], 0.72) : 'transparent', fill: props.fill ? (props.stacked ? (i === 0 ? 'origin' : '-1') : 'origin') : false,
        borderWidth: d.width ?? (props.fill ? 1 : 2), pointRadius: d.data.map((_, j) => (props.showPoints ? 2.5 : lone(d.data, j, span) ? 3 : 0)),
        pointBackgroundColor: d.color ?? pal[i % pal.length], pointHoverRadius: 4, tension: 0.2, spanGaps: span,
        yAxisID: props.dualAxis && i === 1 ? 'y1' : 'y',
      } }),
    },
    options: {
      responsive: true, maintainAspectRatio: false, interaction: { mode: 'index', intersect: false },
      scales: {
        x: { ticks: { color: text, maxTicksLimit: 8, autoSkip: true, maxRotation: 0 }, grid: { color: grid } },
        y: { stacked: props.stacked, beginAtZero: props.stacked, ticks: { color: text }, grid: { color: grid } },
        ...(props.dualAxis ? { y1: { position: 'right' as const, ticks: { color: text }, grid: { display: false } } } : {}),
      },
      plugins: { legend: { display: !props.hideLegend, position: 'top', align: 'end', labels: { color: text, boxWidth: 10, font: { size: 11 } } } },
    },
  }
}
function render() { if (!canvasRef.value) return; if (chart) chart.destroy(); chart = new Chart(canvasRef.value, buildConfig()) }
onMounted(render)
watch(() => [props.labels, props.datasets, props.dualAxis, props.stacked, props.fill, props.gaps], render, { deep: true })
onBeforeUnmount(() => chart?.destroy())
</script>

<template>
  <div :style="`height: ${height}; position: relative;`"><canvas ref="canvasRef" /></div>
</template>
