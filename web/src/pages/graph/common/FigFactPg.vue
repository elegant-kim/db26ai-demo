<script setup lang="ts">
/** 그림 — 한 가지 사실을 Property Graph 로: 노드 둘(레이블 · 속성) + 간선 하나(레이블 · 속성). */
import { MODELS } from '@/lib/graphCommon'
import './figure.css'

defineProps<{ label: string }>()

const f = MODELS.fact
const BOX_W = 210
const xs = [4, 386]
const nodes = f.pgNodes.map((n, i) => {
  const [key, value] = (n.props[0] ?? '').split(': ')
  return { ...n, x: xs[i], cx: xs[i] + BOX_W / 2, key, value }
})
</script>

<template>
  <svg viewBox="0 0 600 150" role="img" :aria-label="label" class="gcf-svg" style="min-width: 480px; max-width: 680px;">
    <defs>
      <marker id="gcf-pg-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M0 0 L10 5 L0 10 z" class="gcf-arrowhead" />
      </marker>
    </defs>

    <g v-for="n in nodes" :key="n.name">
      <rect :x="n.x" y="22" :width="BOX_W" height="106" rx="8" class="gcf-box" />
      <rect :x="n.cx - 54" y="32" width="108" height="18" rx="9" class="gcf-pill" />
      <text :x="n.cx" y="45" text-anchor="middle" class="gcf-pill-text">{{ n.label }}</text>
      <text :x="n.cx" y="74" text-anchor="middle" class="gcf-name-strong">{{ n.name }}</text>
      <text :x="n.cx" y="96" text-anchor="middle" class="gcf-prop-key">{{ n.key }}</text>
      <text :x="n.cx" y="112" text-anchor="middle" class="gcf-prop-text">{{ n.value }}</text>
    </g>

    <line x1="218" y1="75" x2="378" y2="75" class="gcf-edge" marker-end="url(#gcf-pg-arrow)" />
    <rect x="268" y="46" width="64" height="18" rx="9" class="gcf-pill" />
    <text x="300" y="59" text-anchor="middle" class="gcf-pill-text">{{ f.pgEdge.label }}</text>
    <rect x="242" y="86" width="116" height="20" rx="4" class="gcf-prop" />
    <text x="300" y="100" text-anchor="middle" class="gcf-prop-text">{{ f.pgEdge.props[0] }}</text>
  </svg>
</template>
