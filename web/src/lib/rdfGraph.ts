/**
 * ③ Graph › RDF › 그래프 탐색 — 서버의 노드 · 간선(/api/rdf/graph)에서 그릴 것을 정한다(순수 함수).
 * 색 · 이름은 데이터에서 읽는다 — 예제의 낱말을 적지 않는다.
 * 자리는 힘 배치가 아니라 계산한다: 간선의 도착 쪽이 위(계층 배치), **원본 간선만으로** 정해 추론을 켜도 노드가 움직이지 않는다.
 */
import type { RdfGraph, RdfGraphEdge, RdfGraphNode } from './rdf'

const RDF_TYPE = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#type'
const SYMMETRIC = 'http://www.w3.org/2002/07/owl#SymmetricProperty'
const TYPE_COLORS = ['--cat-2', '--cat-3', '--cat-4', '--cat-5', '--cat-6', '--cat-8', '--cat-1']
export const PLAIN_COLOR = '--cat-7'
export const INFERRED_COLOR = '--accent-primary'

export interface RdfTypeColor { id: string; label: string; colorVar: string }
export interface RdfViewNode { id: string; label: string; kind: RdfGraphNode['kind']; colorVar: string; inferredType: boolean; w: number; h: number; x: number; y: number }
export interface RdfViewEdge { id: string; source: string; target: string; label: string; inferred: boolean; bend: number; quiet: boolean; peer: boolean }
export interface RdfView {
  nodes: RdfViewNode[]; edges: RdfViewEdge[]; types: RdfTypeColor[]; key: string
  shown: { asserted: number; inferred: number }; hidden: number; loops: number
  /** 그릴 수 있는 추론 간선의 술어별 건수(많은 것부터) */
  inferredPreds: { p: string; n: number }[]
  /** 지금 보이는 추론 술어 — '' 는 전부 */
  only: string
}

/** 노드의 대표 종류 — 원본에 적힌 것이 먼저, 없으면 추론이 만든 것. */
export function typeOf(n: RdfGraphNode, edges: RdfGraphEdge[]): { id: string; inferred: boolean } | null {
  const mine = edges.filter((e) => e.s === n.id && e.p === RDF_TYPE)
  const pick = mine.filter((e) => !e.inferred)
  const list = (pick.length ? pick : mine).map((e) => e.o).sort()
  return list.length ? { id: list[0]!, inferred: !pick.length } : null
}

/** 종류 → 색. 원본의 종류를 먼저 배정해 추론을 켜고 꺼도 같은 종류는 같은 색이다. */
function typeColors(g: RdfGraph): Map<string, string> {
  const used = g.nodes.filter((n) => n.kind === 'resource').map((n) => typeOf(n, g.edges)).filter((t) => t !== null)
  const asserted = [...new Set(used.filter((t) => !t.inferred).map((t) => t.id))].sort()
  const inferred = [...new Set(used.filter((t) => t.inferred).map((t) => t.id))].sort().filter((t) => !asserted.includes(t))
  return new Map([...asserted, ...inferred].map((t, i) => [t, TYPE_COLORS[i % TYPE_COLORS.length]!]))
}

const NODE_W = 150
const GAP_X = 70
const GAP_Y = 115
/** 추론 간선이 이보다 많으면 술어 하나만 먼저 보인다 */
const CROWD = 30

/** 처음에 보일 추론 술어 — 많지 않으면 전부(''), 많으면 20건 이하에서 가장 많은 것. */
export function defaultInferred(preds: { p: string; n: number }[]): string {
  if (preds.reduce((s, x) => s + x.n, 0) <= CROWD) return ''
  return (preds.find((x) => x.n <= 20) ?? preds[preds.length - 1])!.p
}
const ROW_WIDTH = 1300
const textWidth = (s: string) => [...s].reduce((n, c) => n + (c.charCodeAt(0) > 0x2e80 ? 12.5 : 7), 0)
const nodeHeight = (label: string) => 22 + Math.max(1, Math.ceil(textWidth(label) / (NODE_W - 16))) * 17

