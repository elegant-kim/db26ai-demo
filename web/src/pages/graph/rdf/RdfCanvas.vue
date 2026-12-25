<script setup lang="ts">
/**
 * RDF 그래프의 2D 캔버스 — Cytoscape.js. 무엇을 그릴지 · 자리 · 모양은 `lib/rdfGraph.ts` 가 정하고 여기서는 그리기만 한다.
 * 라이브러리는 이 컴포넌트가 처음 뜰 때 내려받는다. 색은 토큰을 읽어 풀고 테마가 바뀌면 다시 읽는다.
 */
import { onActivated, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Core, ElementDefinition, StylesheetJson } from 'cytoscape'
import { cyElements, cyStyle, type RdfView } from '@/lib/rdfGraph'

const props = withDefaults(defineProps<{ view: RdfView; selectedId?: string | null; height?: number }>(), { selectedId: null, height: 620 })
const emit = defineEmits<{ nodeClick: [string]; failed: [string] }>()

const el = ref<HTMLDivElement | null>(null)
const loading = ref(true)
let cy: Core | null = null
let ro: ResizeObserver | null = null
let mo: MutationObserver | null = null
let colors: Record<string, string> = {}
let drawnKey = ''

function color(name: string): string {
  return (colors[name] ||= getComputedStyle(document.documentElement).getPropertyValue(name).trim() || 'gray')
}
const style = () => cyStyle(color, getComputedStyle(document.body).fontFamily) as StylesheetJson

function mark() {
  const c = cy
  if (!c) return
  c.batch(() => {
    c.elements().removeClass('dim sel lit')
    const s = props.selectedId ? c.getElementById(props.selectedId) : null
    if (!s || s.empty()) return
    c.elements().difference(s.closedNeighborhood()).addClass('dim')
    s.addClass('sel')
    s.connectedEdges().addClass('lit')
  })
}
/** 전체가 보이게 — 몇 개 안 될 때 글자가 지나치게 커지지는 않게 */
function fit() {
  if (!cy) return
  cy.resize(); cy.fit(undefined, 24)
  if (cy.zoom() > 1.15) { cy.zoom(1.15); cy.center() }
}
function draw() {
  const c = cy
  if (!c) return
  if (props.view.key !== drawnKey) {
    drawnKey = props.view.key
    c.batch(() => { c.elements().remove(); c.add(cyElements(props.view) as ElementDefinition[]) })
    fit()
  }
  mark()
}
defineExpose({ fit })

onMounted(async () => {
  try {
    const { default: cytoscape } = await import('cytoscape')
    if (!el.value) return
    cy = cytoscape({ container: el.value, style: style(), minZoom: 0.2, maxZoom: 3, boxSelectionEnabled: false })
    cy.on('tap', 'node', (ev) => emit('nodeClick', ev.target.id()))
    ;(el.value as HTMLDivElement & { __cy?: Core }).__cy = cy      // 점검용 손잡이
    ro = new ResizeObserver(() => cy?.resize()); ro.observe(el.value)
    mo = new MutationObserver(() => { colors = {}; cy?.style(style()) }); mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    loading.value = false
    draw()
  } catch (e) {
    loading.value = false
    emit('failed', `그래프 라이브러리 로드 실패 — ${e instanceof Error ? e.message : String(e)}`)
  }
})
watch(() => props.view, draw)
watch(() => props.selectedId, mark)
onActivated(() => cy?.resize())
onBeforeUnmount(() => { ro?.disconnect(); mo?.disconnect(); cy?.destroy(); cy = null })
</script>

<template>
  <div class="relative rounded-md overflow-hidden" :style="{ height: `${height}px`, background: 'var(--graph-bg)', border: '1px solid var(--border-default)' }">
    <!-- Cytoscape 가 컨테이너의 position 을 relative 로 바꾼다 — 크기를 직접 준다 -->
    <div ref="el" role="img" aria-label="RDF 그래프 — 노드는 아래 노드 목록에서도 선택" :style="{ width: '100%', height: `${height}px` }"></div>
    <div v-if="loading" class="absolute inset-0 flex items-center justify-center text-sm" style="color: var(--text-muted);">그래프 준비 중</div>
    <div v-else-if="!view.nodes.length" class="absolute inset-0 flex items-center justify-center text-sm" style="color: var(--text-muted);">노드 0건</div>
  </div>
</template>
