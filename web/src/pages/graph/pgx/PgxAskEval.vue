<script setup lang="ts">
/**
 * 「질문」 의 정확도 측정 — 세트 → 설정(안내문 · 반복) → 실행 → 결과. 정본 app/pgx_eval.py.
 * 표본 질문과 정답 문장은 서버의 세트 정의에서 온다. 질문별 상세는 NL2SQL 측정의 것(EvalDetail)을 쓴다. 결과는 브라우저에만 남는다.
 */
import { computed, ref, watch } from 'vue'
import { Upload, FileDown, Play, Square, Download, ChevronDown, ChevronRight, ListChecks, Settings2, BarChart3 } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Stat from '@/components/ui/Stat.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import Segmented from '@/components/demo/Segmented.vue'
import EvalDetail from '@/pages/nl2sql/eval/EvalDetail.vue'
import { fmtDateTime, fmtMs, fmtNum } from '@/lib/format'
import { TEMPLATE_URL } from '@/lib/fewshot'
import { VERDICT_COLOR, VERDICT_LABEL, cellOf, download, profileSummary, type EvalDone, type Verdict } from '@/lib/nl2sqlEval'
import { HINT_OPTIONS, HINT_SETTINGS, SETTING_LABEL, toCsv, toMarkdown, type HintMode } from '@/lib/pgxEval'
import { usePgxStore } from '@/stores/pgx'
import { usePgxEvalStore } from '@/stores/pgxEval'

const props = defineProps<{ setId: string }>()
const e = usePgxEvalStore()
const px = usePgxStore()
const st = computed(() => e.of(props.setId))
const fileInput = ref<HTMLInputElement | null>(null)
const open = ref<Record<number, boolean>>({})
const showSql = ref<Record<number, boolean>>({})

// 처음 열 때, 그리고 예제 · 질문용 프로필이 바뀐 뒤에 다시 읽는다
watch(() => [props.setId, px.rev[props.setId], px.askOf(props.setId).meta?.ready] as const, () => { void e.loadMeta(props.setId) }, { immediate: true })

function onFile(ev: Event) { const f = (ev.target as HTMLInputElement).files?.[0]; if (f) void e.load(props.setId, f); (ev.target as HTMLInputElement).value = '' }
function onDrop(ev: DragEvent) { const f = ev.dataTransfer?.files?.[0]; if (f && !st.value.running) void e.load(props.setId, f) }

const run = computed(() => st.value.run)
const settings = computed(() => (run.value ? HINT_SETTINGS[run.value.hints] : []))
const model = computed(() => run.value?.done?.profiles.find((p) => p.model)?.model ?? '')
const summaries = computed(() => settings.value.map((k) => ({ key: k, label: SETTING_LABEL[k], ...profileSummary(run.value!.steps, k) })))
const rows = computed(() => (run.value?.items ?? []).map((it, i) => {
  const truth = run.value!.truth.find((t) => t.index === i)
  return { index: i, question: it.question, sql: it.sql, truth, cells: settings.value.map((k) => ({ key: k, ...cellOf(run.value!.steps, i, k) })) }
}))
// 상세 부품은 이름으로 칸을 짝짓는다 — 설정 키(plain · hint)를 화면의 이름으로 바꿔 넘긴다
const detailDone = computed<EvalDone | null>(() => {
  const d = run.value?.done
  return d ? { ...d, questions: d.questions.map((q) => ({ index: q.index, by_profile: Object.fromEntries(Object.entries(q.by_profile).map(([k, v]) => [SETTING_LABEL[k] ?? k, v])) })) } : null
})
const detailCells = (cells: (ReturnType<typeof cellOf> & { key: string })[]) => cells.map((c) => ({ ...c, profile: SETTING_LABEL[c.key] ?? c.key }))
const percent = computed(() => (run.value?.total ? Math.round((run.value.steps.length / run.value.total) * 100) : 0))
const verdicts = Object.keys(VERDICT_LABEL) as Verdict[]

