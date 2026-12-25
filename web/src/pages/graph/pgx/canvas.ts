/** 예제 그래프의 Cytoscape 요소 · 모양 — 종류의 색 · 모양은 순서로 정한다(종류의 이름을 적지 않는다). */
import type { PgxEdge, PgxKinds, PgxNode } from '@/lib/pgx'
import { fmtNum } from '@/lib/format'
import type { G3Link, G3Node } from '@/components/demo/Graph3D.vue'
import { layout, type Pos } from './layout'

export const KIND_COLORS = ['--cat-2', '--cat-4', '--cat-3', '--cat-5']
export const KIND_SHAPES = ['ellipse', 'round-rectangle', 'diamond', 'hexagon'] as const
export const kindColor = (kinds: PgxKinds, kind: string) => KIND_COLORS[Math.max(0, kinds.nodes.findIndex((k) => k.kind === kind)) % KIND_COLORS.length]!
export const kindShape = (kinds: PgxKinds, kind: string) => KIND_SHAPES[Math.max(0, kinds.nodes.findIndex((k) => k.kind === kind)) % KIND_SHAPES.length]!

export const fmtProp = (v: unknown) => (typeof v === 'number' ? fmtNum(v) : v == null ? '—' : String(v))

/** 간선의 이름표 — 첫 숫자 속성. 없으면 달지 않는다(같은 종류 이름이 줄줄이 겹친다 — 종류는 범례 · 패널에) */
export function edgeLabel(e: PgxEdge, kinds: PgxKinds): string {
  const k = kinds.edges.find((x) => x.kind === e.kind)
  const num = k?.props.find((p) => typeof e.props[p.key] === 'number')
  return num ? fmtProp(e.props[num.key]) : ''
}

export function positions(nodes: PgxNode[], edges: PgxEdge[]): Map<string, Pos> {
  const kind = new Map(nodes.map((n) => [n.id, n.kind]))
  const links = new Map<string, { a: string; b: string; w: number }>()
  for (const e of edges) {
    if (!kind.has(e.s) || !kind.has(e.t)) continue
    const [a, b] = [e.s, e.t].sort()
    links.set(`${a} ${b}`, { a: a!, b: b!, w: kind.get(a!) === kind.get(b!) ? 1 : 0.35 })
  }
  return layout(nodes.map((n) => n.id), [...links.values()])
}

/** 같은 종류끼리 들어오는 간선 수 — 노드 크기의 기준 */
function inbound(nodes: PgxNode[], edges: PgxEdge[]): Map<string, number> {
  const into = new Map<string, number>()
  const kind = new Map(nodes.map((n) => [n.id, n.kind]))
  for (const e of edges) if (kind.get(e.s) === kind.get(e.t)) into.set(e.t, (into.get(e.t) ?? 0) + 1)
  return into
}

/** 3D 의 요소 — 처음 자리는 2D 배치에 id 로 정한 깊이를 더한 것(같은 데이터면 같은 모양) */
export function scene(nodes: PgxNode[], edges: PgxEdge[], kinds: PgxKinds): { nodes: G3Node[]; links: G3Link[] } {
  const pos = positions(nodes, edges)
  const into = inbound(nodes, edges)
  const xs = [...pos.values()].map((p) => p.x), ys = [...pos.values()].map((p) => p.y)
  const mx = (Math.min(...xs) + Math.max(...xs)) / 2, my = (Math.min(...ys) + Math.max(...ys)) / 2
  const depth = (id: string) => ([...id].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 997, 7) % 101) - 50
  const has = new Set(nodes.map((n) => n.id))
  return {
    nodes: nodes.map((n) => ({
      id: n.id, label: n.label, colorVar: kindColor(kinds, n.kind), size: 1.6 + Math.min(into.get(n.id) ?? 0, 10) * 0.45,
      named: n.kind === kinds.nodes[0]?.kind, x: (pos.get(n.id)!.x - mx) * 0.35, y: -(pos.get(n.id)!.y - my) * 0.35, z: depth(n.id),
    })),
    links: edges.filter((e) => has.has(e.s) && has.has(e.t)).map((e) => ({ id: e.id, source: e.s, target: e.t, label: edgeLabel(e, kinds) })),
  }
}

export function elements(nodes: PgxNode[], edges: PgxEdge[], kinds: PgxKinds, pos: Map<string, Pos>) {
  const into = inbound(nodes, edges)
  const kind = new Map(nodes.map((n) => [n.id, n.kind]))
  return [
    ...nodes.map((n) => ({
      group: 'nodes' as const,
      data: {
        id: n.id, label: n.label, colorVar: kindColor(kinds, n.kind), shape: kindShape(kinds, n.kind),
        size: 24 + Math.min(into.get(n.id) ?? 0, 10) * 2.4, main: n.kind === kinds.nodes[0]?.kind,
      },
      position: { ...pos.get(n.id)! },
    })),
    ...edges.filter((e) => kind.has(e.s) && kind.has(e.t)).map((e) => ({
      group: 'edges' as const, data: { id: e.id, source: e.s, target: e.t, label: edgeLabel(e, kinds) },
    })),
  ]
}

export function cyStyle(color: (name: string) => string, font: string): unknown[] {
  const node = (e: { data: (k: string) => string }) => color(e.data('colorVar'))
  return [
    { selector: 'node', style: {
      shape: 'data(shape)', width: 'data(size)', height: 'data(size)', 'background-color': node, 'background-opacity': 0.9,
      'border-width': 1.5, 'border-color': color('--graph-bg'),
      label: '', 'font-family': font, 'font-size': 13, color: color('--text-primary'), 'text-valign': 'bottom', 'text-halign': 'center', 'text-margin-y': 3,
      'text-wrap': 'wrap', 'text-max-width': 110, 'text-background-color': color('--graph-bg'), 'text-background-opacity': 0.85, 'text-background-padding': 1,
    } },
    { selector: 'node[?main]', style: { label: 'data(label)' } },
    { selector: 'edge', style: {
      'curve-style': 'bezier', 'control-point-step-size': 26, width: 1, opacity: 0.55,
      'line-color': color('--cat-7'), 'target-arrow-shape': 'triangle', 'target-arrow-color': color('--cat-7'), 'arrow-scale': 0.8,
      'font-family': font, 'font-size': 12, color: color('--text-primary'), 'text-background-color': color('--graph-bg'), 'text-background-opacity': 0.92, 'text-background-padding': 2,
    } },
    { selector: 'node.dim', style: { opacity: 0.16 } },
    { selector: 'edge.dim', style: { opacity: 0.07 } },
    { selector: 'node.lit', style: { label: 'data(label)', 'border-color': color('--accent-primary'), 'border-width': 4, 'font-weight': 700, 'z-index': 20 } },
    { selector: 'edge.lit', style: { width: 2.8, opacity: 1, 'line-color': color('--accent-primary'), 'target-arrow-color': color('--accent-primary'), 'arrow-scale': 1.1, 'z-index': 10 } },
    { selector: 'edge.named', style: { label: 'data(label)' } },
    { selector: 'node.sel', style: { label: 'data(label)', 'border-color': color('--text-primary'), 'border-width': 4 } },
    { selector: 'edge.sel', style: { width: 3.5, opacity: 1, label: 'data(label)', 'line-color': color('--text-primary'), 'target-arrow-color': color('--text-primary') } },
  ]
}
