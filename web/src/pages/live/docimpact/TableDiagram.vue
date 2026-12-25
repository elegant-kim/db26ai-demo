<script setup lang="ts">
/** 테이블 도식(ERD) — 주요 테이블과 참조. 화살표는 참조하는 테이블에서 참조되는 테이블로, 이름은 그 컬럼. 좌표는 손으로 정했다. */
import { computed } from 'vue'
import { fmtNum } from '@/lib/format'
import type { TableModel } from '@/lib/docimpact'

const props = defineProps<{ model: TableModel; selected: string; use: string }>()
const emit = defineEmits<{ select: [name: string] }>()

const W = 156
const H = 50
const NODES: { id: string; x: number; y: number }[] = [
  { id: 'DIA_REVISION', x: 95, y: 145 }, { id: 'DIA_CHANGE', x: 95, y: 290 }, { id: 'DIA_PROV', x: 95, y: 435 },
  { id: 'DIA_SPACE', x: 365, y: 38 }, { id: 'DIA_DOC', x: 365, y: 145 }, { id: 'DIA_CLAUSE', x: 365, y: 290 },
  { id: 'DIA_LINK', x: 295, y: 435 }, { id: 'DIA_TERM', x: 475, y: 435 }, { id: 'DIA_REQ', x: 655, y: 435 }, { id: 'DIA_REQ_LINK', x: 655, y: 530 },
  { id: 'VEC_DOC', x: 610, y: 38 }, { id: 'VEC_CHUNK', x: 825, y: 38 },
  { id: 'DIA_CLAUSE_TAG', x: 610, y: 290 }, { id: 'DIA_ORG', x: 825, y: 145 }, { id: 'DIA_TOPIC', x: 825, y: 290 }, { id: 'DIA_SCOPE', x: 825, y: 435 },
]
/** 선 — col 은 참조하는 컬럼. 실제 키와 맞는지 tests 가 본다. soft = 외래키로 걸지 않은 참조 */
interface Edge { from: string; to: string; col: string; d: string; x: number; y: number; at?: 'start' | 'middle' | 'end'; soft?: boolean }
const EDGES: Edge[] = [
  { from: 'DIA_DOC', to: 'DIA_SPACE', col: 'space_key', d: 'M365 120 L365 65', x: 372, y: 97, at: 'start' },
  { from: 'DIA_REVISION', to: 'DIA_DOC', col: 'to_doc_id', d: 'M173 145 L285 145', x: 229, y: 137 },
  { from: 'DIA_CHANGE', to: 'DIA_REVISION', col: 'revision_id', d: 'M95 265 L95 172', x: 102, y: 222, at: 'start' },
  { from: 'DIA_CHANGE', to: 'DIA_PROV', col: 'prov_id', d: 'M95 315 L95 408', x: 102, y: 366, at: 'start' },
  { from: 'DIA_CHANGE', to: 'DIA_CLAUSE', col: 'new_clause_id', d: 'M173 290 L285 290', x: 229, y: 282 },
  { from: 'DIA_CLAUSE', to: 'DIA_DOC', col: 'doc_id', d: 'M365 265 L365 172', x: 372, y: 222, at: 'start' },
  { from: 'DIA_CLAUSE', to: 'DIA_CLAUSE', col: 'parent_id', d: 'M320 265 C312 222 262 222 285 274', x: 262, y: 236, at: 'end' },
  { from: 'DIA_CLAUSE', to: 'DIA_PROV', col: 'prov_id', d: 'M300 315 L160 408', x: 212, y: 352, at: 'end' },
  { from: 'DIA_LINK', to: 'DIA_CLAUSE', col: 'src_clause_id', d: 'M302 410 L332 317', x: 298, y: 394, at: 'end' },
  { from: 'DIA_TERM', to: 'DIA_CLAUSE', col: 'def_clause_id', d: 'M462 410 L392 317', x: 420, y: 368, at: 'end' },
  { from: 'DIA_REQ', to: 'DIA_CLAUSE', col: 'clause_id', d: 'M620 410 L432 317', x: 566, y: 372, at: 'start' },
  { from: 'DIA_REQ_LINK', to: 'DIA_REQ', col: 'to_req_id', d: 'M655 505 L655 462', x: 662, y: 488, at: 'start' },
  { from: 'DIA_CLAUSE_TAG', to: 'DIA_CLAUSE', col: 'clause_id', d: 'M532 290 L445 290', x: 488, y: 282 },
  { from: 'DIA_DOC', to: 'VEC_DOC', col: 'vec_doc_id', d: 'M443 130 L560 65', x: 512, y: 106, at: 'start', soft: true },
  { from: 'DIA_DOC', to: 'DIA_ORG', col: 'owner_org', d: 'M443 145 L745 145', x: 620, y: 137, soft: true },
  { from: 'VEC_CHUNK', to: 'VEC_DOC', col: 'doc_id', d: 'M747 38 L690 38', x: 719, y: 30, soft: true },
  { from: 'DIA_CLAUSE_TAG', to: 'DIA_ORG', col: 'tag_key', d: 'M650 265 L770 172', x: 700, y: 212, at: 'end', soft: true },
  { from: 'DIA_CLAUSE_TAG', to: 'DIA_TOPIC', col: 'tag_key', d: 'M688 290 L745 290', x: 717, y: 282, soft: true },
  { from: 'DIA_CLAUSE_TAG', to: 'DIA_SCOPE', col: 'tag_key', d: 'M650 315 L770 408', x: 722, y: 358, at: 'start', soft: true },
]
const tables = computed(() => Object.fromEntries(props.model.tables.map((t) => [t.name, t])))
const nodes = computed(() => NODES.filter((n) => tables.value[n.id]))
const edges = computed(() => EDGES.filter((e) => tables.value[e.from] && tables.value[e.to]))
const used = (name: string) => !props.use || tables.value[name].uses.includes(props.use)
const touches = (e: Edge) => props.selected === e.from || props.selected === e.to
</script>

