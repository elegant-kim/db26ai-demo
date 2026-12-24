<script setup lang="ts">
/** 온톨로지 도식 — 클래스 11개와 그 사이의 프로퍼티. 건수는 지금 그래프의 것이고, 누르면 오른쪽 상세가 바뀐다. 좌표는 손으로 정했다(같은 자리에 늘 같은 것). */
import { computed } from 'vue'
import { fmtNum } from '@/lib/format'
import type { Ontology } from '@/lib/docimpact'

const props = defineProps<{ model: Ontology; selected: string }>()
const emit = defineEmits<{ select: [name: string] }>()

type Group = 'core' | 'meaning' | 'event'
interface Node { id: string; x: number; y: number; w: number; h: number; group: Group; sub?: string[] }
const NODES: Node[] = [
  { id: 'Revision', x: 85, y: 52, w: 110, h: 48, group: 'event' },
  { id: 'Norm', x: 440, y: 52, w: 210, h: 62, group: 'core', sub: ['ExternalNorm', 'InternalNorm'] },
  { id: 'OrgUnit', x: 820, y: 52, w: 110, h: 48, group: 'meaning' },
  { id: 'Change', x: 85, y: 250, w: 120, h: 56, group: 'event' },
  { id: 'Provision', x: 440, y: 250, w: 190, h: 84, group: 'core', sub: ['Article', 'Paragraph', 'Item', 'SubItem'] },
  { id: 'Role', x: 820, y: 250, w: 110, h: 48, group: 'meaning' },
  { id: 'Requirement', x: 225, y: 430, w: 120, h: 52, group: 'meaning' },
  { id: 'Term', x: 440, y: 430, w: 120, h: 52, group: 'meaning' },
  { id: 'Topic', x: 640, y: 430, w: 110, h: 48, group: 'meaning' },
  { id: 'Scope', x: 820, y: 430, w: 120, h: 52, group: 'meaning' },
  { id: 'Company', x: 820, y: 532, w: 100, h: 42, group: 'meaning' },
]
/** 선 — rel 은 어휘의 이름. 주어 · 목적어가 도식과 맞는지 tests/test_di_live.py 가 본다 */
interface Edge { rel: string; from: string; to: string; d: string; x: number; y: number; at?: 'start' | 'middle' | 'end' }
const EDGES: Edge[] = [
  { rel: 'revisionOf', from: 'Revision', to: 'Norm', d: 'M140 52 L333 52', x: 237, y: 43 },
  { rel: 'ownedBy', from: 'Norm', to: 'OrgUnit', d: 'M545 52 L763 52', x: 655, y: 43 },
  { rel: 'inRevision', from: 'Change', to: 'Revision', d: 'M85 222 L85 78', x: 92, y: 152, at: 'start' },
  { rel: 'changes', from: 'Change', to: 'Provision', d: 'M145 250 L343 250', x: 245, y: 241 },
  { rel: 'inDocument', from: 'Provision', to: 'Norm', d: 'M440 208 L440 85', x: 447, y: 112, at: 'start' },
  { rel: 'partOf', from: 'Provision', to: 'Provision', d: 'M400 208 C388 140 270 140 343 226', x: 316, y: 147 },
  { rel: 'directlyDependsOn', from: 'Provision', to: 'Provision', d: 'M480 208 C492 140 610 140 537 226', x: 566, y: 147 },
  { rel: 'responsibleRole', from: 'Provision', to: 'Role', d: 'M535 250 L763 250', x: 650, y: 241 },
  { rel: 'memberOf', from: 'Role', to: 'OrgUnit', d: 'M820 226 L820 78', x: 813, y: 152, at: 'end' },
  { rel: 'affectsRequirement', from: 'Change', to: 'Requirement', d: 'M115 278 L193 402', x: 143, y: 345, at: 'end' },
  { rel: 'statedIn', from: 'Requirement', to: 'Provision', d: 'M255 404 L363 294', x: 304, y: 340, at: 'end' },
  { rel: 'implementsRequirement', from: 'Requirement', to: 'Requirement', d: 'M165 420 C118 404 118 456 163 440', x: 140, y: 476 },
  { rel: 'usesTerm', from: 'Provision', to: 'Term', d: 'M422 292 L422 402', x: 416, y: 374, at: 'end' },
  { rel: 'definedBy', from: 'Term', to: 'Provision', d: 'M458 404 L458 294', x: 464, y: 350, at: 'start' },
  { rel: 'termDependsOn', from: 'Term', to: 'Term', d: 'M500 420 C547 404 547 456 502 440', x: 532, y: 476 },
  { rel: 'affectsTerm', from: 'Change', to: 'Term', d: 'M40 278 L40 505 Q40 517 52 517 L428 517 Q440 517 440 505 L440 458', x: 240, y: 509 },
  { rel: 'hasTopic', from: 'Provision', to: 'Topic', d: 'M500 292 L610 404', x: 577, y: 352, at: 'start' },
  { rel: 'appliesTo', from: 'Provision', to: 'Scope', d: 'M535 275 L764 410', x: 684, y: 346, at: 'start' },
  { rel: 'broaderScope', from: 'Scope', to: 'Scope', d: 'M880 420 C918 404 918 456 882 440', x: 912, y: 396, at: 'end' },
  { rel: 'holdsLicense', from: 'Company', to: 'Scope', d: 'M820 511 L820 458', x: 827, y: 489, at: 'start' },
]
const classes = computed(() => Object.fromEntries(props.model.classes.map((c) => [c.name, c])))
const rels = computed(() => Object.fromEntries(props.model.relations.map((r) => [r.name, r])))
const count = (rel: string) => (rels.value[rel]?.asserted ?? 0) + (rels.value[rel]?.inferred ?? 0)
const touches = (e: Edge) => props.selected === e.rel || props.selected === e.from || props.selected === e.to
const dim = computed(() => EDGES.some(touches))
</script>

