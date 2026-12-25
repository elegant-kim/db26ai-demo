<script setup lang="ts">
/** 작은 표 — 그림 곁에 두는 테이블의 행. 제목(caption)은 테이블 이름, 값은 고정폭 글꼴. `empty` 는 빈 칸에 보일 글. */
import type { MiniTable } from '@/lib/graphCommon'

withDefaults(defineProps<{ table: MiniTable; empty?: string }>(), { empty: '' })
</script>

<template>
  <div class="gc-mt-wrap">
    <table class="gc-mt">
      <caption v-if="table.caption">{{ table.caption }}</caption>
      <thead><tr><th v-for="h in table.head" :key="h" scope="col">{{ h }}</th></tr></thead>
      <tbody>
        <tr v-for="(r, i) in table.rows" :key="i">
          <td v-for="(c, k) in r" :key="k" :class="{ 'gc-mt-empty': c === '' }">{{ c === '' ? empty : c }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.gc-mt-wrap { overflow-x: auto; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
.gc-mt { width: 100%; border-collapse: collapse; font-family: var(--font-mono); font-size: 12px; }
.gc-mt caption { caption-side: top; text-align: left; padding: 6px 10px; font-family: inherit; font-size: 11.5px; color: var(--text-muted); background: var(--bg-surface); border-bottom: 1px solid var(--border-default); }
.gc-mt th, .gc-mt td { padding: 5px 10px; text-align: left; white-space: nowrap; border-bottom: 1px solid var(--border-default); }
.gc-mt th { font-weight: 600; color: var(--text-secondary); }
.gc-mt td { color: var(--text-primary); }
.gc-mt tbody tr:last-child td { border-bottom: 0; }
.gc-mt-empty { color: var(--text-muted); }
</style>
