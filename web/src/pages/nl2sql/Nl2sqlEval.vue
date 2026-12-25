<script setup lang="ts">
/** 「정확도 측정」 서브탭 — 세트 → 설정 → 실행 → 결과. 결과는 브라우저에만 남는다. */
import { computed, onActivated, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Upload, FileDown, Play, Square, Download, ChevronDown, ChevronRight, ListChecks, Settings2, BarChart3 } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Stat from '@/components/ui/Stat.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtDateTime, fmtMs, fmtNum } from '@/lib/format'
import { TEMPLATE_URL } from '@/lib/fewshot'
import { VERDICT_COLOR, VERDICT_LABEL, cellOf, download, profileSummary, settingText, toCsv, toMarkdown, type Verdict } from '@/lib/nl2sqlEval'
import { useNl2sqlEvalStore } from '@/stores/nl2sqlEval'
import { useNl2sqlStore } from '@/stores/nl2sql'
import EvalDetail from './eval/EvalDetail.vue'

const e = useNl2sqlEvalStore()
const s = useNl2sqlStore()
const route = useRoute()
const fileInput = ref<HTMLInputElement | null>(null)
const open = ref<Record<number, boolean>>({})
const showSql = ref<Record<number, boolean>>({})

onMounted(() => { void s.init(route.query.profile); void e.loadMeta() })
onActivated(() => { void e.loadMeta() })
// 고른 프로필이 없으면 페이지 머리의 프로필
watch(() => s.profile, (p) => { if (p && !e.profiles.length && !e.running) e.profiles = [p] }, { immediate: true })

function onFile(ev: Event) { const f = (ev.target as HTMLInputElement).files?.[0]; if (f) void e.load(f); (ev.target as HTMLInputElement).value = '' }
function onDrop(ev: DragEvent) { const f = ev.dataTransfer?.files?.[0]; if (f && !e.running) void e.load(f) }
// 측정용 프로필의 차례 — 이름의 끝 낱말
const STAGES = ['BASE', 'ANNO', 'FEW', 'SEM', 'CASE', 'NOCONS', 'AUTO']
const stage = (name: string) => { const k = STAGES.indexOf(name.split('_').pop() ?? ''); return k < 0 ? STAGES.length : k }
// 측정용(EVAL_*)은 모델마다 한 줄씩 위에. 설정을 읽지 못하면 머리의 프로필 목록을 이름만 보인다
const groups = computed(() => {
  const all = e.options ?? s.profileOptions.map((o) => ({ name: o.value, model: '', annotations: false, comments: false, fewshot: null, eval: false }))
  const measured = all.filter((p) => p.eval).sort((a, b) => stage(a.name) - stage(b.name) || a.name.localeCompare(b.name))
  const byModel = [...new Set(measured.map((p) => p.model))].sort((a, b) => b.localeCompare(a))
    .map((model) => ({ label: `측정용 · ${model || '—'}`, rows: measured.filter((p) => p.model === model) }))
  return [...byModel, { label: '그 외', rows: all.filter((p) => !p.eval) }].filter((g) => g.rows.length)
})

const run = computed(() => e.run)
const settingOf = (name: string) => run.value?.settings?.find((p) => p.name === name)
const models = computed(() => (run.value?.profiles ?? []).map((name) => ({ name, setting: settingOf(name), model: run.value?.done?.profiles.find((p) => p.name === name)?.model || settingOf(name)?.model || '' })))
const summaries = computed(() => models.value.map((p) => ({ ...p, ...profileSummary(run.value!.steps, p.name) })))
const rows = computed(() => (run.value?.items ?? []).map((it, i) => {
  const truth = run.value!.truth.find((t) => t.index === i)
  return { index: i, question: it.question, sql: it.sql, truth, cells: run.value!.profiles.map((p) => ({ profile: p, ...cellOf(run.value!.steps, i, p) })) }
}))
const percent = computed(() => (run.value?.total ? Math.round((run.value.steps.length / run.value.total) * 100) : 0))
const verdicts = Object.keys(VERDICT_LABEL) as Verdict[]