/** 같은 층에 둘 노드들(대칭 관계로 이어진 것)을 한 덩어리로 — 덩어리 안은 사슬의 끝에서부터 따라간 순서라 짝이 나란히 선다. */
function groups(ids: string[], peers: { source: string; target: string }[]): Map<string, string[]> {
  const near = new Map(ids.map((id) => [id, [] as string[]]))
  for (const p of peers) {
    if (p.source === p.target || !near.has(p.source) || !near.has(p.target)) continue
    near.get(p.source)!.push(p.target)
    near.get(p.target)!.push(p.source)
  }
  near.forEach((l) => l.sort())
  const out = new Map<string, string[]>()
  const byDegree = [...ids].sort((a, b) => near.get(a)!.length - near.get(b)!.length || a.localeCompare(b))
  for (const start of byDegree) {
    if (out.has(start)) continue
    const chain: string[] = []
    const walk = (id: string) => {
      if (out.has(id)) return
      out.set(id, chain)
      chain.push(id)
      near.get(id)!.forEach(walk)
    }
    walk(start)
  }
  return out
}

/** 계층 배치 — 연결 요소마다 층(가장 긴 경로)을 나누고 이웃의 가운데에 놓은 뒤, 요소를 왼쪽부터 줄바꿈해 채운다. `peers` 로 이어진 노드는 같은 층에 나란히. */
export function layout(ids: string[], links: { source: string; target: string }[], peers: { source: string; target: string }[] = []): Map<string, { x: number; y: number }> {
  const order = [...ids].sort()
  const out = new Map(order.map((id) => [id, [] as string[]]))
  const near = new Map(order.map((id) => [id, [] as string[]]))
  for (const l of [...links].sort((a, b) => (a.source + a.target).localeCompare(b.source + b.target))) {
    if (l.source === l.target || !out.has(l.source) || !out.has(l.target)) continue
    out.get(l.source)!.push(l.target)
    near.get(l.source)!.push(l.target)
    near.get(l.target)!.push(l.source)
  }
  for (const l of peers) {
    if (l.source === l.target || !out.has(l.source) || !out.has(l.target)) continue
    near.get(l.source)!.push(l.target)
    near.get(l.target)!.push(l.source)
  }
  const group = groups(order, peers)
  const rank = new Map<string, number>()
  const visiting = new Set<string>()
  const depth = (id: string): number => {
    const known = rank.get(id)
    if (known !== undefined) return known
    const mine = group.get(id)!
    mine.forEach((m) => visiting.add(m))
    let d = 0
    for (const m of mine) for (const t of out.get(m)!) if (!visiting.has(t)) d = Math.max(d, depth(t) + 1)   // 고리의 되돌아오는 선은 세지 않는다
    mine.forEach((m) => { visiting.delete(m); rank.set(m, d) })
    return d
  }
  order.forEach(depth)

  const done = new Set<string>()
  const parts: string[][] = []
  for (const start of order) {
    if (done.has(start)) continue
    const part = [start]
    done.add(start)
    for (let i = 0; i < part.length; i++) for (const n of near.get(part[i]!)!) if (!done.has(n)) { done.add(n); part.push(n) }
    parts.push(part)
  }
  parts.sort((a, b) => b.length - a.length || [...a].sort()[0]!.localeCompare([...b].sort()[0]!))

  const pos = new Map<string, { x: number; y: number }>()
  const step = NODE_W + GAP_X
  let left = 0, top = 0, rowHeight = 0
  for (const part of parts) {
    const layers: string[][] = []
    for (const id of [...part].sort()) (layers[rank.get(id)!] ??= []).push(id)
    const x = new Map<string, number>()
    layers.forEach((l) => l.forEach((id, i) => x.set(id, i * step)))
    const place = (layer: string[]) => {
      const want = new Map(layer.map((id) => {
        const ns = near.get(id)!.filter((n) => rank.get(n) !== rank.get(id))
        return [id, ns.length ? ns.reduce((s, n) => s + x.get(n)!, 0) / ns.length : x.get(id)!]
      }))
      // 덩어리는 구성원이 원하는 자리의 평균에 붙여 세운다
      const centre = new Map<string[], number>()
      for (const id of layer) {
        const g = group.get(id)!
        if (centre.has(g)) continue
        const linked = g.filter((m) => near.get(m)!.some((n) => rank.get(n) !== rank.get(m)))
        const from = linked.length ? linked : g
        centre.set(g, from.reduce((s, m) => s + want.get(m)!, 0) / from.length)
      }
      for (const id of layer) { const g = group.get(id)!; if (g.length > 1) want.set(id, centre.get(g)! + (g.indexOf(id) - (g.length - 1) / 2) * step) }
      layer.sort((a, b) => centre.get(group.get(a)!)! - centre.get(group.get(b)!)! || group.get(a)![0]!.localeCompare(group.get(b)![0]!)
        || group.get(a)!.indexOf(a) - group.get(b)!.indexOf(b))
      let edge = -Infinity
      for (const id of layer) { const at = Math.max(want.get(id)!, edge); x.set(id, at); edge = at + step }
      // 겹침을 오른쪽으로 민 만큼 층 전체를 되돌려 가운데를 맞춘다
      const shift = layer.reduce((s, id) => s + x.get(id)! - want.get(id)!, 0) / layer.length
      for (const id of layer) x.set(id, x.get(id)! - shift)
    }
    for (let round = 0; round < 2; round++) {
      for (let i = 1; i < layers.length; i++) place(layers[i]!)
      for (let i = layers.length - 2; i >= 0; i--) place(layers[i]!)
    }
    const min = Math.min(...part.map((id) => x.get(id)!))
    const width = Math.max(...part.map((id) => x.get(id)!)) - min + NODE_W
    const height = (layers.length - 1) * GAP_Y + 60
    if (left && left + width > ROW_WIDTH) { left = 0; top += rowHeight + 50; rowHeight = 0 }
    for (const id of part) pos.set(id, { x: left + x.get(id)! - min, y: top + rank.get(id)! * GAP_Y })
    left += width + 60
    rowHeight = Math.max(rowHeight, height)
  }
  return pos
}

