<script setup lang="ts">
/**
 * 예제 그래프의 2D 캔버스 — Cytoscape.js(처음 뜰 때 내려받는다). 요소 · 모양은 `canvas.ts`, 자리는 `layout.ts`.
 * 크기가 0 인 동안(뒤에 있는 화면)에는 맞추지 않고, 크기가 생기면 그때 맞춘다.
 */
import { onActivated, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Core, ElementDefinition, StylesheetJson } from 'cytoscape'
import type { PgxEdge, PgxHighlight, PgxKinds, PgxNode } from '@/lib/pgx'
import { cyStyle, elements, positions } from './canvas'

const props = withDefaults(defineProps<{
  nodes: PgxNode[]; edges: PgxEdge[]; kinds: PgxKinds
  highlight?: PgxHighlight | null
  /** 강조한 것만 다시 놓아 보인다 */
  onlyLit?: boolean
  selectedId?: string | null
  height?: number
}>(), { highlight: null, onlyLit: false, selectedId: null, height: 580 })
const emit = defineEmits<{ pick: [string]; clear: []; failed: [string] }>()

/** 강조한 간선이 이보다 많으면 이름표를 접는다 */
const NAMED_MAX = 24

const el = ref<HTMLDivElement | null>(null)
const loading = ref(true)
let cy: Core | null = null
let ro: ResizeObserver | null = null
let mo: MutationObserver | null = null
let colors: Record<string, string> = {}
let drawn: { nodes: PgxNode[]; only: PgxHighlight | null; lit: PgxHighlight | null } | null = null
let pendingFit = false
let fitWidth = 0

function color(name: string): string {
  return (colors[name] ||= getComputedStyle(document.documentElement).getPropertyValue(name).trim() || 'gray')
}
const style = () => cyStyle(color, getComputedStyle(document.body).fontFamily) as StylesheetJson

/** 배율이 낮아도 글자는 화면에서 같은 크기로 보이게 */
function sizeText() {
  const c = cy
  if (!c) return
  const k = Math.max(1 / c.zoom(), 0.85)
  c.batch(() => {
    c.nodes().style({ 'font-size': Math.min(12 * k, 28), 'text-max-width': `${Math.min(100 * k, 220)}px` })
    c.edges().style({ 'font-size': Math.min(11 * k, 24) })
  })
}
/** `lit` 이면 강조한 것에 맞춘다(주위는 흐린 채 남는다), 아니면 전체 */
function fit(lit = false) {
  if (!cy || !el.value) return
  if (!el.value.clientWidth) { pendingFit = true; return }
  pendingFit = false
  fitWidth = el.value.clientWidth
  cy.resize()
  const target = lit ? cy.elements('.lit') : cy.elements()
  cy.fit(target.empty() ? cy.elements() : target, lit ? 60 : 30)
  if (cy.zoom() > 1.25) { cy.zoom(1.25); cy.center(target.empty() ? cy.elements() : target) }
  sizeText()
}
function mark() {
  const c = cy
  if (!c) return
  c.batch(() => {
    c.elements().removeClass('dim sel lit named')
    const h = props.highlight
    if (h && (h.nodes.length || h.edges.length)) {
      const ids = new Set([...h.nodes, ...h.edges])
      const lit = c.elements().filter((e) => ids.has(e.id()))
      lit.addClass('lit')
      c.elements().difference(lit).addClass('dim')
      if (h.edges.length <= NAMED_MAX) lit.edges().addClass('named')
    }
    if (!props.selectedId) return
    const s = c.getElementById(props.selectedId)
    if (s.empty()) return
    s.removeClass('dim').addClass('sel')
    const near = s.group() === 'edges' ? s.edges().connectedNodes() : s.nodes().closedNeighborhood()
    near.removeClass('dim')
  })
}
function draw() {
  const c = cy
  if (!c) return
  const only = props.onlyLit && props.highlight?.nodes.length ? props.highlight : null
  const redraw = drawn?.nodes !== props.nodes || drawn.only !== only
  const moved = redraw || drawn?.lit !== props.highlight
  drawn = { nodes: props.nodes, only, lit: props.highlight }
  if (redraw) {
    const keep = only && new Set([...only.nodes, ...only.edges])
    const nodes = keep ? props.nodes.filter((n) => keep.has(n.id)) : props.nodes
    const edges = keep ? props.edges.filter((e) => keep.has(e.id)) : props.edges
    c.batch(() => {
      c.elements().remove()
      c.add(elements(nodes, edges, props.kinds, positions(nodes, edges)) as ElementDefinition[])
    })
  }
  mark()
  if (moved) fit(!only && !!props.highlight?.nodes.length)
}
defineExpose({ fit: () => fit() })

onMounted(async () => {
  try {
    const { default: cytoscape } = await import('cytoscape')
    if (!el.value) return
    cy = cytoscape({ container: el.value, style: style(), minZoom: 0.2, maxZoom: 3, boxSelectionEnabled: false })
    cy.on('zoom', sizeText)
    cy.on('tap', 'node, edge', (ev) => emit('pick', ev.target.id()))
    cy.on('tap', (ev) => { if (ev.target === cy) emit('clear') })
    ;(el.value as HTMLDivElement & { __cy?: Core }).__cy = cy      // 점검용 손잡이
    // 폭이 달라지면 다시 맞춘다 — 만들 때의 자리가 덜 잡혔던 경우까지
    ro = new ResizeObserver(() => {
      cy?.resize()
      const w = el.value?.clientWidth ?? 0
      if (w && (pendingFit || Math.abs(w - fitWidth) > 40)) fit(!props.onlyLit && !!props.highlight?.nodes.length)
    }); ro.observe(el.value)
    mo = new MutationObserver(() => { colors = {}; cy?.style(style()); sizeText() }); mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    loading.value = false
    draw()
  } catch (e) {
    loading.value = false
    emit('failed', `그래프 라이브러리 로드 실패 — ${e instanceof Error ? e.message : String(e)}`)
  }
})
watch(() => [props.nodes, props.edges, props.highlight, props.onlyLit], draw)
watch(() => props.selectedId, mark)
onActivated(() => { cy?.resize(); if (pendingFit) fit(!props.onlyLit && !!props.highlight?.nodes.length) })
onBeforeUnmount(() => { ro?.disconnect(); mo?.disconnect(); cy?.destroy(); cy = null })
</script>

<template>
  <div class="relative rounded-md overflow-hidden" :style="{ height: `${height}px`, background: 'var(--graph-bg)', border: '1px solid var(--border-default)' }">
    <!-- Cytoscape 가 컨테이너의 position 을 relative 로 바꾼다 — 크기를 직접 준다 -->
    <div ref="el" role="img" aria-label="그래프 — 노드는 아래 노드 목록에서도 선택" :style="{ width: '100%', height: `${height}px` }"></div>
    <div v-if="loading" class="absolute inset-0 flex items-center justify-center text-sm" style="color: var(--text-muted);">그래프 준비 중</div>
  </div>
</template>