const stamp = () => (run.value?.at ?? '').replace(/[-:]/g, '').slice(0, 15)
function csv() { download(`pgq_eval_${props.setId}_${stamp()}.csv`, toCsv(run.value!.items, run.value!.steps), 'text/csv;charset=utf-8') }
function markdown() {
  const r = run.value!
  download(`pgq_eval_${props.setId}_${stamp()}.md`, toMarkdown({ set: px.setOf(props.setId)?.label ?? props.setId, model: model.value, items: r.items,
    settings: settings.value, steps: r.steps, truth: r.truth, repeats: r.repeats, at: fmtDateTime(r.at) }), 'text/markdown;charset=utf-8')
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <ErrorBox :message="st.error" mono />

    <Card title="세트" subtitle="질문 · 정답 문장(SQL/PGQ 또는 SQL) — CSV · JSON · XLSX" :icon="ListChecks">
      <template #actions>
        <a :href="TEMPLATE_URL" class="inline-flex items-center gap-1 text-xs" style="color: var(--accent-primary);"><FileDown :size="13" :stroke-width="1.75" /> 템플릿 CSV</a>
      </template>
      <div class="flex flex-wrap items-center gap-2" @dragover.prevent @drop.prevent="onDrop">
        <input ref="fileInput" type="file" accept=".csv,.json,.xlsx" class="hidden" @change="onFile" />
        <Button size="sm" :busy="st.parsing" :disabled="st.running" @click="fileInput?.click()"><Upload :size="14" :stroke-width="1.75" /> 파일 선택</Button>
        <Button size="sm" variant="secondary" :disabled="st.running || !st.meta?.sample.length" @click="e.useSample(setId)">표본 세트</Button>
        <span v-if="st.items.length" class="text-xs" style="color: var(--text-muted);">{{ st.source }} · 질문 {{ st.items.length }}개<template v-if="st.skipped"> · 제외 {{ st.skipped }}행</template></span>
      </div>
      <div v-if="st.items.length" class="rounded-md overflow-auto mt-3" style="border: 1px solid var(--border-default); max-height: 260px;">
        <table class="w-full text-sm" style="border-collapse: collapse;">
          <thead><tr style="color: var(--text-muted);"><th v-for="c in ['#', '질문', '정답 문장']" :key="c" class="head">{{ c }}</th></tr></thead>
          <tbody>
            <tr v-for="(it, i) in st.items" :key="i" class="row">
              <td class="px-3 py-1.5 font-mono text-xs" style="color: var(--text-muted);">{{ i + 1 }}</td>
              <td class="px-3 py-1.5" style="color: var(--text-primary);">{{ it.question }}</td>
              <td class="px-3 py-1.5 font-mono text-xs max-w-[480px] truncate" style="color: var(--text-secondary);" :title="it.sql">{{ it.sql }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <EmptyState v-else :icon="ListChecks" compact title="세트 0개" />
    </Card>

    <Card title="설정" :icon="Settings2">
      <div class="flex flex-col gap-3">
        <div class="flex flex-wrap items-center gap-3">
          <span class="label">안내문</span>
          <Segmented size="sm" :options="HINT_OPTIONS" :model-value="st.hints" @update:model-value="(v: string) => { if (!st.running) st.hints = v as HintMode }" />
          <label class="inline-flex items-center gap-2"><span class="label">반복 횟수</span>
            <select v-model.number="st.repeats" :disabled="st.running" class="rounded-md px-2 py-1 text-xs" style="background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);">
              <option v-for="n in st.meta?.limits.repeats ?? 5" :key="n" :value="n">{{ n }}</option>
            </select>
          </label>
          <span v-if="st.meta" class="text-xs" style="color: var(--text-muted);">프로필 <span class="font-mono">{{ st.meta.profile }}</span></span>
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <span class="text-xs" style="color: var(--text-secondary);">예상 호출 {{ st.items.length }} × {{ st.repeats }} × {{ HINT_SETTINGS[st.hints].length }} = <b style="color: var(--text-primary);">{{ fmtNum(e.calls(st)) }}회</b> · 생성 실패 시 1회 재호출</span>
          <Button v-if="!st.running" size="sm" :disabled="!!e.blocked(st)" :title="e.blocked(st)" @click="e.start(setId)"><Play :size="14" :stroke-width="1.75" /> 측정 실행</Button>
          <Button v-else size="sm" variant="secondary" @click="e.stop(setId)"><Square :size="14" :stroke-width="1.75" /> 중지</Button>
          <span v-if="e.blocked(st) && st.items.length" class="text-xs" style="color: var(--accent-negative);">{{ e.blocked(st) }}</span>
        </div>
        <template v-if="run && (st.running || run.stopped)">
          <div class="flex flex-wrap items-center gap-2 text-xs" style="color: var(--text-secondary);" role="status">
            <Badge :tone="st.running ? 'primary' : 'warm'">{{ st.running ? '진행' : '중지' }}</Badge>
            <span>회차 {{ run.steps.length }} / {{ run.total }}</span>
            <span v-if="st.running">· 경과 {{ st.elapsedSec }}초</span>
          </div>
          <div class="h-1.5 rounded-full overflow-hidden" style="background: var(--bg-surface);"><div class="h-full transition-all" :style="{ width: percent + '%', background: 'var(--accent-primary)' }" /></div>
        </template>
      </div>
    </Card>

    <Card v-if="run" title="결과" :subtitle="`${fmtDateTime(run.at)} · 반복 ${run.repeats}회${model ? ` · ${model}` : ''}`" :icon="BarChart3">
      <template #actions>
        <Button size="sm" variant="ghost" :disabled="st.running || !run.steps.length" @click="csv"><Download :size="13" :stroke-width="1.75" /> CSV</Button>
        <Button size="sm" variant="ghost" :disabled="st.running || !run.steps.length" @click="markdown"><Download :size="13" :stroke-width="1.75" /> Markdown</Button>
      </template>
      <div class="flex flex-col gap-4">
        <div class="grid gap-3 grid-cols-1" :class="summaries.length > 1 ? 'lg:grid-cols-2' : ''">
          <div v-for="p in summaries" :key="p.key" class="rounded-md p-3 flex flex-col gap-2" style="border: 1px solid var(--border-default);">
            <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ p.label }}</span>
            <div class="flex flex-wrap gap-5">
              <Stat label="정답률" :value="p.rate == null ? '—' : `${p.rate}%`" />
              <Stat label="정답 / 전체" :value="`${p.correct} / ${p.total}`" />
              <Stat label="생성 시간 가운데값" :value="p.genMedian == null ? '—' : fmtMs(p.genMedian)" />
            </div>
            <div class="h-2 rounded-full overflow-hidden" style="background: var(--bg-surface);"><div class="h-full" :style="{ width: (p.rate ?? 0) + '%', background: 'var(--accent-positive)' }" /></div>
            <div class="flex flex-wrap gap-1.5">
              <Badge v-if="p.subset" tone="info">열 초과 정답 {{ p.subset }}</Badge>
              <Badge :tone="p.mismatch ? 'negative' : 'default'">오답 {{ p.mismatch }}</Badge>
              <Badge :tone="p.execError ? 'warm' : 'default'">실행 오류 {{ p.execError }}</Badge>
              <Badge>생성 실패 {{ p.genError }}</Badge>
              <Badge v-if="p.truncated">비교 불가 {{ p.truncated }}</Badge>
            </div>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-3 text-[11px]" style="color: var(--text-muted);">
          <span v-for="v in verdicts" :key="v" class="inline-flex items-center gap-1"><i class="dot" :style="{ background: VERDICT_COLOR[v] }" />{{ VERDICT_LABEL[v] }}</span>
          <span v-if="run.done">LLM 호출 {{ run.done.llm_calls }}회 · 재호출 {{ run.done.retried }}회차</span>
        </div>

        <div class="rounded-md overflow-auto" style="border: 1px solid var(--border-default);">
          <table class="w-full text-sm" style="border-collapse: collapse;">
            <thead><tr style="color: var(--text-muted);"><th class="head">#</th><th class="head">질문</th><th class="head">정답 행 수</th><th v-for="k in settings" :key="k" class="head">{{ SETTING_LABEL[k] }}</th></tr></thead>
            <tbody>
              <template v-for="r in rows" :key="r.index">
                <tr class="row">
                  <td class="px-3 py-2 font-mono text-xs" style="color: var(--text-muted);">{{ r.index + 1 }}</td>
                  <td class="px-3 py-2">
                    <button type="button" class="inline-flex items-start gap-1 text-left" style="color: var(--text-primary);" :aria-expanded="!!open[r.index]" @click="open[r.index] = !open[r.index]">
                      <component :is="open[r.index] ? ChevronDown : ChevronRight" :size="14" :stroke-width="2" class="shrink-0 mt-0.5" />{{ r.question }}
                    </button>
                  </td>
                  <td class="px-3 py-2 text-xs whitespace-nowrap" style="color: var(--text-secondary);"><Badge v-if="r.truth?.error" tone="negative">정답 문장 오류</Badge><template v-else>{{ r.truth?.rows == null ? '—' : fmtNum(r.truth.rows) }}</template></td>
                  <td v-for="c in r.cells" :key="c.key" class="px-3 py-2 whitespace-nowrap">
                    <span v-if="c.steps.length" class="inline-flex items-center gap-2">
                      <b class="font-mono text-xs" style="color: var(--text-primary);">{{ c.correct }}/{{ c.steps.length }}</b>
                      <span class="inline-flex gap-1"><i v-for="s in c.steps" :key="s.run" class="dot" :style="{ background: VERDICT_COLOR[s.verdict] }" :title="`${s.run}회차 ${VERDICT_LABEL[s.verdict]}`" role="img" :aria-label="`${s.run}회차 ${VERDICT_LABEL[s.verdict]}`" /></span>
                    </span>
                    <span v-else class="text-xs" style="color: var(--text-muted);">—</span>
                  </td>
                </tr>
                <tr v-if="open[r.index]">
                  <td :colspan="3 + settings.length" class="px-3 pb-3">
                    <EvalDetail :truth-sql="r.sql" :truth-error="r.truth?.error" :cells="detailCells(r.cells)" :done="detailDone" :index="r.index" :show-truth="!!showSql[r.index]" @toggle-truth="showSql[r.index] = !showSql[r.index]" />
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
.dot { display: inline-block; width: 9px; height: 9px; border-radius: 9999px; }
</style>
