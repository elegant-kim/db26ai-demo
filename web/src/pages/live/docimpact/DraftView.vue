<script setup lang="ts">
/** 개정안 — 신·구조문대비표, 개정 사유와 그 근거 조항, 의무 요소 반영 확인, 확인 사항(검증에 걸린 것 포함). */
import { AlertTriangle, Check, X as XIcon } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import type { Draft, Mark } from '@/lib/docimpact'

defineProps<{ draft: Draft }>()
const emit = defineEmits<{ open: [node: string] }>()
const blank = (m: Mark[]) => !m.length
</script>

<template>
  <div>
    <p v-if="draft.head" class="head">{{ draft.head }}</p>
    <div v-if="draft.failed" class="err"><AlertTriangle :size="15" :stroke-width="1.75" class="shrink-0 mt-0.5" />개정안 생성 실패 — {{ draft.failed }}</div>
    <div v-if="draft.table.length" class="wrap">
      <table>
        <thead><tr><th>현행</th><th>개정안</th></tr></thead>
        <tbody>
          <tr v-for="(r, i) in draft.table" :key="i" :class="r.kind">
            <td v-for="side in (['old', 'new'] as const)" :key="side" :class="{ none: blank(r[side]) }"><template v-for="(m, k) in r[side]" :key="k"><del v-if="m[0] === 'del'">{{ m[1] }}</del><ins v-else-if="m[0] === 'ins'">{{ m[1] }}</ins><template v-else>{{ m[1] }}</template></template></td>
          </tr>
        </tbody>
      </table>
    </div>

    <template v-if="draft.reasons.length">
      <h5>개정 사유</h5>
      <ul class="list">
        <li v-for="(r, i) in draft.reasons" :key="i">{{ r.text }}<template v-if="r.sources.length"><button v-for="x in r.sources" :key="x.unit" type="button" class="src" :title="x.text" @click="emit('open', x.unit)">{{ x.name || x.unit }}</button></template></li>
      </ul>
    </template>
    <template v-if="draft.parts.length">
      <h5>의무 요소 반영</h5>
      <ul class="list plain">
        <li v-for="(p, i) in draft.parts" :key="i"><component :is="p.label ? Check : XIcon" :size="14" :stroke-width="2.25" :style="{ color: p.label ? 'var(--accent-positive)' : 'var(--accent-negative)' }" class="shrink-0 mt-1" /><span>{{ p.what }}<em v-if="p.label">{{ p.label }}{{ p.new ? ' (개정안)' : ' (현행)' }}</em><em v-else class="bad">누락</em></span></li>
      </ul>
    </template>
    <template v-if="draft.check.length || draft.issues.length">
      <h5>확인 사항</h5>
      <ul class="list">
        <li v-for="(x, i) in draft.issues" :key="`i${i}`"><Badge tone="warm">{{ x.label }}</Badge> {{ x.text }}</li>
        <li v-for="(x, i) in draft.check" :key="`c${i}`">{{ x.text }}</li>
      </ul>
    </template>
  </div>
</template>

<style scoped>
.head { margin: 0 0 10px; font-size: 14px; font-weight: 500; color: var(--text-primary); }
.err { display: flex; gap: 8px; margin-bottom: 10px; padding: 8px 12px; border-left: 3px solid var(--accent-negative); border-radius: var(--radius-control); background: var(--accent-negative-soft); font-size: 13px; color: var(--text-primary); }
.wrap { border: 1px solid var(--border-strong); border-radius: var(--radius-control); overflow: hidden; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 13.5px; }
th { padding: 7px 14px; text-align: left; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); background: var(--bg-surface); border-bottom: 1px solid var(--border-strong); }
td { padding: 7px 14px; vertical-align: top; line-height: 1.75; color: var(--text-primary); border-bottom: 1px solid var(--border-default); overflow-wrap: anywhere; }
td + td, th + th { border-left: 1px solid var(--border-strong); }
tr:last-child td { border-bottom: none; }
tr.head td { font-weight: 600; }
tr.same td { color: var(--text-muted); font-size: 12.5px; }
del { color: var(--accent-negative); text-decoration: line-through; text-decoration-thickness: 1px; background: var(--accent-negative-soft); }
ins { color: var(--accent-positive); text-decoration: underline; text-underline-offset: 3px; text-decoration-thickness: 1px; background: var(--accent-positive-soft); }
h5 { margin: 16px 0 6px; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); }
.list { margin: 0; padding-left: 16px; font-size: 13px; line-height: 1.7; color: var(--text-primary); list-style: disc; }
.list li + li { margin-top: 3px; }
.plain { padding-left: 0; list-style: none; }
.plain li { display: flex; gap: 6px; }
.plain em { margin-left: 8px; font-style: normal; font-size: 12px; color: var(--text-muted); }
.plain em.bad { color: var(--accent-negative); font-weight: 600; }
.src { margin-left: 8px; padding: 0 6px; border: 1px solid var(--border-default); border-radius: 4px; background: var(--bg-surface); color: var(--text-secondary); font-size: 12px; }
.src:hover { border-color: var(--accent-primary); color: var(--accent-primary); }
</style>