/**
 * 화면에 그릴 것 — `showTypes` 를 끄면 rdf:type 간선과 종류(class) 노드를 감춘다(종류는 노드의 색 · 이름표로). 자기 자신을 가리키는 간선은 그리지 않는다.
 * `only` 는 추론 간선의 술어 하나(짧은 이름) — '' 는 전부, null 은 `defaultInferred`.
 */
export function buildView(g: RdfGraph, showTypes: boolean, only: string | null = null): RdfView {
  const byId = new Map(g.nodes.map((n) => [n.id, n]))
  const isClass = (id: string) => byId.get(id)?.kind === 'class'
  const loops = g.edges.filter((e) => e.s === e.o).length
  const drawable = g.edges.filter((e) => e.s !== e.o && (showTypes || (e.p !== RDF_TYPE && !isClass(e.s) && !isClass(e.o))))
  const count = new Map<string, number>()
  for (const e of drawable) if (e.inferred) count.set(e.p_short, (count.get(e.p_short) ?? 0) + 1)
  const inferredPreds = [...count].map(([p, n]) => ({ p, n })).sort((a, b) => b.n - a.n || a.p.localeCompare(b.p))
  const pick = only === null || (only && !count.has(only)) ? defaultInferred(inferredPreds) : only
  const edges = drawable.filter((e) => !e.inferred || !pick || e.p_short === pick)
  const linked = new Set(edges.flatMap((e) => [e.s, e.o]))
  const nodes = g.nodes.filter((n) => (showTypes || n.kind !== 'class')
    && (linked.has(n.id) || n.literals.length > 0 || (n.kind !== 'property' && n.types.length > 0)))
  const colors = typeColors(g)

  // 대칭 관계(owl:SymmetricProperty)로 이어진 둘은 위아래가 아니라 같은 층
  const symmetric = new Set(g.edges.filter((e) => e.p === RDF_TYPE && e.o === SYMMETRIC).map((e) => e.s))
  const asserted = edges.filter((e) => !e.inferred).map((e) => ({ source: e.s, target: e.o, peer: symmetric.has(e.p) }))
  const base = asserted.filter((e) => !e.peer)
  const peers = asserted.filter((e) => e.peer)
  const inBase = new Set(asserted.flatMap((e) => [e.source, e.target]))
  // 원본만으로 자리를 정한다 — 원본에 선이 없는 노드 가운데 원본에 값 · 종류가 있는 것은 함께, 추론에만 나오는 것은 맨 아래 줄
  const fromData = (n: RdfGraphNode) => inBase.has(n.id) || n.literals.some((l) => !l.inferred) || g.edges.some((e) => e.s === n.id && !e.inferred)
  const pos = layout(nodes.filter(fromData).map((n) => n.id), base, peers)
  const bottom = pos.size ? Math.max(...[...pos.values()].map((p) => p.y)) : 0
  nodes.filter((n) => !pos.has(n.id)).map((n) => n.id).sort().forEach((id, i) => pos.set(id, { x: (i % 6) * (NODE_W + GAP_X), y: bottom + GAP_Y * (1 + Math.floor(i / 6)) }))

  const viewNodes = nodes.map((n) => {
    const t = n.kind === 'resource' ? typeOf(n, g.edges) : null
    return { id: n.id, label: n.label, kind: n.kind, colorVar: (t && colors.get(t.id)) || PLAIN_COLOR, inferredType: !!t?.inferred,
      w: NODE_W, h: nodeHeight(n.label), ...pos.get(n.id)! }
  })
  const pair = new Map<string, number>()
  const viewEdges = edges.map((e) => {
    const k = [e.s, e.o].sort().join(' ')
    const i = e.inferred ? (pair.get(k) ?? 0) : 0
    if (e.inferred) pair.set(k, i + 1)
    return { id: `${e.s} ${e.p} ${e.o}`, source: e.s, target: e.o, label: e.p_short, inferred: e.inferred, bend: 42 + i * 30, quiet: e.p === RDF_TYPE || (isClass(e.s) && isClass(e.o)), peer: symmetric.has(e.p) }
  })
  const inferred = edges.filter((e) => e.inferred).length
  const used = new Set(nodes.filter((n) => n.kind === 'resource').map((n) => typeOf(n, g.edges)?.id))
  return {
    nodes: viewNodes, edges: viewEdges,
    types: [...colors].filter(([id]) => used.has(id)).map(([id, colorVar]) => ({ id, label: byId.get(id)?.label ?? id, colorVar })),
    key: `${g.set}|${g.rulebase}|${showTypes}|${pick}|${viewNodes.length}|${viewEdges.length}`,
    shown: { asserted: edges.length - inferred, inferred }, hidden: g.edges.length - edges.length - loops, loops, inferredPreds, only: pick,
  }
}

