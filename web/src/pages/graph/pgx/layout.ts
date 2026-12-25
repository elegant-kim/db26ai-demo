/**
 * 예제 그래프의 자리 — 결정적 힘 배치(무작위 없음: 같은 데이터면 같은 자리). 연결 요소마다 따로 놓고 큰 것부터 줄에 채운다.
 * 같은 종류끼리의 간선을 더 세게 당겨 같은 종류의 무리가 모이고, 다른 종류의 노드는 그 곁에 붙는다.
 */
export interface Pos { x: number; y: number }
export interface Link { a: string; b: string; w: number }

const K = 100               // 이웃 사이의 기준 거리
const MIN_GAP = 72          // 노드 중심 사이의 최소 거리
const GOLDEN = Math.PI * (3 - Math.sqrt(5))

function components(ids: string[], links: Link[]): string[][] {
  const parent = new Map(ids.map((i) => [i, i]))
  const find = (i: string): string => { let c = i; while (parent.get(c) !== c) c = parent.get(c)!; parent.set(i, c); return c }
  for (const l of links) parent.set(find(l.a), find(l.b))
  const out = new Map<string, string[]>()
  for (const i of ids) { const r = find(i); (out.get(r) ?? out.set(r, []).get(r)!).push(i) }
  return [...out.values()].sort((a, b) => b.length - a.length || a[0]!.localeCompare(b[0]!, 'en', { numeric: true }))
}

function place(ids: string[], links: Link[]): Pos[] {
  const n = ids.length
  const at = new Map(ids.map((id, i) => [id, i]))
  const p = ids.map((_, i) => ({ x: K * 0.8 * Math.sqrt(i + 0.5) * Math.cos(i * GOLDEN), y: K * 0.8 * Math.sqrt(i + 0.5) * Math.sin(i * GOLDEN) }))
  const es = links.filter((l) => l.a !== l.b).map((l) => [at.get(l.a)!, at.get(l.b)!, l.w] as const)
  const rounds = n < 3 ? 0 : 500
  for (let r = 0; r < rounds; r++) {
    const d = p.map(() => ({ x: 0, y: 0 }))
    for (let i = 0; i < n; i++) {
      for (let j = i + 1; j < n; j++) {
        const dx = p[i]!.x - p[j]!.x, dy = p[i]!.y - p[j]!.y
        const dist = Math.max(Math.hypot(dx, dy), 1)
        const f = (K * K) / (dist * dist)
        d[i]!.x += dx * f; d[i]!.y += dy * f; d[j]!.x -= dx * f; d[j]!.y -= dy * f
      }
      // 가운데로 — 흩어지지 않게
      d[i]!.x -= p[i]!.x * 0.07; d[i]!.y -= p[i]!.y * 0.13
    }
    for (const [i, j, w] of es) {
      const dx = p[i]!.x - p[j]!.x, dy = p[i]!.y - p[j]!.y
      const f = (Math.hypot(dx, dy) / K) * w * 0.5
      d[i]!.x -= dx * f; d[i]!.y -= dy * f; d[j]!.x += dx * f; d[j]!.y += dy * f
    }
    const temp = K * 0.6 * (1 - r / rounds) + 1
    for (let i = 0; i < n; i++) {
      const len = Math.max(Math.hypot(d[i]!.x, d[i]!.y), 1e-6)
      const step = Math.min(len, temp)
      p[i]!.x += (d[i]!.x / len) * step; p[i]!.y += (d[i]!.y / len) * step
    }
  }
  if (n === 2) { p[0] = { x: 0, y: 0 }; p[1] = { x: K * 1.4, y: 0 } }
  for (let r = 0; r < 60; r++) {
    let moved = false
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      const dx = p[i]!.x - p[j]!.x, dy = p[i]!.y - p[j]!.y
      const dist = Math.hypot(dx, dy)
      if (dist >= MIN_GAP) continue
      moved = true
      const ux = dist ? dx / dist : Math.cos(i), uy = dist ? dy / dist : Math.sin(i)
      const push = (MIN_GAP - dist) / 2
      p[i]!.x += ux * push; p[i]!.y += uy * push; p[j]!.x -= ux * push; p[j]!.y -= uy * push
    }
    if (!moved) break
  }
  return p
}

export function layout(ids: string[], links: Link[]): Map<string, Pos> {
  const sorted = [...ids].sort((a, b) => a.localeCompare(b, 'en', { numeric: true }))
  const out = new Map<string, Pos>()
  const boxes = components(sorted, links).map((part) => {
    const set = new Set(part)
    const p = place(part, links.filter((l) => set.has(l.a) && set.has(l.b)))
    // 넓은 화면에 맞게 — 세로로 긴 덩어리는 눕힌다
    let xs = p.map((q) => q.x), ys = p.map((q) => q.y)
    if (Math.max(...ys) - Math.min(...ys) > Math.max(...xs) - Math.min(...xs)) { p.forEach((q) => { const t = q.x; q.x = q.y; q.y = -t }); xs = p.map((q) => q.x); ys = p.map((q) => q.y) }
    const minX = Math.min(...xs), minY = Math.min(...ys)
    return { part, p: p.map((q) => ({ x: q.x - minX, y: q.y - minY })), w: Math.max(...xs) - minX, h: Math.max(...ys) - minY }
  })
  const rowWidth = Math.max(1100, ...boxes.map((b) => b.w))
  let left = 0, top = 0, rowHeight = 0
  for (const b of boxes) {
    if (left && left + b.w > rowWidth) { left = 0; top += rowHeight + 110; rowHeight = 0 }
    b.part.forEach((id, i) => out.set(id, { x: left + b.p[i]!.x, y: top + b.p[i]!.y }))
    left += b.w + 140
    rowHeight = Math.max(rowHeight, b.h)
  }
  return out
}
