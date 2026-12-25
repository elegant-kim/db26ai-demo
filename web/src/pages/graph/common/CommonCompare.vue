<script setup lang="ts">
/**
 * 비교 표 — 첫 칸은 항목, 나머지는 견주는 두 쪽. `accent` 로 준 열(0부터)을 강조한다.
 * 줄에 근거(`basis`)가 있으면 항목 아래에 「문서」 · 「실측」 을 붙인다.
 */
import Badge from '@/components/ui/Badge.vue'
import { BASIS_LABEL, type CompareTable } from '@/lib/graphCommon'
import CommonText from './CommonText.vue'

withDefaults(defineProps<{ data: CompareTable; accent?: number; headLabel?: string }>(), { accent: -1, headLabel: '' })
</script>

<template>
  <div>
    <div class="gc-cmp-wrap">
      <table class="gc-cmp">
        <thead>
          <tr>
            <th scope="col" class="gc-cmp-corner">{{ headLabel }}</th>
            <th v-for="(c, i) in data.columns" :key="c" scope="col" :class="{ 'gc-cmp-accent': i === accent }">{{ c }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in data.rows" :key="r.head">
            <th scope="row">
              <span class="gc-cmp-head">{{ r.head }}</span>
              <Badge v-if="r.basis" :tone="r.basis === 'measured' ? 'warm' : 'info'" class="gc-cmp-basis">{{ BASIS_LABEL[r.basis] }}</Badge>
            </th>
            <td v-for="(c, i) in r.cells" :key="i" :class="{ 'gc-cmp-accent': i === accent }"><CommonText :text="c" /></td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="data.foot" class="gc-cmp-foot">{{ data.foot }}</p>
  </div>
</template>

<style scoped>
.gc-cmp-wrap { overflow-x: auto; border: 1px solid var(--border-default); border-radius: var(--radius-card); }
.gc-cmp { width: 100%; min-width: 640px; border-collapse: collapse; font-size: 13px; line-height: 1.6; table-layout: fixed; }
.gc-cmp th, .gc-cmp td { padding: 10px 14px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--border-default); }
.gc-cmp tbody tr:last-child th, .gc-cmp tbody tr:last-child td { border-bottom: 0; }
.gc-cmp thead th { font-size: 13px; font-weight: 600; color: var(--text-primary); background: var(--bg-surface); }
.gc-cmp-corner { width: 22%; }
.gc-cmp tbody th { font-weight: 600; color: var(--text-primary); background: var(--bg-surface); }
.gc-cmp td { color: var(--text-secondary); }
.gc-cmp thead th.gc-cmp-accent { color: var(--accent-primary); background: var(--accent-primary-soft); }
.gc-cmp td.gc-cmp-accent { color: var(--text-primary); }
.gc-cmp-head { display: block; }
.gc-cmp-basis { margin-top: 4px; }
.gc-cmp-foot { margin: 8px 0 0; font-size: 12px; line-height: 1.6; color: var(--text-muted); }
</style>
