<script setup lang="ts">
/** 문서 온톨로지의 질의 결과 — 내부 이름 아래에 조항 · 문서 · 부서의 이름을 함께 보인다. marks 가 참인 행은 추론으로 더 나온 것. */
withDefaults(defineProps<{ columns?: string[]; rows?: { t: string; literal: boolean }[][]; names?: Record<string, string>; marks?: boolean[]; maxHeight?: string }>(), { maxHeight: '480px' })
</script>

<template>
  <div class="terms" :style="{ maxHeight }">
    <table>
      <thead><tr><th v-for="c in columns" :key="c">?{{ c }}</th></tr></thead>
      <tbody>
        <tr v-for="(r, i) in rows" :key="i" :class="{ added: marks?.[i] }">
          <td v-for="(c, k) in r" :key="k"><span v-if="c.literal">{{ c.t }}</span><template v-else><span v-if="names?.[c.t]" class="nm">{{ names[c.t] }}</span><code :class="{ sub: names?.[c.t] }">{{ c.t }}</code></template><span v-if="marks?.[i] && k === r.length - 1" class="tag">추론</span></td>
        </tr>
        <tr v-if="!rows?.length"><td :colspan="columns?.length || 1" class="none">리턴 결과 없음</td></tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.terms { overflow: auto; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { position: sticky; top: 0; z-index: 1; padding: 7px 10px; text-align: left; font-family: var(--font-mono); font-size: 12.5px; font-weight: 600; color: var(--text-secondary); background: var(--bg-surface); border-bottom: 1px solid var(--border-strong); }
td { position: relative; padding: 5px 10px; border-bottom: 1px solid var(--border-default); color: var(--text-primary); vertical-align: top; overflow-wrap: anywhere; }
tr:last-child td { border-bottom: none; }
tr.added td { background: var(--accent-positive-soft); }
code { font-family: var(--font-mono); font-size: 12.5px; }
code.sub { font-size: 11.5px; color: var(--text-muted); }
.nm { display: block; font-size: 13px; line-height: 1.5; }
.none { text-align: center; color: var(--text-muted); padding: 18px; }
.tag { position: absolute; top: 6px; right: 8px; padding: 1px 7px; border-radius: var(--radius-pill); background: var(--accent-positive); color: var(--text-on-accent); font-size: 11px; }
</style>
