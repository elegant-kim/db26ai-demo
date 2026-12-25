<script setup lang="ts">
/**
 * 그림 — 그래프의 용어 다섯이 그림의 어디인지. 번호는 아래 목록(WHY.vocab.terms)의 순서와 같다:
 * 1 노드 · 2 간선 · 3 레이블 · 4 속성 · 5 경로.
 */
import { CHAIN_NODES } from '@/lib/graphCommon'
import { FAMILY_COLOR, familyOf } from '@/lib/graphMap'
import './figure.css'

defineProps<{ label: string }>()

const X = [120, 360, 600]
const Y = 100
const R = 26
const nodes = CHAIN_NODES.slice(0, 3).map((n, i) => ({ ...n, x: X[i], color: `var(${FAMILY_COLOR[familyOf(n.type)]})` }))
const edges = [0, 1].map((i) => ({ i, x1: X[i] + R + 4, x2: X[i + 1] - R - 7 }))
// 번호표의 자리 — [번호, x, y]
const badges: [number, number, number][] = [
  [1, 328, 76],     // 노드(가운데)
  [2, 240, 82],     // 간선(왼쪽 화살표)
  [3, 284, 39],     // 레이블 — 노드
  [3, 436, 67],     // 레이블 — 간선
  [4, 262, 165],    // 속성 — 노드
  [4, 410, 125],    // 속성 — 간선
  [5, 300, 214],    // 경로
]
</script>

<template>
  <svg viewBox="0 0 720 232" role="img" :aria-label="label" class="gcf-svg" style="min-width: 560px; max-width: 820px;">
    <defs>
      <marker id="gcf-vocab-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M0 0 L10 5 L0 10 z" class="gcf-arrowhead" />
      </marker>
    </defs>

    <!-- 간선 -->
    <line v-for="e in edges" :key="e.i" :x1="e.x1" :y1="Y" :x2="e.x2" :y2="Y" class="gcf-edge" marker-end="url(#gcf-vocab-arrow)" />

    <!-- 노드 -->
    <g v-for="n in nodes" :key="n.name">
      <circle :cx="n.x" :cy="Y" :r="R" class="gcf-node" :style="{ stroke: n.color }" />
      <text :x="n.x" :y="Y + 4" text-anchor="middle" class="gcf-short" :style="{ fill: n.color }">{{ n.short }}</text>
      <text :x="n.x" :y="Y + 46" text-anchor="middle" class="gcf-name">{{ n.name }}</text>
    </g>

    <!-- 레이블 — 가운데 노드와 오른쪽 간선 -->
    <rect x="306" y="30" width="108" height="18" rx="9" class="gcf-pill" />
    <text x="360" y="43" text-anchor="middle" class="gcf-pill-text">oci_resource</text>
    <rect x="450" y="58" width="60" height="18" rx="9" class="gcf-pill" />
    <text x="480" y="71" text-anchor="middle" class="gcf-pill-text">relates</text>

    <!-- 속성 — 가운데 노드와 오른쪽 간선 -->
    <rect x="276" y="155" width="168" height="20" rx="4" class="gcf-prop" />
    <text x="360" y="169" text-anchor="middle" class="gcf-prop-text">resource_type: 'Instance'</text>
    <rect x="424" y="115" width="112" height="20" rx="4" class="gcf-prop" />
    <text x="480" y="129" text-anchor="middle" class="gcf-prop-text">rel_type: 'USES'</text>

    <!-- 경로 — 첫 노드에서 셋째 노드까지 -->
    <path d="M120 162 C 120 200, 180 204, 240 204 L 480 204 C 540 204, 600 200, 600 162" class="gcf-path" />
    <text x="360" y="218" text-anchor="middle" class="gcf-path-text">경로 — 2단계</text>

    <!-- 번호표 -->
    <g v-for="(b, i) in badges" :key="i">
      <circle :cx="b[1]" :cy="b[2]" r="9" class="gcf-badge" />
      <text :x="b[1]" :y="b[2] + 4" text-anchor="middle" class="gcf-badge-text">{{ b[0] }}</text>
    </g>
  </svg>
</template>
