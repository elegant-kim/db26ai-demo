<script setup lang="ts">
/**
 * 진단결과 한 줄 — 판정 · 제목 · 채택 / 기각. 펼치면 근거(숫자 · 표) → 권고 → 같이 볼 참고-KMS 항목 → 기준(선마다 출처 · 어디서 온 기준 · 검증 상태,
 * 기준 버전, 참고-KMS 에서 바꾼 기준이면 표시와 메모) → 필요한 자료 → 「1.분석에서 보기」 · 「판정 기준 보기」(참고-KMS › 판정 기준의 그 규칙).
 * 판정하지 못함은 까닭과 필요한 자료를 보여 주고 채택 · 기각을 받지 않는다. 직접 추가한 것(manual)은 기준 대신 고치기 · 지우기.
 */
import { computed, ref } from 'vue'
import { BookOpen, ChevronRight, ExternalLink, Pencil, Scale, Trash2 } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import KvGrid from '@/components/demo/KvGrid.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import type { Rows } from '@/lib/normalize'
import { STATUS_TONE, VERDICT_LABEL, VERDICT_TONE, criterionLine, type Decision, type Finding, type ManualFinding } from '@/lib/perfFindings'
import { sourceText } from '@/lib/perfCriteria'

/** manual = 직접 추가한 것(그 근거 글을 보여 준다) */
const props = defineProps<{ f: Finding; decision?: Decision; manual?: ManualFinding }>()
const emit = defineEmits<{ decide: [Decision]; show: [Finding]; edit: []; remove: [] }>()
const open = ref(false)

const facts = computed(() => Object.fromEntries(props.f.facts))
const table = computed<Rows | null>(() => {
  const t = props.f.table
  if (!t) return null
  return { columns: t.columns, rows: t.rows.map((r) => Object.fromEntries(t.columns.map((c, i) => [c, r[i] ?? null]))) }
})
const c = computed(() => props.f.criterion)
const decidable = computed(() => props.f.verdict !== 'na')
/** 제목 아래 한 줄에 붙이는 기준 — 값 하나를 보는 규칙만(값 여럿을 보는 규칙은 펼쳐서 본다) */
const short = computed(() => (c.value && c.value.lines.length && c.value.lines.every((l) => !l.label) ? criterionLine(c.value) : ''))
/** 참고-KMS › 판정 기준의 이 규칙 · 참고-KMS 항목 */
const critTo = computed(() => ({ path: '/perf', query: { sub: 'kms', part: 'criteria', crit: props.f.rule } }))
const entryTo = (code: string) => ({ path: '/perf', query: { sub: 'kms', entry: code } })
</script>

