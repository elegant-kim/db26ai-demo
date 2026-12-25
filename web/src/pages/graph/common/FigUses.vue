<script setup lang="ts">
/**
 * 그림 — 샘플 환경에서 한 종류의 관계(「쓴다」)만 골라 왼쪽(쓰는 쪽)에서 오른쪽(쓰이는 쪽)으로 놓는다.
 * 데이터는 그래프 탐색과 같은 API 의 것이고, 자리는 힘 배치가 아니라 계산한다 — 같은 데이터면 같은 자리.
 * 열 = 쓰는 쪽에서 떨어진 걸음 수. 열을 건너뛰는 간선은 사이 열에 빈 자리를 하나 잡아 지나가게 한다(노드 뒤로 지나가지 않게).
 */
import { computed } from 'vue'
import { projectColorVar, type EnvEdge, type EnvNode } from '@/lib/graph'
import './figure.css'

const props = defineProps<{ nodes: EnvNode[]; edges: EnvEdge[]; rel: string; label: string; projectNames: Record<string, string> }>()

const W = 960
const NODE_W = 172
const NODE_H = 28
const ROW = 36
const PAD = 12

interface Item { id: string; node?: EnvNode }
interface Pt { x: number; y: number }

const view = computed(() => {
  const picked = props.edges.filter((e) => e.type === props.rel)
  const ids = new Set<string>()
  for (const e of picked) { ids.add(e.source); ids.add(e.target) }
  const nodes = props.nodes.filter((n) => ids.has(n.id))
  const known = new Set(nodes.map((n) => n.id))
  const live = picked.filter((e) => known.has(e.source) && known.has(e.target) && e.source !== e.target)

  // 열 — 가장 긴 길의 걸음 수. 고리가 있어도 끝나게 횟수를 막는다
  const depth = new Map<string, number>(nodes.map((n) => [n.id, 0]))
  for (let round = 0; round < nodes.length; round++) {
    let moved = false
    for (const e of live) {
      const d = (depth.get(e.source) ?? 0) + 1
      if (d > (depth.get(e.target) ?? 0) && d < nodes.length) { depth.set(e.target, d); moved = true }
    }
    if (!moved) break
  }
  // 들어오는 간선이 없는 노드는 가장 가까운 대상의 바로 앞 열로 당긴다 — 긴 간선을 줄인다
  for (const n of nodes) {
    if (live.some((e) => e.target === n.id)) continue
    const outs = live.filter((e) => e.source === n.id).map((e) => depth.get(e.target) ?? 0)
    if (outs.length) depth.set(n.id, Math.max(0, Math.min(...outs) - 1))
  }
  const maxDepth = Math.max(0, ...depth.values())
  const projects = [...new Set(nodes.map((n) => n.project))].sort()

  // 자리 — 노드와, 열을 건너뛰는 간선이 지나가는 빈 자리
  const cols: Item[][] = Array.from({ length: maxDepth + 1 }, () => [])
  const sorted = [...nodes].sort((a, b) => projects.indexOf(a.project) - projects.indexOf(b.project) || a.name.localeCompare(b.name))
  for (const n of sorted) cols[depth.get(n.id) ?? 0].push({ id: n.id, node: n })
  const chains: string[][] = []
  const segs: [string, string][] = []
  live.forEach((e, i) => {
    const a = depth.get(e.source) ?? 0
    const b = depth.get(e.target) ?? 0
    const chain = [e.source]
    for (let c = a + 1; c < b; c++) { const id = `via:${i}:${c}`; cols[c].push({ id }); chain.push(id) }
    chain.push(e.target)
    chains.push(chain)
    for (let k = 0; k + 1 < chain.length; k++) segs.push([chain[k], chain[k + 1]])
  })

  // 줄 — 이웃 열에서 이어진 자리의 평균 높이로 몇 번 오가며 맞춘다(선이 덜 엇갈리게)
  const at = new Map<string, number>()
  const place = (c: number) => cols[c].forEach((it, i) => at.set(it.id, i - (cols[c].length - 1) / 2))
  cols.forEach((_, c) => place(c))
  const mean = (id: string, from: 0 | 1) => {
    const near = segs.filter((s) => s[1 - from] === id).map((s) => at.get(s[from]) ?? 0)
    return near.length ? near.reduce((x, y) => x + y, 0) / near.length : at.get(id) ?? 0
  }
  for (let round = 0; round < 6; round++) {
    const forward = round % 2 === 0
    for (let k = 0; k <= maxDepth; k++) {
      const c = forward ? k : maxDepth - k
      const keyed = cols[c].map((it) => ({ it, key: mean(it.id, forward ? 0 : 1) }))
      keyed.sort((x, y) => x.key - y.key)
      cols[c] = keyed.map((x) => x.it)
      place(c)
    }
  }

  const rows = Math.max(1, ...cols.map((c) => c.length))
  const height = PAD * 2 + rows * ROW
  const step = maxDepth > 0 ? (W - PAD * 2 - NODE_W) / maxDepth : 0
  const pos = new Map<string, Pt>()
  cols.forEach((col, c) => {
    const top = PAD + ((rows - col.length) * ROW) / 2
    col.forEach((it, i) => pos.set(it.id, { x: PAD + c * step, y: top + i * ROW + ROW / 2 }))
  })
  const curve = (p: Pt, q: Pt) => {
    const bend = Math.max(24, (q.x - p.x) * 0.5)
    return ` C ${p.x + bend} ${p.y}, ${q.x - bend} ${q.y}, ${q.x} ${q.y}`
  }

  return {
    height,
    projects,
    nodes: cols.flat().filter((it) => it.node).map((it) => {
      const p = pos.get(it.id) as Pt
      const n = it.node as EnvNode
      return { id: n.id, name: n.name, x: p.x, y: p.y - NODE_H / 2, color: `var(${projectColorVar(projects, n.project)})` }
    }),
    edges: chains.map((chain, i) => {
      const first = pos.get(chain[0]) as Pt
      let p: Pt = { x: first.x + NODE_W + 2, y: first.y }
      let d = `M${p.x} ${p.y}`
      chain.slice(1).forEach((id, k) => {
        const q = pos.get(id) as Pt
        const last = k === chain.length - 2
        const into: Pt = { x: last ? q.x - 7 : q.x, y: q.y }
        d += curve(p, into)
        if (!last) { p = { x: q.x + NODE_W, y: q.y }; d += ` L ${p.x} ${p.y}` }
      })
      return { key: i, d }
    }),
  }
})
const clip = (s: string) => (s.length > 23 ? `${s.slice(0, 22)}…` : s)
</script>

