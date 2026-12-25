<script setup lang="ts">
/** 「정확도 측정」 서브탭 — 세트 → 설정 → 실행 → 결과. 검색만 하고 답변은 만들지 않는다. 결과는 브라우저에만 남는다. */
import { computed, onActivated, onMounted, ref } from 'vue'
import { Upload, FileDown, Play, Square, Download, ChevronDown, ChevronRight, ListChecks, Settings2, BarChart3 } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtDateTime, fmtNum } from '@/lib/format'
import { download } from '@/lib/nl2sqlEval'
import { MODES, MODE_LABEL, cellOf, modeSummary, rankText, templateCsv, toCsv, toMarkdown } from '@/lib/vectorEval'
import { useVectorEvalStore } from '@/stores/vectorEval'
import VectorEvalDetail from './eval/VectorEvalDetail.vue'

const e = useVectorEvalStore()
const fileInput = ref<HTMLInputElement | null>(null)
const open = ref<Record<number, boolean>>({})

onMounted(() => { void e.loadMeta() })
onActivated(() => { if (!e.running) void e.loadMeta() })

function onFile(ev: Event) { const f = (ev.target as HTMLInputElement).files?.[0]; if (f) void e.load(f); (ev.target as HTMLInputElement).value = '' }
function onDrop(ev: DragEvent) { const f = ev.dataTransfer?.files?.[0]; if (f && !e.running) void e.load(f) }
function template() { download('vector_eval_template.csv', templateCsv(), 'text/csv;charset=utf-8') }

const run = computed(() => e.run)
const summaries = computed(() => (run.value?.modes ?? []).map((mode) => ({ mode, ...modeSummary(run.value!.steps, mode) })))
const rows = computed(() => (run.value?.items ?? []).map((item, index) => ({
  index, item,
  error: run.value!.questions.find((q) => q.index === index)?.error,
  cells: run.value!.modes.map((mode) => ({ mode, steps: cellOf(run.value!.steps, index, mode) })),
})))
const percent = computed(() => (run.value?.total ? Math.round((run.value.steps.length / run.value.total) * 100) : 0))
const tone = (rank: number | null, error?: string) => (error ? 'warm' : rank == null ? 'negative' : rank <= 3 ? 'positive' : 'info')

