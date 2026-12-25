<script setup lang="ts">
/** 방식 하나의 답 — LLM 이 작성했거나(자연어 · 벡터) 쿼리 결과로 구성한 것(온톨로지). 개정 조항이 여럿이면 조항마다 나눠 보인다. 실행 중에는 첫 판정이 끝난 것부터 보인다. */
import { computed, ref } from 'vue'
import { AlertTriangle, MessageSquareText } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import { fmtDateTime, fmtMs } from '@/lib/format'
import type { Answer, MethodId, Pick } from '@/lib/docimpact'
import type { DocImpactStore, MethodRun } from '@/stores/docimpact'
import PickRow from './PickRow.vue'

const props = defineProps<{ store: DocImpactStore; method: MethodId; run: MethodRun }>()
const emit = defineEmits<{ open: [node: string] }>()
const r = computed(() => props.run.result)
type Shown = globalThis.Pick<Answer, 'card' | 'card_name' | 'card_title' | 'text' | 'picks' | 'near' | 'error'>
const early = computed<Shown[]>(() => Object.entries(props.run.steps).flatMap(([card, steps]) => {
  const s = steps.find((x) => x.key === 'pick' && x.status !== 'running' && x.picks)
  if (!s) return []
  const c = props.store.cardOf(card)
  const picks = s.picks!.map((p): Pick => ({ ...p, doc: '', doc_title: '', action_label: '', draft: '', similarity: null, via: '', via_name: '', path: [], rank: 0 }))
  return [{ card, card_name: c?.name ?? '', card_title: c?.title ?? '', text: s.text ?? '', picks, near: [], error: '' }]
}))
/** Select AI 는 질문 하나로 묻고 답도 하나다 — 개정 조항마다 나눠 온 것을 합쳐 보인다 */
const answers = computed<Shown[]>(() => {
  const all = r.value?.answers ?? early.value
  if (props.method !== 'nlp' || all.length < 2 || r.value?.asked) return all
  const picks = new Map<string, Pick>()
  for (const p of all.flatMap((a) => a.picks)) if (!picks.has(p.node) || (p.action === 'fix' && picks.get(p.node)!.action !== 'fix')) picks.set(p.node, p)
  return [{ ...all[0], picks: [...picks.values()] }]
})
const of = (a: Shown, action: 'fix' | 'check') => a.picks.filter((p) => p.action === action)
const LIMIT = 6            // 두 건까지 넘치는 것은 접지 않는다
const long = (list: unknown[]) => list.length > LIMIT + 2
const opened = ref<Record<string, boolean>>({})
const shown = <T,>(list: T[], key: string) => (opened.value[key] || !long(list) ? list : list.slice(0, LIMIT))
</script>

