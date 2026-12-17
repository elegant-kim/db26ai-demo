<script setup lang="ts">
/** RDF 값의 표 — 이름(IRI)은 짧게(`:intB_c12`), 글은 따옴표 없이 + 언어 표시. `new` 가 붙은 줄은 추론으로 더 나온 것. */
import type { RdfTerm } from '@/lib/rdf'

withDefaults(defineProps<{ columns: string[]; rows: RdfTerm[][]; maxHeight?: string; emptyText?: string; newLabel?: string }>(),
  { maxHeight: '360px', emptyText: '결과가 없습니다.', newLabel: '추론' })
</script>

<template>
  <div class="rdf-table" :style="{ maxHeight }">
    <table>
      <thead><tr><th v-for="c in columns" :key="c">{{ c }}</th></tr></thead>
      <tbody>
        <tr v-for="(line, i) in rows" :key="i" :class="{ added: line[0]?.new }">
          <td v-for="(t, j) in line" :key="j" :title="t.kind === 'uri' ? (t.v ?? '') : undefined">
            <span v-if="t.kind === 'none'" class="muted">—</span>
            <span v-else-if="t.kind === 'literal'" class="lit">{{ t.v }}<sup v-if="t.lang" class="lang">{{ t.lang }}</sup></span>
            <span v-else class="iri">{{ t.short }}</span>
            <span v-if="j === line.length - 1 && line[0]?.new" class="tag">{{ newLabel }}</span>
          </td>
        </tr>
        <tr v-if="!rows.length"><td :colspan="Math.max(1, columns.length)" class="muted empty">{{ emptyText }}</td></tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.rdf-table { overflow: auto; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { position: sticky; top: 0; text-align: left; padding: 6px 10px; background: var(--bg-surface); color: var(--text-secondary); font-weight: 600; font-size: 12px; border-bottom: 1px solid var(--border-default); white-space: nowrap; }
td { padding: 6px 10px; border-bottom: 1px solid var(--border-default); color: var(--text-primary); vertical-align: top; overflow-wrap: anywhere; }
tr:last-child td { border-bottom: none; }
tr.added td { background: var(--accent-positive-soft); }
.iri { font-family: var(--font-mono, ui-monospace, monospace); font-size: 12px; }
.lit { color: var(--text-primary); }
.lang { margin-left: 3px; font-size: 10px; color: var(--text-muted); }
.muted { color: var(--text-muted); }
.empty { text-align: center; padding: 18px 10px; }
.tag { margin-left: 8px; padding: 1px 7px; border-radius: var(--radius-pill); background: var(--accent-positive); color: var(--text-on-accent); font-size: 11px; white-space: nowrap; }
</style>
