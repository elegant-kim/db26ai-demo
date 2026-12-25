<script setup lang="ts">
/**
 * 3D 그래프 — 마우스로 돌려 보고, 노드 · 간선을 누르면 부모에게 알린다(이 컴포넌트는 그리기만).
 * three.js 기반 `3d-force-graph` 를 **처음 뜰 때만** 내려받는다. 색은 토큰 이름(`--cat-1` …)으로 받아 여기서 푼다(WebGL 은 CSS 변수를 모른다).
 * 같은 데이터면 같은 모양 — 처음 자리(x · y · z)를 부모가 주고, 힘 계산은 화면에 그리기 전에 정해진 횟수로 끝낸다.
 * 크기가 0 인 자리에는 만들지 않고, 뒤에 있는 동안은 그리기를 멈춘다. WebGL 이 없으면 `unsupported` 를 알린다.
 */
import { onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'

/** `named` = 늘 이름표를 다는 노드. 그 밖의 것은 강조되거나 골랐을 때만 */
export interface G3Node { id: string; label: string; colorVar: string; size: number; named?: boolean; x: number; y: number; z: number }
export interface G3Link { id: string; source: string; target: string; label?: string }
export interface G3Highlight { nodes: string[]; edges: string[] }

const props = withDefaults(defineProps<{
  nodes: G3Node[]
  links: G3Link[]
  highlight?: G3Highlight | null      // 있으면 이것만 또렷하게, 나머지는 흐리게
  selectedId?: string | null          // 노드 또는 간선
  height?: number
}>(), { highlight: null, selectedId: null, height: 580 })
const emit = defineEmits<{ pick: [string]; clear: []; unsupported: [string] }>()

/** 강조한 간선이 이보다 많으면 이름표를 접는다 */
const NAMED_MAX = 24
const LABEL_PX = 13

const el = ref<HTMLDivElement | null>(null)
const loading = ref(true)
let graph: any = null
let Sprite: any = null
let ro: ResizeObserver | null = null
let mo: MutationObserver | null = null
let colors: Record<string, string> = {}
let unit = 0.5            // 화면의 1px 이 그래프의 몇 단위인가 — 맞출 때 다시 잰다(이름표 크기의 기준)
let building = false
let dead = false

function color(name: string): string {
  return (colors[name] ||= getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#888888')
}
function webglOk(): boolean {
  try { const c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')) } catch { return false }
}

let litNodes = new Set<string>()
let litLinks = new Set<string>()
let near = new Set<string>()      // 고른 것과 맞닿은 노드
const active = () => !!(props.highlight && (props.highlight.nodes.length || props.highlight.edges.length))
const endId = (v: any): string => (typeof v === 'object' && v ? v.id : v)
const touches = (l: any) => !!props.selectedId && (l.id === props.selectedId || endId(l.source) === props.selectedId || endId(l.target) === props.selectedId)
const nodeDim = (id: string) => active() && !litNodes.has(id) && id !== props.selectedId && !near.has(id)
const linkLit = (l: any) => active() && litLinks.has(l.id)

function marks() {
  litNodes = new Set(props.highlight?.nodes ?? [])
  litLinks = new Set(props.highlight?.edges ?? [])
  near = new Set()
  for (const l of props.links) if (touches(l)) { near.add(l.source); near.add(l.target) }
}

function sprite(text: string, colorName: string, px: number, bold: boolean) {
  const t = new Sprite(text.length > 24 ? `${text.slice(0, 23)}…` : text)
  t.color = color(colorName)
  t.textHeight = px * unit
  t.fontWeight = bold ? '700' : '500'
  t.fontFace = getComputedStyle(document.body).fontFamily
  t.backgroundColor = color('--graph-bg')
  t.padding = 0.6 * unit
  t.material.depthWrite = false
  t.material.depthTest = false      // 구 뒤에 가려 안 읽히지 않게
  t.renderOrder = 10
  return t
}
const radius = (size: number) => Math.cbrt(size) * 4

function nodeExtra(n: any) {
  const sel = n.id === props.selectedId
  const lit = active() && litNodes.has(n.id)
  // 흐린 노드는 이름표를 걷는다. 강조 · 선택 · 늘 다는 종류만
  if (nodeDim(n.id) || !(sel || lit || n.named)) return null
  const t = sprite(n.label, sel ? '--accent-primary' : '--text-primary', sel || lit ? LABEL_PX + 1 : LABEL_PX - 1, sel || lit)
  t.position.set(0, -(radius(n.size) + t.textHeight * 0.8), 0)
  return t
}
function linkExtra(l: any) {
  const show = l.label && (l.id === props.selectedId || (linkLit(l) && litLinks.size <= NAMED_MAX))
  return show ? sprite(l.label, l.id === props.selectedId ? '--accent-primary' : '--text-primary', LABEL_PX - 2, true) : null
}

function restyle() {
  if (!graph) return
  marks()
  graph.nodeColor(graph.nodeColor()).nodeThreeObject((n: any) => nodeExtra(n))
    .linkColor(graph.linkColor()).linkWidth(graph.linkWidth()).linkDirectionalArrowColor(graph.linkDirectionalArrowColor())
    .linkDirectionalArrowLength(graph.linkDirectionalArrowLength()).linkThreeObject((l: any) => linkExtra(l))
}

function setData() {
  if (!graph) return
  marks()
  const has = new Set(props.nodes.map((n) => n.id))
  const links = props.links.filter((l) => has.has(l.source) && has.has(l.target))
  const pairs = new Set(links.map((l) => `${l.source} ${l.target}`))
  graph.graphData({
    nodes: props.nodes.map((n) => ({ ...n })),
    links: links.map((l) => ({ ...l, curve: pairs.has(`${l.target} ${l.source}`) ? 0.22 : 0 })),
  })
}

/** 전체(또는 `ids`)가 보이는 거리로 카메라를 둔다. `front` 면 정면에서, 아니면 보던 방향 그대로.
 *  라이브러리의 zoomToFit 은 그려지기 전의 행렬로 상자를 재서 쓰지 않는다 — 노드 좌표로 직접 계산한다 */
function fitNow(ids: string[] | null, front: boolean, ms: number) {
  if (!graph || !el.value?.clientWidth) return
  const want = ids?.length ? new Set(ids) : null
  const all = (graph.graphData().nodes as any[]).filter((n) => Number.isFinite(n.x))
  const ns = want ? all.filter((n) => want.has(n.id)) : all
  if (!ns.length) return
  const mid = { x: 0, y: 0, z: 0 }
  for (const k of ['x', 'y', 'z'] as const) mid[k] = (Math.min(...ns.map((n) => n[k])) + Math.max(...ns.map((n) => n[k]))) / 2
  const cam = graph.camera()
  const tan = Math.tan((cam.fov * Math.PI) / 360)
  const from = graph.cameraPosition()
  const target = graph.controls?.().target ?? { x: 0, y: 0, z: 0 }
  let dir = front ? { x: 0, y: 0, z: 1 } : { x: from.x - target.x, y: from.y - target.y, z: from.z - target.z }
  const len = Math.hypot(dir.x, dir.y, dir.z) || 1
  dir = { x: dir.x / len, y: dir.y / len, z: dir.z / len }
  // 화면의 가로 · 세로 축으로 펼친 폭을 따로 재서, 넓은 화면에서 지나치게 멀어지지 않게
  const up = Math.abs(dir.y) > 0.99 ? { x: 0, y: 0, z: 1 } : { x: 0, y: 1, z: 0 }
  const cross = (a: typeof dir, b: typeof dir) => ({ x: a.y * b.z - a.z * b.y, y: a.z * b.x - a.x * b.z, z: a.x * b.y - a.y * b.x })
  const r = cross(up, dir); const rl = Math.hypot(r.x, r.y, r.z) || 1
  const right = { x: r.x / rl, y: r.y / rl, z: r.z / rl }
  const top = cross(dir, right)
  let dist = 230      // 노드 몇 개만 맞출 때 지나치게 다가가지 않게
  for (const n of ns) {
    const v = { x: n.x - mid.x, y: n.y - mid.y, z: n.z - mid.z }
    const dot = (a: typeof dir) => v.x * a.x + v.y * a.y + v.z * a.z
    dist = Math.max(dist, dot(dir) + (Math.abs(dot(right)) + 22) / (tan * cam.aspect), dot(dir) + (Math.abs(dot(top)) + 22) / tan)
  }
  dist *= 1.05
  unit = (2 * dist * tan) / props.height
  graph.cameraPosition({ x: mid.x + dir.x * dist, y: mid.y + dir.y * dist, z: mid.z + dir.z * dist }, mid, ms)
  restyle()
}
/** 「맞춤」 — 보던 방향에서 전체(강조가 있으면 강조)를 */
function fit() { fitNow(props.highlight?.nodes ?? null, false, 600) }
/** 「처음으로」 — 정면에서 전체를 */
function home() { fitNow(null, true, 600) }
defineExpose({ fit, home })

async function build() {
  if (graph || building || dead || !el.value?.clientWidth) return
  building = true
  try {
    const [{ default: ForceGraph3D }, st] = await Promise.all([import('3d-force-graph'), import('three-spritetext')])
    Sprite = st.default
    if (dead || !el.value) return
    graph = new ForceGraph3D(el.value, { controlType: 'orbit' })
      .backgroundColor(color('--graph-bg'))
      .showNavInfo(false)
      .width(el.value.clientWidth).height(props.height)
      .nodeRelSize(4)
      .nodeVal((n: any) => n.size)
      .nodeColor((n: any) => color(nodeDim(n.id) ? '--graph-dim' : n.colorVar))
      .nodeOpacity(0.95)
      .nodeLabel((n: any) => { const s = document.createElement('span'); s.textContent = n.label; return s.innerHTML })
      .nodeThreeObject((n: any) => nodeExtra(n))
      .nodeThreeObjectExtend(true)
      .linkColor((l: any) => color(l.id === props.selectedId ? '--text-primary' : linkLit(l) ? '--accent-primary' : active() && !touches(l) ? '--graph-dim' : '--cat-7'))
      .linkWidth((l: any) => (l.id === props.selectedId ? 2 : linkLit(l) ? 1.2 : touches(l) ? 1 : active() ? 0 : 0.5))
      .linkOpacity(0.7)
      .linkCurvature((l: any) => l.curve)
      .linkDirectionalArrowLength((l: any) => (active() && !linkLit(l) && !touches(l) ? 0 : linkLit(l) ? 5 : 3.5))
      .linkDirectionalArrowColor((l: any) => color(linkLit(l) ? '--accent-primary' : '--cat-7'))
      .linkDirectionalArrowRelPos(0.92)
      .linkThreeObject((l: any) => linkExtra(l))
      .linkThreeObjectExtend(true)
      .linkPositionUpdate((obj: any, { start, end }: any) => {
        if (obj) obj.position.set((start.x + end.x) / 2, (start.y + end.y) / 2, (start.z + end.z) / 2)
      })
      .warmupTicks(300)
      .cooldownTicks(0)
      .onNodeClick((n: any) => emit('pick', n.id))
      .onLinkClick((l: any) => emit('pick', l.id))
      .onBackgroundClick(() => emit('clear'))
    graph.d3Force('link')?.distance(42)
    graph.d3Force('charge')?.strength(-130)
    // 이어지지 않은 덩어리가 멀리 달아나지 않게 — 약하게 가운데로
    let held: any[] = []
    const gravity: any = (alpha: number) => { for (const n of held) { n.vx -= n.x * 0.09 * alpha; n.vy -= n.y * 0.14 * alpha; n.vz -= n.z * 0.14 * alpha } }
    gravity.initialize = (ns: any[]) => { held = ns }
    graph.d3Force('gravity', gravity)
    setData()
    ;(el.value as any).__graph = graph      // 점검용 손잡이(브라우저 콘솔 · 자동 검증에서 카메라 · 좌표를 읽는다)
    mo = new MutationObserver(() => { colors = {}; graph?.backgroundColor(color('--graph-bg')); restyle() })
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    loading.value = false
    setTimeout(() => fitNow(props.highlight?.nodes ?? null, true, 0), 120)      // 좌표가 물체에 옮겨진 다음에
  } catch (e) {
    loading.value = false
    emit('unsupported', `3D 그래프 로드 실패 — ${e instanceof Error ? e.message : String(e)}`)
  } finally { building = false }
}

/** 크기가 0 이면(뒤에 있는 화면) 그리기를 멈추고, 생기면 만들거나 다시 잇는다 */
function resize() {
  const w = el.value?.clientWidth ?? 0
  if (!graph) { if (w) void build(); return }
  if (!w) { graph.pauseAnimation(); return }
  graph.resumeAnimation()
  graph.width(w).height(props.height)
}

onMounted(() => {
  if (!el.value) return
  if (!webglOk()) { loading.value = false; emit('unsupported', 'WebGL 사용 불가'); return }
  ro = new ResizeObserver(resize); ro.observe(el.value)
  void build()
})
watch(() => [props.nodes, props.links], () => { setData(); setTimeout(() => fitNow(props.highlight?.nodes ?? null, false, 400), 120) })
watch(() => props.highlight, (h) => { restyle(); fitNow(h?.nodes ?? null, false, 600) })
watch(() => props.selectedId, restyle)

onDeactivated(() => graph?.pauseAnimation())
onActivated(resize)
onBeforeUnmount(() => { dead = true; ro?.disconnect(); mo?.disconnect(); graph?._destructor?.(); graph = null })
</script>

<template>
  <div class="relative rounded-md overflow-hidden" :style="{ height: `${height}px`, background: 'var(--graph-bg)', border: '1px solid var(--border-default)' }">
    <div ref="el" role="img" aria-label="3D 그래프 — 노드는 아래 노드 목록에서도 선택" class="absolute inset-0" style="cursor: grab;"></div>
    <div v-if="loading" class="absolute inset-0 flex items-center justify-center text-sm" style="color: var(--text-muted);">그래프 준비 중</div>
  </div>
</template>