<template>
  <Card title="답변" :icon="MessageSquareText" class="answer-card">
    <template #actions>
      <template v-if="r">
        <Badge v-if="run.saved">저장된 결과 {{ fmtDateTime(run.saved) }}</Badge>
        <Badge v-if="store.outdated(method)" tone="warm">그래프 변경됨</Badge>
        <Badge :tone="method === 'ontology' ? 'info' : 'warm'">{{ method === 'ontology' ? '쿼리 결과' : 'LLM 작성' }}</Badge>
        <Badge v-if="r.calls" tone="default">LLM 호출 {{ r.calls }}회</Badge>
        <Badge tone="code">{{ fmtMs(r.elapsed_ms) }}</Badge>
      </template>
    </template>

    <div v-if="run.error" class="err"><AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" />{{ run.error }}</div>
    <p v-else-if="!r && run.status !== 'running'" class="m-0 py-6 text-center text-sm" style="color: var(--text-muted);">미실행</p>

    <template v-if="r">
      <p v-if="r.text" class="text">{{ r.text }}</p>
      <div v-if="r.table?.rows.length" class="tbl">
        <table>
          <thead><tr><th v-for="c in r.table.columns" :key="c">{{ c }}</th></tr></thead>
          <tbody>
            <tr v-for="(row, i) in r.table.rows" :key="i">
              <td v-for="(c, j) in row" :key="j" :class="{ nw: c.t.length <= 8 }"><button v-if="c.n" type="button" class="ref" @click="emit('open', c.n)">{{ c.t }}</button><template v-else>{{ c.t }}</template></td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>

    <template v-if="answers.length">
      <section v-for="a in answers" :key="a.card" class="one">
        <h4 v-if="answers.length > 1" class="card-name">{{ a.card_name }}<span>{{ a.card_title }}</span></h4>
        <p v-if="a.text" class="text">{{ a.text }}</p>
        <div v-if="a.error" class="err"><AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" />{{ a.error }}</div>
        <template v-for="[action, label] in ([['fix', '개정 대상'], ['check', '연동 확인']] as const)" :key="action">
          <template v-if="of(a, action).length">
            <h5>{{ label }} <b>{{ of(a, action).length }}</b></h5>
            <ul><PickRow v-for="p in shown(of(a, action), a.card + action)" :key="p.node" :pick="p" :method="method" :dense="action === 'check'" @open="(n: string) => emit('open', n)" /></ul>
            <button v-if="long(of(a, action)) && !opened[a.card + action]" type="button" class="more" @click="opened[a.card + action] = true">{{ of(a, action).length - LIMIT }}건 더 보기</button>
          </template>
        </template>
        <template v-if="a.near.length">
          <h5>검토 후보 <b>{{ a.near.length }}</b><span>벡터 검색 선정, 그래프 관계 없음</span></h5>
          <ul><PickRow v-for="p in a.near" :key="p.node" :pick="p" method="vector" dense @open="(n: string) => emit('open', n)" /></ul>
        </template>
        <p v-if="!a.picks.length && !a.error" class="m-0 py-3 text-sm" style="color: var(--text-muted);">선정된 내규 조항 없음</p>
      </section>
    </template>
    <div v-if="run.status === 'running'" class="wait"><span></span><span></span><span></span></div>
  </Card>
</template>

<style scoped>
/* 좁은 폭에서는 머리의 표시가 다음 줄로 */
.answer-card :deep(> header) { flex-wrap: wrap; }
.answer-card :deep(> header > div:last-child) { flex-shrink: 1; flex-wrap: wrap; }
.text { margin: 0 0 12px; font-size: 14.5px; line-height: 1.7; color: var(--text-primary); white-space: pre-wrap; }
.one + .one { margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--border-default); }
.card-name { margin: 0 0 8px; font-size: 14px; font-weight: 600; color: var(--text-primary); }
.card-name span { margin-left: 6px; font-weight: 400; color: var(--text-muted); }
h5 { margin: 14px 0 8px; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); }
h5 b { margin-left: 2px; color: var(--text-primary); font-variant-numeric: tabular-nums; }
h5 span { margin-left: 8px; font-weight: 400; color: var(--text-muted); }
ul { margin: 0; padding: 0; list-style: none; }
.more { margin-top: 8px; padding: 3px 0; border: none; background: transparent; color: var(--accent-primary); font-size: 12.5px; }
.err { display: flex; gap: 8px; margin-bottom: 12px; padding: 10px 12px; border-left: 3px solid var(--accent-negative); border-radius: var(--radius-control); background: var(--accent-negative-soft); color: var(--text-primary); font-size: 13px; overflow-wrap: anywhere; }
.tbl { overflow-x: auto; margin-bottom: 4px; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { padding: 6px 10px; text-align: left; font-size: 12px; font-weight: 600; color: var(--text-secondary); background: var(--bg-surface); border-bottom: 1px solid var(--border-default); white-space: nowrap; }
td { padding: 6px 10px; border-bottom: 1px solid var(--border-default); color: var(--text-primary); vertical-align: top; }
tr:last-child td { border-bottom: none; }
.nw { white-space: nowrap; }
.ref { padding: 0; border: none; background: transparent; color: inherit; text-align: left; }
.ref:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.wait { display: flex; flex-direction: column; gap: 10px; padding: 6px 0 12px; }
.wait span { height: 13px; border-radius: 4px; background: var(--bg-hover); animation: pulse 1.4s ease-in-out infinite; }
.wait span:nth-child(2) { width: 85%; } .wait span:nth-child(3) { width: 60%; }
@keyframes pulse { 50% { opacity: 0.45; } }
</style>