<template>
  <svg viewBox="0 0 920 566" role="img" aria-label="테이블과 참조 관계" class="w-full h-auto">
    <defs>
      <marker id="erd-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5.5" markerHeight="5.5" orient="auto"><path d="M0 0 L8 4 L0 8 Z" class="tip" /></marker>
      <marker id="erd-arrow-on" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5.5" markerHeight="5.5" orient="auto"><path d="M0 0 L8 4 L0 8 Z" class="tip on" /></marker>
    </defs>
    <g v-for="(e, k) in edges" :key="k" class="edge" :class="{ on: touches(e), soft: e.soft, dim: !used(e.from) || !used(e.to) }">
      <path :d="e.d" class="line" :marker-end="touches(e) ? 'url(#erd-arrow-on)' : 'url(#erd-arrow)'" />
      <text :x="e.x" :y="e.y" :text-anchor="e.at ?? 'middle'">{{ e.col }}</text>
    </g>
    <g v-for="n in nodes" :key="n.id" class="node" :class="[tables[n.id].group, { picked: selected === n.id, dim: !used(n.id) }]" role="button" tabindex="0" :aria-label="`${n.id} ${tables[n.id].label}`" @click="emit('select', n.id)" @keydown.enter="emit('select', n.id)">
      <rect :x="n.x - W / 2" :y="n.y - H / 2" :width="W" :height="H" rx="6" />
      <text :x="n.x" :y="n.y - 4" text-anchor="middle" class="t">{{ n.id }}</text>
      <text :x="n.x" :y="n.y + 14" text-anchor="middle" class="s">{{ tables[n.id].label }}<tspan dx="5" class="n">{{ fmtNum(tables[n.id].rows) }}행</tspan></text>
    </g>
  </svg>
</template>

<style scoped>
text { font-family: var(--font-sans); }
.node { cursor: pointer; outline: none; }
.line { fill: none; stroke: var(--border-strong); stroke-width: 1.4; }
.edge.soft .line { stroke-dasharray: 5 4; }
.edge text { font-family: var(--font-mono); font-size: 11px; fill: var(--text-muted); paint-order: stroke; stroke: var(--bg-elevated); stroke-width: 4px; }
.tip { fill: var(--text-muted); }
.tip.on { fill: var(--accent-primary); }
.edge.on .line { stroke: var(--accent-primary); stroke-width: 1.8; }
.edge.on text { fill: var(--text-primary); }
.node rect { fill: var(--bg-surface); stroke: var(--border-strong); stroke-width: 1.4; }
.node.doc rect { fill: var(--accent-primary-soft); stroke: var(--accent-primary); }
.node.fact rect { fill: var(--accent-info-soft); stroke: var(--accent-info); }
.node.rev rect { fill: var(--accent-warm-soft); stroke: var(--accent-warm); }
.node.vec rect { fill: var(--accent-positive-soft); stroke: var(--accent-positive); }
.node:hover rect, .node:focus-visible rect, .node.picked rect { stroke-width: 2.8; }
.dim { opacity: 0.28; }
.t { font-family: var(--font-mono); font-size: 13px; font-weight: 600; fill: var(--text-primary); }
.s { font-size: 12px; fill: var(--text-secondary); }
.n { fill: var(--text-muted); font-variant-numeric: tabular-nums; }
</style>
