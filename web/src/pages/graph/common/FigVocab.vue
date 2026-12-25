<script setup lang="ts">
/**
 * 그림 — 그래프의 용어 다섯이 그림의 어디인지. 번호는 아래 목록(WHY.vocab.terms)의 순서와 같다:
 * 1 노드 · 2 간선 · 3 레이블 · 4 속성 · 5 경로. 글은 WHY.vocab.fig 에서 오고 자리만 여기서 정한다.
 */
import { EXAMPLE, WHY } from '@/lib/graphCommon'
import './figure.css'

defineProps<{ label: string }>()

const fig = WHY.vocab.fig
const X = [120, 360, 600]
const Y = 104
const R = 26
/** 글자 수로 어림한 알약의 너비(영문 고정폭 10.5px) */
const pillW = (s: string) => Math.round(s.length * 6.4 + 18)
const nodes = fig.nodes.map((n, i) => ({ ...n, x: X[i], color: `var(${EXAMPLE.color[n.kind]})`, short: EXAMPLE.kindLabel[n.kind], w: pillW(n.label) }))
const edges = fig.edges.map((e, i) => ({ ...e, i, x1: X[i] + R + 4, x2: X[i + 1] - R - 7, mid: (X[i] + X[i + 1]) / 2, w: pillW(e.label) }))
const PROP_W = 108
// 번호표의 자리 — [번호, x, y]
const badges: [number, number, number][] = [
  [1, 333, 78],     // 노드(가운데)
  [2, 420, 88],     // 간선(오른쪽 화살표)
  [3, 320, 45],     // 레이블 — 노드
  [3, 287, 75],     // 레이블 — 간선
  [4, 275, 170],    // 속성 — 노드
  [4, 174, 133],    // 속성 — 간선
  [5, 308, 220],    // 경로
]
</script>

<template>
  <svg viewBox="0 0 720 236" role="img" :aria-label="label" class="gcf-svg" style="min-width: 560px; max-width: 820px;">
    <defs>
      <marker id="gcf-vocab-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M0 0 L10 5 L0 10 z" class="gcf-arrowhead" />
      </marker>
    </defs>

    <!-- 간선 — 레이블은 위, 속성은 아래 -->
    <g v-for="e in edges" :key="e.i">
      <line :x1="e.x1" :y1="Y" :x2="e.x2" :y2="Y" class="gcf-edge" marker-end="url(#gcf-vocab-arrow)" />
      <rect :x="e.mid - e.w / 2" y="66" :width="e.w" height="18" rx="9" class="gcf-pill" />
      <text :x="e.mid" y="79" text-anchor="middle" class="gcf-pill-text">{{ e.label }}</text>
      <g v-for="(p, k) in e.props" :key="p">
        <rect :x="e.mid - PROP_W / 2" :y="114 + k * 20" :width="PROP_W" height="18" rx="4" class="gcf-prop" />
        <text :x="e.mid" :y="127 + k * 20" text-anchor="middle" class="gcf-prop-text">{{ p }}</text>
      </g>
    </g>

    <!-- 노드 — 레이블은 위, 이름은 아래 -->
    <g v-for="n in nodes" :key="n.name">
      <rect :x="n.x - n.w / 2" y="36" :width="n.w" height="18" rx="9" class="gcf-pill" />
      <text :x="n.x" y="49" text-anchor="middle" class="gcf-pill-text">{{ n.label }}</text>
      <circle :cx="n.x" :cy="Y" :r="R" class="gcf-node" :style="{ stroke: n.color }" />
      <text :x="n.x" :y="Y + 4" text-anchor="middle" class="gcf-short" :style="{ fill: n.color }">{{ n.short }}</text>
      <text :x="n.x" :y="Y + 46" text-anchor="middle" class="gcf-name">{{ n.name }}</text>
    </g>

    <!-- 속성 — 가운데 노드 -->
    <rect x="287" y="160" width="146" height="20" rx="4" class="gcf-prop" />
    <text x="360" y="174" text-anchor="middle" class="gcf-prop-text">{{ fig.nodeProp }}</text>

    <!-- 경로 — 첫 노드에서 셋째 노드까지 -->
    <path d="M120 164 C 120 204, 180 208, 240 208 L 480 208 C 540 208, 600 204, 600 164" class="gcf-path" />
    <text x="360" y="224" text-anchor="middle" class="gcf-path-text">{{ fig.path }}</text>

    <!-- 번호표 -->
    <g v-for="(b, i) in badges" :key="i">
      <circle :cx="b[1]" :cy="b[2]" r="9" class="gcf-badge" />
      <text :x="b[1]" :y="b[2] + 4" text-anchor="middle" class="gcf-badge-text">{{ b[0] }}</text>
    </g>
  </svg>
</template>