const stamp = () => (run.value?.at ?? '').replace(/[-:]/g, '').slice(0, 15)
function csv() { download(`nl2sql_eval_${stamp()}.csv`, toCsv(run.value!.items, run.value!.steps, run.value!.settings), 'text/csv;charset=utf-8') }
function markdown() {
  const r = run.value!
  download(`nl2sql_eval_${stamp()}.md`, toMarkdown(r.items, models.value, r.steps, r.truth, r.repeats, fmtDateTime(r.at)), 'text/markdown;charset=utf-8')
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <ErrorBox :message="e.error" mono />

    <Card title="세트" subtitle="질문 · 정답 SQL — CSV · JSON · XLSX" :icon="ListChecks">
      <template #actions>
        <a :href="TEMPLATE_URL" class="inline-flex items-center gap-1 text-xs" style="color: var(--accent-primary);"><FileDown :size="13" :stroke-width="1.75" /> 템플릿 CSV</a>
      </template>
      <div class="flex flex-wrap items-center gap-2" @dragover.prevent @drop.prevent="onDrop">
        <input ref="fileInput" type="file" accept=".csv,.json,.xlsx" class="hidden" @change="onFile" />
        <Button size="sm" :busy="e.parsing" :disabled="e.running" @click="fileInput?.click()"><Upload :size="14" :stroke-width="1.75" /> 파일 선택</Button>
        <Button size="sm" variant="secondary" :disabled="e.running || !e.sample.length" @click="e.useSample()">표본 세트</Button>
        <span v-if="e.items.length" class="text-xs" style="color: var(--text-muted);">{{ e.source }} · 질문 {{ e.items.length }}개<template v-if="e.skipped"> · 제외 {{ e.skipped }}행</template></span>
      </div>
      <div v-if="e.items.length" class="rounded-md overflow-auto mt-3" style="border: 1px solid var(--border-default); max-height: 260px;">
        <table class="w-full text-sm" style="border-collapse: collapse;">
          <thead><tr style="color: var(--text-muted);"><th v-for="c in ['#', '질문', '정답 SQL']" :key="c" class="head">{{ c }}</th></tr></thead>
          <tbody>
            <tr v-for="(it, i) in e.items" :key="i" class="row">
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
        <div class="flex flex-col gap-2">
          <span class="label">프로필 {{ e.profiles.length }} / {{ e.limits.profiles }}</span>
          <div v-for="g in groups" :key="g.label" class="flex flex-col gap-1.5">
            <span class="label">{{ g.label }}</span>
            <div class="grid grid-cols-1 lg:grid-cols-3 gap-1.5">
              <label v-for="p in g.rows" :key="p.name" class="chip" :class="{ on: e.profiles.includes(p.name) }">
                <input type="checkbox" :checked="e.profiles.includes(p.name)" :disabled="e.running || (!e.profiles.includes(p.name) && e.profiles.length >= e.limits.profiles)" @change="e.toggleProfile(p.name)" />
                <span class="flex flex-col min-w-0">
                  <span class="font-mono text-xs break-all">{{ p.name }}</span>
                  <span v-if="e.options" class="text-[11px]" style="color: var(--text-muted);">{{ settingText(p) }}</span>
                </span>
              </label>
            </div>
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <label class="inline-flex items-center gap-2"><span class="label">반복 횟수</span>
            <select v-model.number="e.repeats" :disabled="e.running" class="rounded-md px-2 py-1 text-xs" style="background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);">
              <option v-for="n in e.limits.repeats" :key="n" :value="n">{{ n }}</option>
            </select>
          </label>
          <span class="text-xs" style="color: var(--text-secondary);">예상 호출 {{ e.items.length }} × {{ e.repeats }} × {{ e.profiles.length }} = <b :style="{ color: e.calls > e.limits.calls ? 'var(--accent-negative)' : 'var(--text-primary)' }">{{ fmtNum(e.calls) }}회</b></span>
          <Button v-if="!e.running" size="sm" :disabled="!!e.blocked" :title="e.blocked" @click="e.start()"><Play :size="14" :stroke-width="1.75" /> 측정 실행</Button>
          <Button v-else size="sm" variant="secondary" @click="e.stop()"><Square :size="14" :stroke-width="1.75" /> 중지</Button>
          <span v-if="e.blocked && e.items.length" class="text-xs" style="color: var(--accent-negative);">{{ e.blocked }}</span>
        </div>
        <template v-if="run && (e.running || run.stopped)">
          <div class="flex flex-wrap items-center gap-2 text-xs" style="color: var(--text-secondary);" role="status">
            <Badge :tone="e.running ? 'primary' : 'warm'">{{ e.running ? '진행' : '중지' }}</Badge>
            <span>회차 {{ run.steps.length }} / {{ run.total }}</span>
            <span v-if="e.running">· 경과 {{ e.elapsedSec }}초</span>
          </div>
          <div class="h-1.5 rounded-full overflow-hidden" style="background: var(--bg-surface);"><div class="h-full transition-all" :style="{ width: percent + '%', background: 'var(--accent-primary)' }" /></div>
        </template>
      </div>
    </Card>

    <Card v-if="run" title="결과" :subtitle="`${fmtDateTime(run.at)} · 반복 ${run.repeats}회`" :icon="BarChart3">
      <template #actions>
        <Button size="sm" variant="ghost" :disabled="e.running || !run.steps.length" @click="csv"><Download :size="13" :stroke-width="1.75" /> CSV</Button>
        <Button size="sm" variant="ghost" :disabled="e.running || !run.steps.length" @click="markdown"><Download :size="13" :stroke-width="1.75" /> Markdown</Button>
      </template>
      <div class="flex flex-col gap-4">
        <div class="grid gap-3 grid-cols-1" :class="summaries.length > 1 ? (summaries.length > 2 ? 'lg:grid-cols-3' : 'lg:grid-cols-2') : ''">
          <div v-for="p in summaries" :key="p.name" class="rounded-md p-3 flex flex-col gap-2" style="border: 1px solid var(--border-default);">
            <div class="flex flex-wrap items-baseline gap-2"><span class="font-mono text-sm font-semibold" style="color: var(--text-primary);">{{ p.name }}</span><span v-if="p.setting || p.model" class="text-[11px]" style="color: var(--text-muted);">{{ p.setting ? settingText({ ...p.setting, model: p.model }) : p.model }}</span></div>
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
        </div>

        <div class="rounded-md overflow-auto" style="border: 1px solid var(--border-default);">
          <table class="w-full text-sm" style="border-collapse: collapse;">
            <thead><tr style="color: var(--text-muted);"><th class="head">#</th><th class="head">질문</th><th class="head">정답 행 수</th><th v-for="p in run.profiles" :key="p" class="head font-mono">{{ p }}</th></tr></thead>
            <tbody>
              <template v-for="r in rows" :key="r.index">
                <tr class="row">
                  <td class="px-3 py-2 font-mono text-xs" style="color: var(--text-muted);">{{ r.index + 1 }}</td>
                  <td class="px-3 py-2">
                    <button type="button" class="inline-flex items-start gap-1 text-left" style="color: var(--text-primary);" :aria-expanded="!!open[r.index]" @click="open[r.index] = !open[r.index]">
                      <component :is="open[r.index] ? ChevronDown : ChevronRight" :size="14" :stroke-width="2" class="shrink-0 mt-0.5" />{{ r.question }}
                    </button>
                  </td>
                  <td class="px-3 py-2 text-xs whitespace-nowrap" style="color: var(--text-secondary);"><Badge v-if="r.truth?.error" tone="negative">정답 SQL 오류</Badge><template v-else>{{ r.truth?.rows == null ? '—' : fmtNum(r.truth.rows) }}</template></td>
                  <td v-for="c in r.cells" :key="c.profile" class="px-3 py-2 whitespace-nowrap">
                    <span v-if="c.steps.length" class="inline-flex items-center gap-2">
                      <b class="font-mono text-xs" style="color: var(--text-primary);">{{ c.correct }}/{{ c.steps.length }}</b>
                      <span class="inline-flex gap-1"><i v-for="st in c.steps" :key="st.run" class="dot" :style="{ background: VERDICT_COLOR[st.verdict] }" :title="`${st.run}회차 ${VERDICT_LABEL[st.verdict]}`" role="img" :aria-label="`${st.run}회차 ${VERDICT_LABEL[st.verdict]}`" /></span>
                    </span>
                    <span v-else class="text-xs" style="color: var(--text-muted);">—</span>
                  </td>
                </tr>
                <tr v-if="open[r.index]">
                  <td :colspan="3 + run.profiles.length" class="px-3 pb-3">
                    <EvalDetail :truth-sql="r.sql" :truth-error="r.truth?.error" :cells="r.cells" :done="run.done" :index="r.index" :show-truth="!!showSql[r.index]" @toggle-truth="showSql[r.index] = !showSql[r.index]" />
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
.chip { display: flex; align-items: center; gap: 8px; padding: 5px 10px; border-radius: 8px; border: 1px solid var(--border-default); color: var(--text-secondary); cursor: pointer; }
.chip.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--text-primary); }
</style>
