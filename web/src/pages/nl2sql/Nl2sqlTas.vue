<script setup lang="ts">
/** 「Trusted Answer Search」 서브탭 — 같은 질문을 TAS(등록된 SQL 검색)와 Select AI(SQL 생성)로 나란히. 프로필은 페이지 머리의 것. */
import { computed, onActivated, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Play, SearchCheck, Sparkles } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import KvGrid from '@/components/demo/KvGrid.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { useRunParam } from '@/composables/useRunParam'
import { fmtMs } from '@/lib/format'
import { VERDICT_TEXT, matchTypeText, toRows } from '@/lib/nl2sqlTas'
import { useNl2sqlStore } from '@/stores/nl2sql'
import { useNl2sqlTasStore } from '@/stores/nl2sqlTas'
import TasTargets from './tas/TasTargets.vue'

const t = useNl2sqlTasStore()
const s = useNl2sqlStore()
const route = useRoute()

onMounted(() => { void s.init(route.query.profile); void t.loadMeta() })
onActivated(() => { void t.loadMeta() })

const here = () => route.path === '/nl2sql' && route.query.sub === 'tas'
// `&q=` 는 입력줄에 — 같은 주소는 한 번
let filled = ''
watch(() => route.fullPath, (full) => {
  if (!here() || filled === full) return
  filled = full
  const q = route.query.q
  if (typeof q === 'string' && q) t.question = q
}, { immediate: true })

useRunParam('/nl2sql', () => {
  void (async () => {
    await Promise.all([s.init(route.query.profile), t.loadMeta()])
    await t.ask(s.profile)
  })()
}, () => route.query.sub === 'tas')

const ready = computed(() => !!t.meta?.ready)
const canRun = computed(() => ready.value && !t.running && !!t.question.trim() && !!s.profile)
const run = () => { if (canRun.value) void t.ask(s.profile) }
const useExample = (text: string) => { if (t.running) return; t.question = text; run() }
const groups = computed(() => {
  const out: { group: string; items: string[] }[] = []
  for (const e of t.meta?.examples ?? []) {
    let g = out.find((x) => x.group === e.group)
    if (!g) { g = { group: e.group, items: [] }; out.push(g) }
    g.items.push(e.text)
  }
  return out
})

const tasFacts = computed(() => {
  const x = t.tas
  if (!x?.top) return {}
  return {
    '대상': x.top.title,
    [x.top.match_type === 'SAMPLE_QUERY' ? '가장 가까운 등록 질문' : `일치한 ${matchTypeText(x.top.match_type)}`]: x.top.registered_question,
    '점수 (순위 융합 값)': x.top.score.toFixed(4),
    '소요 시간': `검색 ${fmtMs(x.elapsed_ms.search)} · 실행 ${fmtMs(x.elapsed_ms.run)}`,
  }
})
const aiFacts = computed(() => {
  const x = t.selectai
  if (!x) return {}
  return { '프로필': x.profile, '모델': x.model, '소요 시간': `생성 ${fmtMs(x.elapsed_ms.generate)} · 실행 ${fmtMs(x.elapsed_ms.run)}` }
})
const binds = computed(() => Object.entries(t.tas?.binds ?? {}).map(([k, v]) => `:${k} = '${v}'`).join(' · '))
</script>

