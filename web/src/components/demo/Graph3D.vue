<script setup lang="ts">
/**
 * 3D 그래프 — 마우스로 돌려 보고, 노드를 누르면 부모가 이웃을 붙여 준다(펼치기는 부모의 일, 이 컴포넌트는 그리기만).
 * three.js 기반 `3d-force-graph` 를 **이 컴포넌트가 처음 뜰 때만** 내려받는다(다른 화면의 번들에 안 들어간다).
 * 색은 토큰 이름(`--cat-1` …)으로 받아 여기서 실제 값으로 푼다 — WebGL 은 CSS 변수를 모른다. 테마가 바뀌면 다시 읽는다.
 * WebGL 이 없으면 `unsupported` 를 알리고 아무것도 그리지 않는다(부모가 표로 대신한다).
 *
 * `dims=2` 는 같은 그래프를 **평면**에 놓는다(2026-11-30) — 같은 라이브러리의 `numDimensions(2)`, 카메라는 정면 고정·회전 없음·끌면 이동.
 * 3D 가 어색한 것인지 데이터 모양이 어색한 것인지 가리려고 넣었다. 부모가 `:key` 로 다시 띄워 배치를 처음부터 잡는다.
 */
import { onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'

export interface G3Node { id: string; label: string; colorVar: string; size: number; emphasis?: boolean; homeId?: string }   // homeId: 처음 놓일 자리의 기준 노드(소속 프로젝트)
export interface G3Link { source: string; target: string; colorVar: string; label?: string; faint?: boolean }

const props = withDefaults(defineProps<{
  nodes: G3Node[]
  links: G3Link[]
  selectedId?: string | null
  highlight?: Set<string> | null      // 있으면 이 노드들만 색을 유지하고 나머지는 흐리게
  anchorId?: string | null            // 새 노드가 이 노드 둘레에서 펼쳐진다
  autoRotate?: boolean
  height?: number
  dims?: 2 | 3                        // 2 = 평면(회전 없음), 3 = 입체
}>(), { selectedId: null, highlight: null, anchorId: null, autoRotate: true, height: 620, dims: 3 })
const emit = defineEmits<{ nodeClick: [string]; backgroundClick: []; unsupported: [string]; ready: []; grab: [] }>()

const el = ref<HTMLDivElement | null>(null)
const loading = ref(true)
let graph: any = null
let SpriteText: any = null
const objs = new Map<string, any>()      // d3 가 좌표를 써넣는 노드 객체 — 다시 그릴 때 같은 객체를 넘겨야 자리가 유지된다
let ro: ResizeObserver | null = null
let mo: MutationObserver | null = null
let colors: Record<string, string> = {}
let pinned = 0
const FLAT_RX = 250, FLAT_RY = 165      // 평면에서 프로젝트를 놓는 타원(화면 비율 ≈ 1.5:1)
const FLAT_TEXT = 1.45                  // 평면은 전체를 볼 때 카메라가 더 멀다 — 이름표를 그만큼 키운다

function cssVar(name: string): string {
  if (!colors[name]) colors[name] = getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#888888'
  return colors[name]
}
function webglOk(): boolean {
  try { const c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')) } catch { return false }
}

const flat = () => props.dims === 2
const dimmed = (id: string) => !!props.highlight && !props.highlight.has(id)
const endId = (v: any): string => (typeof v === 'object' && v ? v.id : v)
const touchesSelected = (l: any) => !!props.selectedId && (endId(l.source) === props.selectedId || endId(l.target) === props.selectedId)
const linkLit = (l: any) => (props.highlight ? props.highlight.has(endId(l.source)) && props.highlight.has(endId(l.target)) : touchesSelected(l))

function buildData() {
  const anchor = props.anchorId ? objs.get(props.anchorId) : null
  const keep = new Set(props.nodes.map((n) => n.id))
  for (const id of [...objs.keys()]) if (!keep.has(id)) objs.delete(id)
  if (!objs.size) pinned = 0
  const nodes = [...props.nodes].sort((a, b) => Number(!!b.emphasis) - Number(!!a.emphasis)).map((n) => {
    let o = objs.get(n.id)
    if (!o) {
      o = { id: n.id }
      if (n.emphasis) {
        // 뼈대 노드(프로젝트)는 구 표면에 고르게 박아 둔다 — 지구본의 대륙처럼 자리가 변하지 않아야 돌려 볼 때 길을 잃지 않는다
        const i = pinned++, count = props.nodes.filter((x) => x.emphasis).length
        if (flat()) {
          // 평면: 화면이 가로로 길어 타원 위에, 12시 방향부터 시계 방향으로
          const N = Math.max(3, count), th = Math.PI / 2 - (i % N) * ((2 * Math.PI) / N)
          o.fx = o.x = FLAT_RX * Math.cos(th); o.fy = o.y = FLAT_RY * Math.sin(th)
        } else {
          const N = Math.max(8, count), R = 105
          const y = 1 - (2 * (i % N) + 1) / N, rad = Math.sqrt(1 - y * y), th = (i % N) * Math.PI * (3 - Math.sqrt(5))
          o.fx = o.x = R * rad * Math.cos(th); o.fy = o.y = R * y; o.fz = o.z = R * rad * Math.sin(th)
        }
      } else {
        // 누른 노드(anchor) 둘레, 없으면 소속 프로젝트(home) 둘레의 작은 구 위에서 시작 → 힘 계산이 밀어내며 "펼쳐진다".
        // 원점에서 시작하게 두면 전체 펼치기 때 리소스가 가운데 한 덩어리로 남는다(2026-11-28 실측, 실제 데이터 55노드)
        const from = anchor && anchor.x !== undefined ? anchor : (n.homeId ? objs.get(n.homeId) : null)
        if (from && from.x !== undefined) {
          const a = Math.random() * Math.PI * 2, b = Math.acos(2 * Math.random() - 1), r = anchor === from ? 14 : 30
          if (flat()) { o.x = from.x + r * Math.cos(a); o.y = from.y + r * Math.sin(a) }
          else { o.x = from.x + r * Math.sin(b) * Math.cos(a); o.y = from.y + r * Math.sin(b) * Math.sin(a); o.z = from.z + r * Math.cos(b) }
        }
      }
      objs.set(n.id, o)
    }
    Object.assign(o, { label: n.label, colorVar: n.colorVar, size: n.size, emphasis: !!n.emphasis })
    return o
  })
  const links = props.links.filter((l) => keep.has(l.source) && keep.has(l.target)).map((l) => ({ ...l }))
  return { nodes, links }
}

function restyle() {
  if (!graph) return
  graph.nodeColor(graph.nodeColor()).nodeThreeObject(graph.nodeThreeObject())
    .linkColor(graph.linkColor()).linkWidth(graph.linkWidth()).linkDirectionalParticles(graph.linkDirectionalParticles())
}
function retheme() {
  colors = {}
  if (!graph) return
  graph.backgroundColor(cssVar('--graph-bg'))
  restyle()
}
function resize() {
  if (graph && el.value) graph.width(el.value.clientWidth).height(props.height)
}
function setRotate(on: boolean) {
  const c = graph?.controls?.()
  if (c) { c.autoRotate = on && !flat(); c.autoRotateSpeed = 0.7 }
}
/** 평면 보기의 조작: 돌리지 않고, 왼쪽 버튼으로 끌면 화면이 옮겨진다(OrbitControls 의 PAN = 2, 터치 PAN = 1) */
function flatControls() {
  const c = graph?.controls?.()
  if (!c) return
  c.enableRotate = false
  if (c.mouseButtons) c.mouseButtons.LEFT = 2
  if (c.touches) c.touches.ONE = 1
}
/** 고른 노드를 화면 가운데로 — 지구본을 돌려 그 지점을 정면에 놓듯 카메라를 그 노드 바깥쪽으로 옮긴다 */
function flyTo(id: string, ms = 900) {
  const n = objs.get(id)
  if (!graph || !n || n.x === undefined) return
  if (flat()) {
    // 평면: 그 노드를 가운데로 옮기기만 한다. 글자가 읽히는 거리보다 멀면 그만큼만 당긴다
    const z = Math.min(Math.max(graph.cameraPosition().z, 170), 330)
    graph.cameraPosition({ x: n.x, y: n.y, z }, { x: n.x, y: n.y, z: 0 }, ms)
    return
  }
  const d = Math.hypot(n.x, n.y, n.z)
  const dist = 150
  const pos = d < 1 ? { x: 0, y: 0, z: dist } : { x: n.x * (1 + dist / d), y: n.y * (1 + dist / d), z: n.z * (1 + dist / d) }
  graph.cameraPosition(pos, { x: n.x, y: n.y, z: n.z }, ms)
}
let pendingFit = false
/** 지금 좌표 기준으로 전체가 보이는 거리로 카메라를 물린다(보는 방향은 유지, 중심은 원점).
 *  라이브러리의 zoomToFit 은 쓰지 않는다 — 그쪽은 화면에 그려진 뒤의 행렬(matrixWorld)로 상자를 재는데,
 *  노드를 막 붙인 직후나 탭이 뒤에 있을 때는 그 행렬이 아직 원점이라 카메라가 그래프 안으로 들어갔다(2026-11-28 실측: 거리 32, 그래프 반지름 105). */
function fitNow(ms: number) {
  if (!graph) return
  const ns = (graph.graphData().nodes as any[]).filter((n) => Number.isFinite(n.x))
  if (!ns.length) return
  const cam = graph.camera()
  const half = (cam.fov * Math.PI) / 360
  if (flat()) {
    // 평면: 노드가 차지한 상자의 가운데를 정면에서, 가로·세로 중 빠듯한 쪽에 맞춘다
    const xs = ns.map((n) => n.x), ys = ns.map((n) => n.y)
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys)
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, t = Math.tan(half)
    const dist = Math.max(((y1 - y0) / 2 + 28) / t, ((x1 - x0) / 2 + 44) / (t * cam.aspect)) * 1.03
    graph.cameraPosition({ x: cx, y: cy, z: dist }, { x: cx, y: cy, z: 0 }, ms)
    return
  }
  const reach = Math.max(...ns.map((n) => Math.hypot(n.x, n.y, n.z))) + 30
  const dist = (reach / Math.sin(Math.min(half, Math.atan(Math.tan(half) * cam.aspect)))) * 1.05
  const c = graph.cameraPosition()
  const d = Math.hypot(c.x, c.y, c.z) || 1
  graph.cameraPosition({ x: (c.x / d) * dist, y: (c.y / d) * dist, z: (c.z / d) * dist }, { x: 0, y: 0, z: 0 }, ms)
}
/** 전체가 보이게 — 힘 계산이 노드를 밀어내는 중이라 한 번으로는 모자라다. 지금 한 번, 자리를 잡은 뒤 한 번 더.
 *  그래프가 아직 안 떴으면(라이브러리를 내려받는 중) 뜬 뒤로 미룬다. */
function fit(ms = 700) {
  if (!graph) { pendingFit = true; return }
  fitNow(ms)
  setTimeout(() => fitNow(ms), 1800)
}
defineExpose({ flyTo, fit })

onMounted(async () => {
  if (!el.value) return
  if (!webglOk()) { loading.value = false; emit('unsupported', '이 브라우저에서는 WebGL 을 쓸 수 없습니다.'); return }
  try {
    const [{ default: ForceGraph3D }, st] = await Promise.all([import('3d-force-graph'), import('three-spritetext')])
    SpriteText = st.default
    if (!el.value) return
    graph = new ForceGraph3D(el.value, { controlType: 'orbit' })
      .backgroundColor(cssVar('--graph-bg'))
      .showNavInfo(false)
      .width(el.value.clientWidth).height(props.height)
      .numDimensions(flat() ? 2 : 3)
      .nodeRelSize(4)
      .nodeVal((n: any) => n.size)
      .nodeColor((n: any) => cssVar(dimmed(n.id) ? '--graph-dim' : n.colorVar))
      .nodeOpacity(0.92)
      .nodeLabel(() => '')
      // 이름표 — 항상 보이게 구 아래에 붙인다(마우스를 올려야만 보이면 돌려 보는 맛이 없다)
      .nodeThreeObject((n: any) => {
        const t = new SpriteText(n.label.length > 26 ? `${n.label.slice(0, 25)}…` : n.label)
        const sel = n.id === props.selectedId
        t.color = cssVar(dimmed(n.id) ? '--text-muted' : (sel ? '--accent-primary' : '--text-primary'))
        t.textHeight = (n.emphasis ? 5.5 : (sel ? 4.5 : 3.4)) * (flat() ? FLAT_TEXT : 1)
        t.fontWeight = n.emphasis || sel ? '600' : '400'
        t.fontFace = getComputedStyle(document.body).fontFamily
        const r = Math.cbrt(n.size) * 4
        t.position.set(0, -(r + (n.emphasis ? 5 : 3.5)), 0)
        return t
      })
      .nodeThreeObjectExtend(true)
      .linkColor((l: any) => cssVar(props.highlight && !linkLit(l) ? '--graph-dim' : l.colorVar))
      .linkWidth((l: any) => (linkLit(l) ? 1.4 : (l.faint ? 0.25 : 0.6)))
      .linkOpacity(0.55)
      .linkLabel((l: any) => l.label ?? '')
      .linkDirectionalArrowLength((l: any) => (l.faint ? 0 : 3.2))
      .linkDirectionalArrowRelPos(1)
      .linkDirectionalParticles((l: any) => (linkLit(l) && !l.faint ? 2 : 0))
      .linkDirectionalParticleWidth(1.6)
      .linkDirectionalParticleSpeed(0.008)
      .warmupTicks(30)
      .cooldownTicks(260)
      .cooldownTime(60000)
      .onNodeClick((n: any) => { emit('nodeClick', n.id) })
      .onBackgroundClick(() => emit('backgroundClick'))
    graph.d3Force('link')?.distance((l: any) => (l.faint ? (flat() ? 44 : 58) : 36))
    graph.d3Force('charge')?.strength(flat() ? -90 : -110)
    // 기본으로 들어 있는 '가운데로 모으는 힘'을 뺀다 — 이 힘은 전체 노드의 무게중심을 원점에 맞추려고 매 계산마다 노드를 통째로 옮기는데,
    // 프로젝트는 고정돼 있어 움직이는 것은 리소스뿐이다. 그래서 리소스가 소속 프로젝트를 떠나 화면 가운데로 끌려가고 소속선만 길게 남았다
    // (2026-11-30 실측: 리소스 62개의 무게중심 (3,3), 소속선 평균 168 — 설정한 거리는 58). 뼈대가 고정이라 이 힘은 필요도 없다.
    graph.d3Force('center', null)
    graph.graphData(buildData())
    if (flat()) { graph.cameraPosition({ x: 0, y: 0, z: 620 }, { x: 0, y: 0, z: 0 }); flatControls() }
    else graph.cameraPosition({ x: 0, y: 40, z: 300 })
    ;(el.value as any).__graph = graph      // 점검용 손잡이(브라우저 콘솔·자동 검증에서 카메라·좌표를 읽는다)
    setRotate(props.autoRotate)
    // 사용자가 잡아 돌리기 시작하면 자동 회전을 멈춘다 — "돌리다가 멈추고 누른다"
    el.value.addEventListener('pointerdown', () => emit('grab'))
    ro = new ResizeObserver(resize); ro.observe(el.value)
    mo = new MutationObserver(retheme); mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    loading.value = false
    if (pendingFit) { pendingFit = false; setTimeout(() => fit(), 1500) }
    emit('ready')
  } catch (e) {
    loading.value = false
    emit('unsupported', `3D 그래프를 불러오지 못했습니다 — ${e instanceof Error ? e.message : String(e)}`)
  }
})

watch(() => [props.nodes, props.links], () => { if (graph) graph.graphData(buildData()) })
watch(() => [props.selectedId, props.highlight], restyle)
watch(() => props.autoRotate, (v) => setRotate(v))
watch(() => props.height, resize)

onDeactivated(() => graph?.pauseAnimation())
onActivated(() => { graph?.resumeAnimation(); resize() })
onBeforeUnmount(() => { ro?.disconnect(); mo?.disconnect(); graph?._destructor?.(); graph = null; objs.clear() })
</script>

<template>
  <div class="relative rounded-md overflow-hidden" :style="{ height: `${height}px`, background: 'var(--graph-bg)', border: '1px solid var(--border-default)' }">
    <div ref="el" class="absolute inset-0" :style="{ cursor: dims === 2 ? 'move' : 'grab' }"></div>
    <div v-if="loading" class="absolute inset-0 flex items-center justify-center text-sm" style="color: var(--text-muted);">그래프를 준비하는 중…</div>
  </div>
</template>