<template>
  <div class="row" :class="{ rejected: decision === 'reject' }">
    <div class="flex items-start gap-2.5">
      <button type="button" class="chev shrink-0" :aria-expanded="open" :title="open ? '접기' : '근거 · 기준 · 권고 보기'" @click="open = !open">
        <ChevronRight :size="16" :style="{ transform: open ? 'rotate(90deg)' : 'none', transition: 'transform 120ms' }" />
      </button>
      <Badge class="shrink-0 mt-0.5" :tone="VERDICT_TONE[f.verdict]">{{ VERDICT_LABEL[f.verdict] }}</Badge>
      <button type="button" class="min-w-0 flex-1 text-left" @click="open = !open">
        <div class="text-sm font-medium" style="color: var(--text-primary); line-height: 1.45;">{{ f.title }}</div>
        <div class="text-xs mt-0.5" style="color: var(--text-muted);">
          {{ manual ? '직접 추가' : f.name }}<template v-if="f.verdict === 'na' && f.why"> — {{ f.why }}</template><template v-else-if="short"> · {{ short }}</template>
        </div>
      </button>
      <div v-if="decidable" class="flex items-center gap-1 shrink-0" role="group" aria-label="채택 · 기각">
        <button type="button" class="pick" :class="{ on: decision === 'adopt' }" :aria-pressed="decision === 'adopt'" @click="emit('decide', 'adopt')">채택</button>
        <button type="button" class="pick reject" :class="{ on: decision === 'reject' }" :aria-pressed="decision === 'reject'" @click="emit('decide', 'reject')">기각</button>
      </div>
    </div>

    <div v-if="open" class="body flex flex-col gap-3">
      <KvGrid v-if="f.facts.length" :data="facts" />
      <p v-if="manual?.body" class="text-sm m-0" style="color: var(--text-primary); line-height: 1.6; white-space: pre-wrap;">{{ manual.body }}</p>
      <ResultTable v-if="table" :rows="table" dense hide-footer max-height="300px" />
      <div v-if="f.advice" class="advice">
        <div class="text-xs font-semibold mb-1" style="color: var(--text-muted);">권고</div>
        <p class="text-sm m-0" style="color: var(--text-primary); line-height: 1.6; white-space: pre-wrap;">{{ f.advice }}</p>
      </div>
      <div v-if="f.kms?.length" class="flex items-center gap-1.5 flex-wrap">
        <span class="text-xs font-semibold mr-1" style="color: var(--text-muted);">같이 볼 참고-KMS</span>
        <RouterLink v-for="k in f.kms" :key="k.code" :to="entryTo(k.code)" class="kms" :title="`참고-KMS ${k.code}`"><BookOpen :size="12" />{{ k.title }}</RouterLink>
      </div>
      <div v-if="!manual && c" class="crit">
        <div class="flex items-center gap-2 flex-wrap mb-1">
          <span class="text-xs font-semibold" style="color: var(--text-muted);">기준</span>
          <Badge v-if="c.status" :tone="STATUS_TONE[c.status] ?? 'default'">{{ c.status }}</Badge>
          <Badge v-if="c.changed" tone="info" title="코드의 기본 대신 참고-KMS 의 판정 기준에 정한 선으로 판정했다">참고-KMS 에서 바꾼 기준</Badge>
          <span class="text-xs" style="color: var(--text-muted);">기준 버전 {{ c.basis }}</span>
        </div>
        <p class="text-sm m-0" style="color: var(--text-primary); line-height: 1.55;">{{ c.measure }}</p>
        <p class="text-sm m-0 mt-1 font-medium" style="color: var(--text-primary);">{{ criterionLine(c) }}</p>
        <ul class="m-0 mt-1.5 pl-4 text-xs flex flex-col gap-0.5" style="color: var(--text-secondary); line-height: 1.5;">
          <li v-for="(l, i) in c.lines" :key="i">{{ VERDICT_LABEL[l.level] }}{{ l.label ? `(${l.label})` : '' }} {{ l.op }} {{ l.value }} — {{ sourceText(l) }} <span style="color: var(--text-muted);">· {{ l.status }}</span></li>
        </ul>
        <p v-if="c.note" class="text-xs m-0 mt-1.5" style="color: var(--text-muted); line-height: 1.5;">{{ c.note }}</p>
        <p v-if="c.memo" class="text-xs m-0 mt-1.5 memo">메모 — {{ c.memo }}</p>
        <p class="text-xs m-0 mt-1.5" style="color: var(--text-muted);">필요한 자료: {{ f.needs }}</p>
      </div>
      <div class="flex items-center gap-2 flex-wrap">
        <button v-if="f.link?.screen" type="button" class="link" @click="emit('show', f)">
          <ExternalLink :size="13" />1.분석에서 보기
        </button>
        <RouterLink v-if="!manual && c" :to="critTo" class="link" title="참고-KMS › 판정 기준 — 이 규칙의 선 · 출처 · 권고를 보고 고친다"><Scale :size="13" />판정 기준 보기</RouterLink>
        <template v-if="manual">
          <button type="button" class="link" @click="emit('edit')"><Pencil :size="13" />고치기</button>
          <button type="button" class="link danger" @click="emit('remove')"><Trash2 :size="13" />지우기</button>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.row { padding: 10px 4px; border-top: 1px solid var(--border-default); }
.row:first-child { border-top: none; }
.row.rejected { opacity: 0.55; }
.chev { color: var(--text-muted); padding: 2px; margin-top: 1px; border-radius: 4px; }
.chev:hover { color: var(--text-primary); background: var(--bg-surface); }
.pick {
  font-size: 12px; padding: 3px 10px; border-radius: 999px; color: var(--text-secondary);
  border: 1px solid var(--border-default); background: transparent; transition: background-color 120ms, color 120ms;
}
.pick:hover { color: var(--text-primary); border-color: var(--border-strong); }
.pick.on { background: var(--accent-positive-soft); color: var(--accent-positive); border-color: var(--accent-positive); }
.pick.reject.on { background: var(--bg-surface); color: var(--text-primary); border-color: var(--border-strong); }
.body { margin: 10px 0 2px 30px; }
.advice { padding: 8px 12px; border-radius: 6px; background: var(--accent-info-soft); border-left: 3px solid var(--accent-info); }
.crit { padding: 8px 12px; border-radius: 6px; background: var(--bg-surface); border: 1px solid var(--border-default); }
.link { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--accent-primary); padding: 2px 4px; border-radius: 4px; }
.link:hover { background: var(--accent-primary-soft); }
.link.danger { color: var(--accent-negative); }
.kms { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; padding: 2px 8px; border-radius: 999px; color: var(--accent-primary); background: var(--accent-primary-soft); }
.kms:hover { text-decoration: underline; }
.memo { color: var(--text-secondary); line-height: 1.5; white-space: pre-wrap; }
.link.danger:hover { background: var(--accent-negative-soft); }
</style>