const stamp = () => (run.value?.at ?? '').replace(/[-:]/g, '').slice(0, 15)
function csv() { download(`vector_eval_${stamp()}.csv`, toCsv(run.value!.items, run.value!.steps), 'text/csv;charset=utf-8') }
function markdown() {
  const r = run.value!
  download(`vector_eval_${stamp()}.md`, toMarkdown(r.items, r, r.steps, e.limits.top_k, fmtDateTime(r.at)), 'text/markdown;charset=utf-8')
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <ErrorBox :message="e.error" mono />

    <Card title="세트" subtitle="question · doc · page · expect — CSV · JSON · XLSX" :icon="ListChecks">
      <template #actions>
        <Button size="sm" variant="ghost" @click="template"><FileDown :size="13" :stroke-width="1.75" /> 템플릿 CSV</Button>
      </template>
      <div class="flex flex-wrap items-center gap-2" @dragover.prevent @drop.prevent="onDrop">
        <input ref="fileInput" type="file" accept=".csv,.json,.xlsx" class="hidden" @change="onFile" />
        <Button size="sm" :busy="e.parsing" :disabled="e.running" @click="fileInput?.click()"><Upload :size="14" :stroke-width="1.75" /> 파일 선택</Button>
        <Button size="sm" variant="secondary" :disabled="e.running || !e.sample.length" title="시연 카드의 질문 · 문서" @click="e.useSample()">표본 세트</Button>
        <span v-if="e.items.length" class="text-xs" style="color: var(--text-muted);">{{ e.source }} · 질문 {{ e.items.length }}개<span v-if="e.skipped.length" :title="e.skipped.join('\n')"> · 제외 {{ e.skipped.length }}행</span></span>
      </div>
      <div v-if="e.items.length" class="rounded-md overflow-auto mt-3" style="border: 1px solid var(--border-default); max-height: 260px;">
        <table class="w-full text-sm" style="border-collapse: collapse;">
          <thead><tr style="color: var(--text-muted);"><th v-for="c in ['#', '질문', 'doc', 'page', 'expect']" :key="c" class="head">{{ c }}</th></tr></thead>
          <tbody>
            <tr v-for="(it, i) in e.items" :key="i" class="row">
              <td class="px-3 py-1.5 font-mono text-xs" style="color: var(--text-muted);">{{ i + 1 }}</td>
              <td class="px-3 py-1.5" style="color: var(--text-primary);">{{ it.question }}</td>
              <td class="px-3 py-1.5 font-mono text-xs max-w-[260px] truncate" style="color: var(--text-secondary);" :title="it.doc">{{ it.doc }}</td>
              <td class="px-3 py-1.5 font-mono text-xs whitespace-nowrap" style="color: var(--text-secondary);">{{ it.page || '—' }}</td>
              <td class="px-3 py-1.5 font-mono text-xs max-w-[260px] truncate" style="color: var(--text-secondary);" :title="it.expect">{{ it.expect || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <EmptyState v-else :icon="ListChecks" compact title="세트 0개" />
    </Card>

    <Card title="설정" :icon="Settings2">
      <div class="flex flex-col gap-3">
        <div class="flex flex-wrap items-center gap-2">
          <span class="label">검색 방식</span>
          <label v-for="m in MODES" :key="m" class="chip" :class="{ on: e.modes.includes(m) }">
            <input type="checkbox" :checked="e.modes.includes(m)" :disabled="e.running" @change="e.toggleMode(m)" />
            <span class="text-xs">{{ MODE_LABEL[m] }}</span>
          </label>
          <span class="label">top_k {{ e.limits.top_k }}</span>
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <label class="chip" :class="{ on: e.rewrite }"><input v-model="e.rewrite" type="checkbox" :disabled="e.running" /><span class="text-xs">질의 재작성</span></label>
          <label class="chip" :class="{ on: e.rerank }"><input v-model="e.rerank" type="checkbox" :disabled="e.running" /><span class="text-xs">재정렬</span></label>
          <label class="inline-flex items-center gap-2"><span class="label">반복 횟수</span>
            <select :value="e.repeats" :disabled="e.running || !e.llm" class="rounded-md px-2 py-1 text-xs" style="background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);" @change="e.repeatChoice = Number(($event.target as HTMLSelectElement).value)">
              <option v-for="n in e.limits.repeats" :key="n" :value="n">{{ n }}</option>
            </select>
          </label>
          <span class="text-xs" style="color: var(--text-secondary);">검색 {{ e.items.length }} × {{ e.modes.length }} × {{ e.repeats }} = <b :style="{ color: e.searches > e.limits.searches ? 'var(--accent-negative)' : 'var(--text-primary)' }">{{ fmtNum(e.searches) }}회</b><template v-if="e.llm"> · LLM 호출 {{ fmtNum(e.llmCalls) }}회</template></span>
          <Button v-if="!e.running" size="sm" :disabled="!!e.blocked" :title="e.blocked" @click="e.start()"><Play :size="14" :stroke-width="1.75" /> 측정 실행</Button>
          <Button v-else size="sm" variant="secondary" @click="e.stop()"><Square :size="14" :stroke-width="1.75" /> 중지</Button>
          <span v-if="e.blocked && e.items.length" class="text-xs" style="color: var(--accent-negative);">{{ e.blocked }}</span>
        </div>
        <template v-if="run && (e.running || run.stopped)">
          <div class="flex flex-wrap items-center gap-2 text-xs" style="color: var(--text-secondary);" role="status">
            <Badge :tone="e.running ? 'primary' : 'warm'">{{ e.running ? '진행' : '중지' }}</Badge>
            <span>검색 {{ run.steps.length }} / {{ run.total }}</span>
            <span v-if="e.running">· 경과 {{ e.elapsedSec }}초</span>
          </div>
          <div class="h-1.5 rounded-full overflow-hidden" style="background: var(--bg-surface);"><div class="h-full transition-all" :style="{ width: percent + '%', background: 'var(--accent-primary)' }" /></div>
        </template>
      </div>
    </Card>

    <Card v-if="run" title="결과" :subtitle="`${fmtDateTime(run.at)} · top_k ${e.limits.top_k} · 반복 ${run.repeats}회 · 질의 재작성 ${run.rewrite ? '켬' : '끔'} · 재정렬 ${run.rerank ? '켬' : '끔'}`" :icon="BarChart3">
      <template #actions>
        <Button size="sm" variant="ghost" :disabled="e.running || !run.steps.length" @click="csv"><Download :size="13" :stroke-width="1.75" /> CSV</Button>
        <Button size="sm" variant="ghost" :disabled="e.running || !run.steps.length" @click="markdown"><Download :size="13" :stroke-width="1.75" /> Markdown</Button>
      </template>
      <div class="flex flex-col gap-4">
        <div class="rounded-md overflow-auto" style="border: 1px solid var(--border-default);">
          <table class="w-full text-sm" style="border-collapse: collapse;">
            <thead><tr style="color: var(--text-muted);"><th v-for="c in ['검색 방식', '1위 안', '3위 안', '10위 안', 'MRR', '']" :key="c" class="head">{{ c }}</th></tr></thead>
            <tbody>
              <tr v-for="s in summaries" :key="s.mode" class="row">
                <td class="px-3 py-2 whitespace-nowrap font-medium" style="color: var(--text-primary);">{{ MODE_LABEL[s.mode] }}</td>
                <td v-for="(n, k) in [s.hit1, s.hit3, s.hit10]" :key="k" class="px-3 py-2 whitespace-nowrap font-mono text-xs" style="color: var(--text-primary);">{{ n }} / {{ s.total }}</td>
                <td class="px-3 py-2 font-mono text-xs" style="color: var(--text-primary);">{{ s.mrr == null ? '—' : s.mrr.toFixed(3) }}</td>
                <td class="px-3 py-2">
                  <span class="inline-flex gap-1.5">
                    <Badge v-if="s.errors" tone="warm">검색 오류 {{ s.errors }}</Badge>
                    <Badge v-if="s.llmFailed" tone="warm">LLM 실패 {{ s.llmFailed }}</Badge>
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="rounded-md overflow-auto" style="border: 1px solid var(--border-default);">
          <table class="w-full text-sm" style="border-collapse: collapse;">
            <thead><tr style="color: var(--text-muted);"><th class="head">#</th><th class="head">질문</th><th v-for="m in run.modes" :key="m" class="head">{{ MODE_LABEL[m] }}</th></tr></thead>
            <tbody>
              <template v-for="r in rows" :key="r.index">
                <tr class="row">
                  <td class="px-3 py-2 font-mono text-xs" style="color: var(--text-muted);">{{ r.index + 1 }}</td>
                  <td class="px-3 py-2">
                    <button type="button" class="inline-flex items-start gap-1 text-left" style="color: var(--text-primary);" :aria-expanded="!!open[r.index]" @click="open[r.index] = !open[r.index]">
                      <component :is="open[r.index] ? ChevronDown : ChevronRight" :size="14" :stroke-width="2" class="shrink-0 mt-0.5" />{{ r.item.question }}
                    </button>
                    <Badge v-if="r.error" tone="warm">문서 없음</Badge>
                  </td>
                  <td v-for="c in r.cells" :key="c.mode" class="px-3 py-2 whitespace-nowrap">
                    <span v-if="c.steps.length" class="inline-flex gap-1">
                      <Badge v-for="st in c.steps" :key="st.run" :tone="tone(st.rank, st.error)">{{ rankText(st) }}</Badge>
                    </span>
                    <span v-else class="text-xs" style="color: var(--text-muted);">—</span>
                  </td>
                </tr>
                <tr v-if="open[r.index]">
                  <td :colspan="2 + run.modes.length" class="px-3 pb-3">
                    <VectorEvalDetail :item="r.item" :index="r.index" :modes="run.modes" :steps="run.steps" :repeats="run.repeats" :error="r.error" />
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
      </div>
    </Card>
  </div>
</template>

<style scoped>
.head { text-align: left; font-size: 11px; font-weight: 600; padding: 8px 12px; white-space: nowrap; background: var(--bg-surface); position: sticky; top: 0; }
.row td { border-top: 1px solid var(--border-default); }
.label { font-size: 12px; color: var(--text-muted); }
.chip { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 9999px; border: 1px solid var(--border-default); color: var(--text-secondary); cursor: pointer; }
.chip.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--text-primary); }
</style>
