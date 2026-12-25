<script setup lang="ts">
/**
 * 그림 — 같은 사실을 RDF 트리플로: 이름(IRI) 다섯과 술어 다섯. 어휘(종류와 그 계층)는 점선.
 * 글은 데이터(MODELS.fact.triples)에서 — 순서: 0 사실 · 1 주어의 종류 · 2 목적어의 종류 · 3, 4 종류의 계층. 자리만 여기서 정한다.
 */
import { MODELS } from '@/lib/graphCommon'
import './figure.css'

const t = MODELS.fact.triples

defineProps<{ label: string; vocabLegend: string }>()
</script>

<template>
  <svg viewBox="0 0 680 196" role="img" :aria-label="label" class="gcf-svg" style="min-width: 540px; max-width: 760px;">
    <defs>
      <marker id="gcf-rdf-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M0 0 L10 5 L0 10 z" class="gcf-arrowhead" />
      </marker>
    </defs>

    <!-- 술어 — 데이터 -->
    <line x1="172" y1="40" x2="506" y2="40" class="gcf-edge" marker-end="url(#gcf-rdf-arrow)" />
    <text x="340" y="31" text-anchor="middle" class="gcf-edge-label">{{ t[0].p }}</text>
    <line x1="120" y1="58" x2="120" y2="132" class="gcf-edge" marker-end="url(#gcf-rdf-arrow)" />
    <text x="129" y="99" class="gcf-edge-label">{{ t[1].p }}</text>
    <line x1="560" y1="58" x2="560" y2="132" class="gcf-edge" marker-end="url(#gcf-rdf-arrow)" />
    <text x="569" y="99" class="gcf-edge-label">{{ t[2].p }}</text>
    <!-- 술어 — 어휘(종류의 계층) -->
    <line x1="186" y1="154" x2="294" y2="154" class="gcf-edge gcf-edge-dash" marker-end="url(#gcf-rdf-arrow)" />
    <text x="240" y="145" text-anchor="middle" class="gcf-edge-label">{{ t[3].p }}</text>
    <line x1="494" y1="154" x2="386" y2="154" class="gcf-edge gcf-edge-dash" marker-end="url(#gcf-rdf-arrow)" />
    <text x="440" y="145" text-anchor="middle" class="gcf-edge-label">{{ t[4].p }}</text>

    <!-- 이름 — 데이터 -->
    <rect x="70" y="24" width="100" height="32" rx="16" class="gcf-box" />
    <text x="120" y="44" text-anchor="middle" class="gcf-name">{{ t[0].s }}</text>
    <rect x="510" y="24" width="100" height="32" rx="16" class="gcf-box" />
    <text x="560" y="44" text-anchor="middle" class="gcf-name">{{ t[0].o }}</text>

    <!-- 이름 — 어휘(종류) -->
    <rect x="58" y="138" width="124" height="32" rx="16" class="gcf-box gcf-box-vocab" />
    <text x="120" y="158" text-anchor="middle" class="gcf-name">{{ t[1].o }}</text>
    <rect x="298" y="138" width="84" height="32" rx="16" class="gcf-box gcf-box-vocab" />
    <text x="340" y="158" text-anchor="middle" class="gcf-name">{{ t[3].o }}</text>
    <rect x="498" y="138" width="124" height="32" rx="16" class="gcf-box gcf-box-vocab" />
    <text x="560" y="158" text-anchor="middle" class="gcf-name">{{ t[2].o }}</text>

    <text x="676" y="190" text-anchor="end" class="gcf-sub">{{ vocabLegend }}</text>
  </svg>
</template>
