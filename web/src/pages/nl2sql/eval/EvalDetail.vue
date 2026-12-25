<script setup lang="ts">
/** 질문 하나의 상세 — 프로필마다 서로 다른 생성 문장과 횟수, 첫 오답의 문장과 정답 대 답의 표본 5행. */
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import Badge from '@/components/ui/Badge.vue'
import type { Cell, Rows } from '@/lib/normalize'
import { VERDICT_LABEL, type EvalDone, type EvalSample, type cellOf } from '@/lib/nl2sqlEval'

const props = defineProps<{ truthSql: string; truthError?: string | null; cells: (ReturnType<typeof cellOf> & { profile: string })[]; done: EvalDone | null; index: number; showTruth: boolean }>()
defineEmits<{ toggleTruth: [] }>()

const wrongOf = (profile: string) => props.done?.questions.find((q) => q.index === props.index)?.by_profile[profile]?.first_wrong
// 열 이름이 겹쳐도 열이 합쳐지지 않게 뒤에 번호를 붙인다
function toRows(s: EvalSample): Rows {
  const columns = s.columns.map((c, i) => (s.columns.indexOf(c) === i ? c : `${c} (${i + 1})`))
  return { columns, rows: s.rows.map((r) => Object.fromEntries(columns.map((c, i) => [c, r[i] as Cell]))) }
}
const count = (verdicts: (keyof typeof VERDICT_LABEL)[]) => [...new Set(verdicts)].map((v) => `${VERDICT_LABEL[v]} ${verdicts.filter((x) => x === v).length}`).join(' · ')
</script>

<template>
  <div class="flex flex-col gap-3 pt-1">
    <ErrorBox v-if="truthError" :message="truthError" title="정답 SQL 오류" mono />
    <button type="button" class="self-start text-xs" style="color: var(--accent-primary);" :aria-expanded="showTruth" @click="$emit('toggleTruth')">정답 SQL</button>
    <SqlBlock v-if="showTruth || truthError" :code="truthSql" label="정답 SQL" max-height="220px" />
    <template v-if="!truthError">
      <section v-for="c in cells" :key="c.profile" class="flex flex-col gap-2">
        <div class="flex items-center gap-2"><span class="font-mono text-xs font-semibold" style="color: var(--text-primary);">{{ c.profile }}</span><Badge>생성 문장 {{ c.sqls.length }}종</Badge></div>
        <div v-for="(q, i) in c.sqls" :key="i" class="flex flex-col gap-1">
          <SqlBlock v-if="q.sql" :code="q.sql" :label="`${q.count}회 · ${count(q.verdicts)}`" max-height="200px" />
          <ErrorBox v-if="q.error" :message="q.error" :title="q.sql ? '오류' : `${q.count}회 · ${count(q.verdicts)}`" mono />
        </div>
        <div v-if="wrongOf(c.profile)?.got_sample" class="flex flex-col gap-2">
          <span class="text-xs font-medium" style="color: var(--text-secondary);">첫 오답 — {{ wrongOf(c.profile)!.run }}회차 · 표본 5행</span>
          <SqlBlock v-if="c.sqls.length > 1" :code="wrongOf(c.profile)!.sql" label="생성 문장" max-height="160px" />
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-3 items-start">
            <div class="flex flex-col gap-1 min-w-0"><span class="text-xs" style="color: var(--text-muted);">정답</span><ResultTable :rows="toRows(wrongOf(c.profile)!.truth_sample)" hide-footer dense empty-text="0건" /></div>
            <div class="flex flex-col gap-1 min-w-0"><span class="text-xs" style="color: var(--text-muted);">답</span><ResultTable :rows="toRows(wrongOf(c.profile)!.got_sample!)" hide-footer dense empty-text="0건" /></div>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>
