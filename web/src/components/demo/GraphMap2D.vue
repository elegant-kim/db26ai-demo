<script setup lang="ts">
/**
 * 2D 구성도 — Cytoscape.js (2026-11-30). 포함 관계는 상자 안의 상자로, 선은 "기댄다" 관계에만 쓴다.
 * 무엇을 상자·선·접힘으로 볼지는 `lib/graphMap.ts` 가 정하고, 이 컴포넌트는 받은 모델을 그리기만 한다.
 * 라이브러리는 **이 컴포넌트가 처음 뜰 때만** 내려받는다. 자리는 모델에 계산돼 온다(`place()` — 상자 채우기, 같은 데이터면 늘 같은 자리).
 * 색은 토큰 이름으로 받아 여기서 실제 값으로 푼다(캔버스는 CSS 변수를 모른다) — 테마가 바뀌면 다시 읽는다.
 */
import { onActivated, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { FAMILY_COLOR, type MapModel } from '@/lib/graphMap'

const props = withDefaults(defineProps<{
  model: MapModel
  selectedId?: string | null
  highlight?: Set<string> | null      // 있으면 이 노드들만 또렷하게
  height?: number
}>(), { selectedId: null, highlight: null, height: 620 })
const emit = defineEmits<{ nodeClick: [string]; summaryClick: []; failed: [string] }>()

const el = ref<HTMLDivElement | null>(null)
const loading = ref(true)
let cy: any = null
let ro: ResizeObserver | null = null
let mo: MutationObserver | null = null
let colors: Record<string, string> = {}
let drawnKey = ''
let pendingFit = false      // 크기가 0 인 동안(뒤에 있는 화면) 그렸으면 크기가 생길 때 맞춘다

function cssVar(name: string): string {
  if (!colors[name]) colors[name] = getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#888888'
  return colors[name]
}
const fam = (e: any) => cssVar(FAMILY_COLOR[e.data('family') as keyof typeof FAMILY_COLOR] ?? '--cat-7')
const REL_COLOR: Record<string, string> = { USES: '--text-primary', ACL_ALLOWS: '--cat-2', GRANTS_ACCESS: '--cat-4', MANAGED_BY: '--cat-7' }
const REL_LINE: Record<string, string> = { USES: 'solid', ACL_ALLOWS: 'dashed', GRANTS_ACCESS: 'dashed', MANAGED_BY: 'dotted' }
const relColor = (e: any) => cssVar(e.data('faint') ? '--graph-dim' : (REL_COLOR[e.data('rel')] ?? '--cat-7'))

function style(): any[] {
  const font = getComputedStyle(document.body).fontFamily
  return [
    { selector: 'node', style: {
      shape: 'round-rectangle', width: 'data(w)', height: 'data(h)', label: 'data(label)',
      'font-family': font, 'font-size': 11, 'line-height': 1.3, color: cssVar('--text-primary'),
      'text-wrap': 'wrap', 'text-valign': 'center', 'text-halign': 'center',
      'background-color': fam, 'background-opacity': 0.14, 'border-color': fam, 'border-width': 1.2,
      // 선은 맨 아래에 깔고(아래 edge 규칙) 노드 밑에 배경색 판을 댄다 — 선이 노드를 가로지르지 않고 뒤로 지나가 보인다
      'underlay-color': cssVar('--graph-bg'), 'underlay-opacity': 1, 'underlay-padding': 0, 'underlay-shape': 'round-rectangle',
    } },
    { selector: 'node[family = "data"][kind = "leaf"]', style: { shape: 'barrel' } },
    { selector: 'node[?running]', style: { 'border-width': 3, 'background-opacity': 0.24 } },
    { selector: 'node[kind = "box"]', style: {
      'text-valign': 'top', 'text-halign': 'center', 'text-margin-y': -4, 'font-size': 12, 'font-weight': 600,
      'background-opacity': 0.05, 'border-width': 1, 'border-opacity': 0.7, padding: 16, 'min-width': 'data(w)', 'underlay-opacity': 0,
    } },
    { selector: 'node[kind = "summary"]', style: {
      'background-opacity': 0, 'border-style': 'dashed', 'border-color': cssVar('--border-strong'), 'border-width': 1,
      color: cssVar('--text-secondary'), 'font-size': 10.5,
    } },
    // 다른 프로젝트 것: 점선 테두리. 흐리게 하는 것은 잎 노드만 — 상자를 흐리게 하면 그 안의 내 것까지 흐려진다
    { selector: 'node[?borrowed]', style: { 'border-style': 'dashed', color: cssVar('--text-secondary') } },
    { selector: 'node[?borrowed][kind = "leaf"]', style: { opacity: 0.62 } },
    { selector: 'edge', style: {
      'curve-style': 'bezier', 'z-compound-depth': 'bottom', width: 1.8, 'line-color': relColor, 'line-style': (e: any) => REL_LINE[e.data('rel')] ?? 'solid',
      'target-arrow-shape': 'triangle', 'target-arrow-color': relColor, 'arrow-scale': 1.1,
      // 이름표는 선 가운데가 아니라 출발 쪽에 — 여러 선이 한 리소스로 모일 때 가운데 이름표끼리 겹친다
      'source-label': 'data(label)', 'source-text-offset': 64, 'source-text-margin-y': (e: any) => (e.data('rel') === 'USES' ? -8 : 8), 'font-family': font, 'font-size': 10, color: cssVar('--text-secondary'),
      'text-background-color': cssVar('--graph-bg'), 'text-background-opacity': 1, 'text-background-padding': 2,
    } },
    { selector: 'edge[?faint]', style: { width: 0.9, 'line-style': 'dotted', 'target-arrow-shape': 'none', opacity: 0.8 } },
    { selector: '.dim', style: { opacity: 0.2 } },
    { selector: 'node.sel', style: { 'border-color': cssVar('--accent-primary'), 'border-width': 3.5, 'border-style': 'solid', 'background-opacity': 0.3, opacity: 1 } },
    { selector: 'edge.lit', style: { width: 3, opacity: 1 } },
  ]
}

function elements() {
  return [
    ...props.model.nodes.map((n) => ({ group: 'nodes', data: { ...n }, position: { x: n.x, y: n.y } })),
    ...props.model.edges.map((e) => ({ group: 'edges', data: { ...e } })),
  ]
}
function mark() {
  if (!cy) return
  cy.batch(() => {
    cy.elements().removeClass('dim sel lit')
    const hl = props.highlight
    if (hl) cy.nodes().forEach((n: any) => { if (n.data('kind') !== 'box' && !hl.has(n.id())) n.addClass('dim') })
    if (hl) cy.edges().forEach((e: any) => { if (!hl.has(e.source().id()) || !hl.has(e.target().id())) e.addClass('dim') })
    if (props.selectedId) {
      const s = cy.getElementById(props.selectedId)
      if (s.nonempty()) { s.addClass('sel'); s.connectedEdges().addClass('lit') }
    }
  })
}
/** 전체가 보이게 — 다만 몇 개 안 될 때 화면을 꽉 채우도록 키우지는 않는다(글자가 지나치게 커진다) */
function fit() {
  if (!cy) return
  if (!el.value?.clientWidth) { pendingFit = true; return }
  pendingFit = false
  cy.resize(); cy.fit(undefined, 28)
  if (cy.zoom() > 1.15) { cy.zoom(1.15); cy.center() }
}
function draw() {
  if (!cy) return
  if (props.model.key === drawnKey) { mark(); return }
  drawnKey = props.model.key
  cy.batch(() => { cy.elements().remove(); cy.add(elements()) })
  fit()
  mark()
}
function retheme() { colors = {}; cy?.style(style()) }
defineExpose({ fit })

onMounted(async () => {
  if (!el.value) return
  try {
    const { default: cytoscape } = await import('cytoscape')
    if (!el.value) return
    cy = cytoscape({ container: el.value, style: style(), minZoom: 0.2, maxZoom: 3, boxSelectionEnabled: false })
    cy.on('tap', 'node', (ev: any) => {
      const d = ev.target.data()
      if (d.kind === 'summary') emit('summaryClick')
      else emit('nodeClick', d.id)
    })
    ;(el.value as any).__cy = cy      // 점검용 손잡이(브라우저 콘솔·자동 검증에서 배치·요소를 읽는다)
    ro = new ResizeObserver(() => { cy?.resize(); if (pendingFit) fit() }); ro.observe(el.value)
    mo = new MutationObserver(retheme); mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    loading.value = false
    draw()
  } catch (e) {
    loading.value = false
    emit('failed', `2D 구성도를 불러오지 못했습니다 — ${e instanceof Error ? e.message : String(e)}`)
  }
})

watch(() => props.model, draw)
watch(() => [props.selectedId, props.highlight], mark)
watch(() => props.height, () => cy?.resize())
onActivated(() => { cy?.resize(); if (pendingFit) fit() })
onBeforeUnmount(() => { ro?.disconnect(); mo?.disconnect(); cy?.destroy(); cy = null })
</script>

<template>
  <div class="relative rounded-md overflow-hidden" :style="{ height: `${height}px`, background: 'var(--graph-bg)', border: '1px solid var(--border-default)' }">
    <!-- Cytoscape 가 컨테이너의 position 을 relative 로 바꾼다 — inset-0 에 기대면 높이가 0 이 된다. 크기를 직접 준다 -->
    <div ref="el" :style="{ width: '100%', height: `${height}px` }"></div>
    <div v-if="loading" class="absolute inset-0 flex items-center justify-center text-sm" style="color: var(--text-muted);">구성도를 준비하는 중…</div>
    <div v-else-if="!model.nodes.length" class="absolute inset-0 flex items-center justify-center text-sm" style="color: var(--text-muted);">보여 줄 리소스가 없습니다.</div>
  </div>
</template>