<template>
  <div class="flex flex-col gap-4">
    <ErrorBox :message="t.error" mono />
    <ErrorBox v-if="t.meta && !t.meta.ready" :message="t.meta.reason" title="Trusted Answer Search를 사용할 수 없음" />

    <Card title="질문" subtitle="TAS — 등록된 SQL 검색(LLM 없음) · Select AI — SQL 생성" :icon="SearchCheck">
      <div class="flex flex-col gap-3">
        <div class="flex items-end gap-2">
          <textarea v-model="t.question" rows="2" class="input flex-1" aria-label="질문" placeholder="질문" :maxlength="t.meta?.limits.question ?? 2000"
            :disabled="!ready" @keydown.enter.meta.prevent="run" @keydown.enter.ctrl.prevent="run"></textarea>
          <Button :busy="t.running" :disabled="!canRun" title="⌘/Ctrl+Enter" @click="run"><Play :size="14" :stroke-width="2" /> 실행</Button>
        </div>
        <template v-if="ready">
          <div v-for="g in groups" :key="g.group" class="flex flex-wrap items-center gap-1.5">
            <span class="text-xs w-32 shrink-0" style="color: var(--text-muted);">{{ g.group }}</span>
            <button v-for="q in g.items" :key="q" type="button" class="chip" :disabled="t.running" @click="useExample(q)">{{ q }}</button>
          </div>
        </template>
      </div>
    </Card>

    <template v-if="t.asked">
      <div class="text-sm" style="color: var(--text-secondary);">실행한 질문 — <span style="color: var(--text-primary);">{{ t.asked }}</span></div>
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
        <Card title="Trusted Answer Search" :icon="SearchCheck" class="min-w-0">
          <LoadingBlock v-if="!t.tas && t.running" compact label="검색 중…" :since="t.startedAt" />
          <div v-else-if="t.tas" class="flex flex-col gap-3">
            <ErrorBox :message="t.tas.error" mono />
            <EmptyState v-if="!t.tas.matched && !t.tas.error" title="일치하는 대상 없음" compact />
            <template v-if="t.tas.top">
              <KvGrid :data="tasFacts" :cols="1" />
              <div v-if="t.tas.values.length" class="flex flex-wrap items-center gap-2">
                <span class="text-xs" style="color: var(--text-muted);">적용된 값</span>
                <span v-for="v in t.tas.values" :key="v.name" class="inline-flex items-center gap-1 text-sm font-mono">
                  {{ v.name }} = {{ v.value }} <Badge v-if="v.is_default && !v.in_question" tone="warm">기본값</Badge>
                </span>
              </div>
              <template v-if="t.tas.sql">
                <SqlBlock :code="t.tas.sql" label="등록된 SQL" />
                <div v-if="binds" class="text-xs font-mono" style="color: var(--text-secondary);">바인드 {{ binds }}</div>
                <ResultTable v-if="!t.tas.error" :rows="toRows(t.tas.columns, t.tas.rows)" :truncated="t.tas.truncated" empty-text="리턴 결과 0건" dense max-height="360px" />
              </template>
              <details v-if="t.tas.others.length">
                <summary class="cursor-pointer text-sm" style="color: var(--text-secondary);">다음 후보 {{ t.tas.others.length }}개</summary>
                <ol class="m-0 mt-2 pl-5 text-sm" start="2">
                  <li v-for="c in t.tas.others" :key="c.title" class="mb-1">
                    {{ c.title }} <span class="text-xs" style="color: var(--text-muted);">· {{ c.registered_question }} · 점수 {{ c.score.toFixed(4) }}</span>
                  </li>
                </ol>
              </details>
            </template>
          </div>
        </Card>

        <Card title="Select AI" :icon="Sparkles" class="min-w-0">
          <LoadingBlock v-if="!t.selectai && t.running" compact label="SQL 생성 중…" :since="t.startedAt" />
          <div v-else-if="t.selectai" class="flex flex-col gap-3">
            <KvGrid :data="aiFacts" :cols="1" />
            <ErrorBox :message="t.selectai.error" mono />
            <SqlBlock v-if="t.selectai.sql" :code="t.selectai.sql" label="생성된 SQL" />
            <ResultTable v-if="!t.selectai.error" :rows="toRows(t.selectai.columns, t.selectai.rows)" :truncated="t.selectai.truncated" empty-text="리턴 결과 0건" dense max-height="360px" />
          </div>
        </Card>
      </div>

      <div v-if="t.verdict" class="px-3 py-2 rounded-md text-sm font-medium" :style="{ background: `var(--accent-${VERDICT_TEXT[t.verdict].tone}-soft)`, borderLeft: `3px solid var(--accent-${VERDICT_TEXT[t.verdict].tone})`, color: 'var(--text-primary)' }">
        {{ VERDICT_TEXT[t.verdict].label }}
      </div>
    </template>

    <TasTargets v-if="ready && t.meta" :meta="t.meta" />
  </div>
</template>

<style scoped>
.input { border-radius: 6px; padding: 8px 10px; font-size: 0.875rem; resize: vertical; background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary); }
.chip { font-size: 0.75rem; padding: 4px 10px; border-radius: 999px; background: var(--bg-surface); border: 1px solid var(--border-default); color: var(--text-secondary); text-align: left; }
.chip:hover:not(:disabled) { background: var(--bg-hover); color: var(--text-primary); }
.chip:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