/** Cytoscape 의 모양 — 색은 토큰 이름을 `color` 로 풀어 쓴다(캔버스는 CSS 변수를 모른다). */
export function cyStyle(color: (name: string) => string, font: string): unknown[] {
  const node = (e: { data: (k: string) => string }) => color(e.data('colorVar'))
  return [
    { selector: 'node', style: {
      shape: 'round-rectangle', width: 'data(w)', height: 'data(h)', label: 'data(label)',
      'font-family': font, 'font-size': 12.5, 'line-height': 1.3, color: color('--text-primary'),
      'text-wrap': 'wrap', 'text-max-width': NODE_W - 14, 'text-valign': 'center', 'text-halign': 'center',
      'background-color': node, 'background-opacity': 0.16, 'border-color': node, 'border-width': 1.4,
      'underlay-color': color('--graph-bg'), 'underlay-opacity': 1, 'underlay-padding': 0, 'underlay-shape': 'round-rectangle',
    } },
    { selector: 'node[kind = "class"]', style: { shape: 'cut-rectangle', 'background-opacity': 0.05, 'font-weight': 600 } },
    { selector: 'node[kind = "property"]', style: { shape: 'ellipse', 'background-opacity': 0.05, 'underlay-shape': 'ellipse' } },
    { selector: 'node[?inferredType]', style: { 'border-style': 'dashed', 'border-width': 2 } },
    { selector: 'edge', style: {
      'curve-style': 'bezier', 'z-compound-depth': 'bottom', width: 1.4, 'line-color': color(PLAIN_COLOR),
      'target-arrow-shape': 'triangle', 'target-arrow-color': color(PLAIN_COLOR), 'arrow-scale': 1,
      label: 'data(label)', 'font-family': font, 'font-size': 10.5, color: color('--text-secondary'),
      'text-background-color': color('--graph-bg'), 'text-background-opacity': 0.92, 'text-background-padding': 2,
    } },
    { selector: 'edge[?inferred]', style: {
      'curve-style': 'unbundled-bezier', 'control-point-distances': 'data(bend)', 'control-point-weights': 0.5,
      'line-style': 'dashed', width: 1.8, 'line-color': color(INFERRED_COLOR), 'target-arrow-color': color(INFERRED_COLOR), color: color(INFERRED_COLOR),
    } },
    { selector: 'edge[?peer][!inferred]', style: { 'target-arrow-shape': 'none' } },
    // 종류 간선(rdf:type · 종류끼리)은 수가 많아 이름표를 접고, 고른 노드의 것만 보인다
    { selector: 'edge[?quiet]', style: { 'text-opacity': 0, 'text-background-opacity': 0 } },
    { selector: '.dim', style: { opacity: 0.18 } },
    { selector: 'node.sel', style: { 'border-color': color('--accent-primary'), 'border-width': 3.5, 'background-opacity': 0.3 } },
    { selector: 'edge.lit', style: { width: 2.8, 'text-opacity': 1, 'text-background-opacity': 0.92 } },
  ]
}

export const cyElements = (v: RdfView) => [
  ...v.nodes.map((n) => ({ group: 'nodes' as const, data: { ...n }, position: { x: n.x, y: n.y } })),
  ...v.edges.map((e) => ({ group: 'edges' as const, data: { ...e } })),
]