<template>
  <div>
    <svg :viewBox="`0 0 ${W} ${view.height}`" role="img" :aria-label="label" class="gcf-svg" style="min-width: 760px; max-width: 1120px;">
      <defs>
        <marker id="gcf-uses-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0 0 L10 5 L0 10 z" class="gcf-arrowhead" />
        </marker>
      </defs>
      <path v-for="e in view.edges" :key="e.key" :d="e.d" class="gcf-edge" marker-end="url(#gcf-uses-arrow)" />
      <g v-for="n in view.nodes" :key="n.id">
        <rect :x="n.x" :y="n.y" :width="NODE_W" :height="NODE_H" rx="6" class="gcf-box" :style="{ stroke: n.color }" />
        <rect :x="n.x" :y="n.y" width="5" :height="NODE_H" rx="2" :style="{ fill: n.color }" />
        <text :x="n.x + 14" :y="n.y + 18" class="gcf-name">{{ clip(n.name) }}</text>
      </g>
    </svg>
    <ul class="gc-uses-legend">
      <li v-for="p in view.projects" :key="p">
        <span class="gc-uses-dot" :style="{ background: `var(${projectColorVar(view.projects, p)})` }"></span>{{ projectNames[p] ?? p }}
      </li>
    </ul>
  </div>
</template>

<style scoped>
.gc-uses-legend { list-style: none; margin: 10px 0 0; padding: 0; display: flex; flex-wrap: wrap; justify-content: center; gap: 6px 16px; font-size: 12px; color: var(--text-secondary); }
.gc-uses-legend li { display: inline-flex; align-items: center; gap: 6px; }
.gc-uses-dot { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }
</style>