<template>
  <svg viewBox="0 0 920 560" role="img" aria-label="온톨로지 클래스와 프로퍼티" class="w-full h-auto">
    <defs>
      <marker id="onto-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5.5" markerHeight="5.5" orient="auto"><path d="M0 0 L8 4 L0 8 Z" class="tip" /></marker>
      <marker id="onto-arrow-on" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5.5" markerHeight="5.5" orient="auto"><path d="M0 0 L8 4 L0 8 Z" class="tip on" /></marker>
    </defs>
    <g v-for="e in EDGES" :key="e.rel" class="edge" :class="{ on: touches(e), dim: dim && !touches(e), inf: rels[e.rel]?.layer === 'INF', picked: selected === e.rel }" @click="emit('select', e.rel)">
      <path :d="e.d" class="hit" />
      <path :d="e.d" class="line" :marker-end="touches(e) ? 'url(#onto-arrow-on)' : 'url(#onto-arrow)'" />
      <text :x="e.x" :y="e.y" :text-anchor="e.at ?? 'middle'">{{ rels[e.rel]?.label ?? e.rel }}<tspan dx="4" class="n">{{ fmtNum(count(e.rel)) }}</tspan></text>
    </g>
    <g v-for="n in NODES" :key="n.id" class="node" :class="[n.group, { picked: selected === n.id }]" @click="emit('select', n.id)">
      <rect :x="n.x - n.w / 2" :y="n.y - n.h / 2" :width="n.w" :height="n.h" rx="8" />
      <text :x="n.x" :y="n.sub ? n.y - n.h / 2 + 24 : n.y - 3" text-anchor="middle" class="t">{{ classes[n.id]?.label }}</text>
      <text :x="n.x" :y="n.sub ? n.y - n.h / 2 + 42 : n.y + 14" text-anchor="middle" class="c">{{ fmtNum(classes[n.id]?.count) }}</text>
      <text v-if="n.id === 'Provision'" :x="n.x" :y="n.y + 30" text-anchor="middle" class="s">{{ n.sub?.map((c) => `${classes[c]?.label} ${fmtNum(classes[c]?.count)}`).join(', ') }}</text>
      <text v-else-if="n.sub" :x="n.x" :y="n.y + 25" text-anchor="middle" class="s">{{ n.sub.map((c) => `${classes[c]?.label} ${fmtNum(classes[c]?.count)}`).join(', ') }}</text>
    </g>
  </svg>
</template>

<style scoped>
text { font-family: var(--font-sans); }
.edge, .node { cursor: pointer; }
.line { fill: none; stroke: var(--border-strong); stroke-width: 1.4; }
.hit { fill: none; stroke: transparent; stroke-width: 12; }
.edge.inf .line { stroke-dasharray: 5 4; }
.edge text { font-size: 12px; fill: var(--text-secondary); paint-order: stroke; stroke: var(--bg-elevated); stroke-width: 4px; }
.edge .n { fill: var(--text-muted); font-variant-numeric: tabular-nums; }
.tip { fill: var(--text-muted); }
.tip.on { fill: var(--accent-primary); }
.edge.on .line, .edge:hover .line { stroke: var(--accent-primary); stroke-width: 1.8; }
.edge.on text, .edge:hover text { fill: var(--text-primary); }
.edge.picked text { font-weight: 600; fill: var(--accent-primary); }
.edge.dim:not(:hover) { opacity: 0.55; }
.node rect { stroke-width: 1.4; }
.node.core rect { fill: var(--accent-primary-soft); stroke: var(--accent-primary); }
.node.meaning rect { fill: var(--accent-info-soft); stroke: var(--accent-info); }
.node.event rect { fill: var(--accent-warm-soft); stroke: var(--accent-warm); }
.node:hover rect, .node.picked rect { stroke-width: 2.8; }
.t { font-size: 14.5px; font-weight: 600; fill: var(--text-primary); }
.c { font-size: 13px; fill: var(--text-secondary); font-variant-numeric: tabular-nums; }
.s { font-size: 11px; fill: var(--text-muted); font-variant-numeric: tabular-nums; }
</style>
