<script setup lang="ts">
/** 질문 하나의 상세 — 검색 방식마다 상위 조각(문서 · 쪽 · 앞 120자 · 정답 표시). 반복했으면 회차를 고른다. */
import { computed, ref } from 'vue'
import Badge from '@/components/ui/Badge.vue'
import Segmented from '@/components/demo/Segmented.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtMs } from '@/lib/format'
import { MODE_LABEL, cellOf, rankText, type EvalItem, type EvalMode, type EvalStep } from '@/lib/vectorEval'

const props = defineProps<{ item: EvalItem; index: number; modes: EvalMode[]; steps: EvalStep[]; repeats: number; error?: string }>()
const run = ref('1')
const runs = computed(() => Array.from({ length: props.repeats }, (_, i) => ({ value: String(i + 1), label: `${i + 1}회차` })))
const shown = computed(() => props.modes.map((mode) => ({ mode, step: cellOf(props.steps, props.index, mode).find((s) => s.run === Number(run.value)) })))
const rewritten = computed(() => shown.value.find((x) => x.step?.rewritten)?.step?.rewritten)
</script>

<template>
  <div class="flex flex-col gap-3 pt-1">
    <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs" style="color: var(--text-secondary);">
      <span>doc <b class="font-mono">{{ item.doc }}</b></span>
      <span v-if="item.page">page <b class="font-mono">{{ item.page }}</b></span>
      <span v-if="item.expect">expect <b class="font-mono">{{ item.expect }}</b></span>
      <span v-if="rewritten">재작성한 질의 — {{ rewritten }}</span>
    </div>
    <ErrorBox :message="error" />
    <Segmented v-if="repeats > 1 && !error" v-model="run" :options="runs" size="sm" />
    <div v-if="!error" class="grid grid-cols-1 gap-3 items-start" :class="{ 'lg:grid-cols-2': modes.length > 1 }">
      <section v-for="x in shown" :key="x.mode" class="flex flex-col gap-1 min-w-0">
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-xs font-semibold" style="color: var(--text-primary);">{{ MODE_LABEL[x.mode] }}</span>
          <template v-if="x.step"><Badge>{{ rankText(x.step) }}</Badge><span class="text-[11px]" style="color: var(--text-muted);">{{ fmtMs(x.step.ms) }}</span></template>
        </div>
        <template v-if="x.step">
          <ErrorBox :message="x.step.error" mono />
          <ErrorBox :message="x.step.rewrite_error" title="질의 재작성 실패 — 원래 질문으로 검색" />
          <ErrorBox :message="x.step.rerank_error" title="재정렬 실패 — 검색 순서" />
          <ol v-if="x.step.chunks.length" class="rounded-md overflow-hidden" style="border: 1px solid var(--border-default);">
            <li v-for="c in x.step.chunks" :key="c.rank" class="chunk" :class="{ hit: c.hit }">
              <div class="flex flex-wrap items-center gap-2 text-[11px]" style="color: var(--text-muted);">
                <b class="font-mono">{{ c.rank }}</b><span class="truncate max-w-[280px]" :title="c.file ?? ''">{{ c.file }}</span><span>p.{{ c.page ?? '?' }}</span>
                <Badge v-if="c.hit" tone="positive">정답</Badge>
              </div>
              <div class="text-xs break-words" style="color: var(--text-secondary);">{{ c.text }}</div>
            </li>
          </ol>
          <span v-else-if="!x.step.error" class="text-xs" style="color: var(--text-muted);">0건</span>
        </template>
        <span v-else class="text-xs" style="color: var(--text-muted);">—</span>
      </section>
    </div>
  </div>
</template>

<style scoped>
.chunk { padding: 6px 10px; }
.chunk + .chunk { border-top: 1px solid var(--border-default); }
.chunk.hit { background: var(--accent-positive-soft); }
</style>
