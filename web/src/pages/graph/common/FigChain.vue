<script setup lang="ts">
/** 그림 — 리소스 4건과 「쓴다」 관계 3건을 노드와 간선으로. 색은 2D 구성도와 같은 분류 색. */
import { CHAIN_EDGES, CHAIN_NODES } from '@/lib/graphCommon'
import { FAMILY_COLOR, familyOf } from '@/lib/graphMap'
import './figure.css'

defineProps<{ label: string }>()

const X = [80, 230, 380, 530]
const Y = 56
const R = 24
const nodes = CHAIN_NODES.map((n, i) => ({ ...n, x: X[i], color: `var(${FAMILY_COLOR[familyOf(n.type)]})` }))
const edges = CHAIN_EDGES.map((e, i) => ({ ...e, x1: X[i] + R + 4, x2: X[i + 1] - R - 7, mid: (X[i] + X[i + 1]) / 2 }))
</script>

<template>
  <svg viewBox="0 0 610 134" role="img" :aria-label="label" class="gcf-svg" style="min-width: 460px; max-width: 720px;">
    <defs>
      <marker id="gcf-chain-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M0 0 L10 5 L0 10 z" class="gcf-arrowhead" />
      </marker>
    </defs>
    <g v-for="e in edges" :key="e.src">
      <line :x1="e.x1" :y1="Y" :x2="e.x2" :y2="Y" class="gcf-edge" marker-end="url(#gcf-chain-arrow)" />
      <text :x="e.mid" :y="Y - 9" text-anchor="middle" class="gcf-edge-label">{{ e.rel }}</text>
    </g>
    <g v-for="n in nodes" :key="n.name">
      <circle :cx="n.x" :cy="Y" :r="R" class="gcf-node" :style="{ stroke: n.color }" />
      <text :x="n.x" :y="Y + 4" text-anchor="middle" class="gcf-short" :style="{ fill: n.color }">{{ n.short }}</text>
      <text :x="n.x" :y="Y + 46" text-anchor="middle" class="gcf-name">{{ n.name }}</text>
      <text :x="n.x" :y="Y + 62" text-anchor="middle" class="gcf-sub">{{ n.typeLabel }}</text>
    </g>
  </svg>
</template>
