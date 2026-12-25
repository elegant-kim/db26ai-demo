<script setup lang="ts">
/**
 * 문서변경 영향도 (자연어)질의 — 자연어 질문 → 26ai 기능별 실행 → 결과 비교 → 처리 과정과 답변(실행한 쿼리 · 리턴 결과).
 * 결과 비교는 둘 이상 실행했을 때, 실행이 끝난 뒤에 보인다 — 도는 동안에는 지금 도는 방식의 과정이 바로 아래에 있어야 한다.
 * 주소: `&q=<질문>` 은 입력줄에 넣고 `&run=1` 이면 질의 분석까지, `&runs=1,2,3` 은 저장된 실행 결과를 연다(네트워크가 없을 때의 예비).
 */
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { METHOD_IDS, type MethodId } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import AskBar from './AskBar.vue'
import MethodCard from './MethodCard.vue'
import MethodAnswer from './MethodAnswer.vue'
import MethodSteps from './MethodSteps.vue'
import CompareTable from './CompareTable.vue'
import RunHistory from './RunHistory.vue'
import StepHead from './StepHead.vue'

const props = defineProps<{ store: DocImpactStore; demo: string }>()
const s = props.store
const route = useRoute()
const history = ref(false)
const compared = computed(() => !s.running && METHOD_IDS.filter((m) => s.runs[m].result).length > 1)
/** Select AI 는 질문만 있으면 실행한다. 벡터와 RDF 는 질의 분석이 고른 개정 조항이 있어야 한다 */
const blocked = (m: MethodId) => !s.question.trim() || (m !== 'nlp' && (s.asking || (s.asked?.question === s.question.trim() && !s.cards.length)))
const open = (n: string) => { void s.show(n) }

watch(() => [route.path, route.query.demo, route.query.sub, route.query.q, route.query.runs, route.query.method] as const, ([path, demo, sub, q, runs, method]) => {
  if (path !== '/live' || demo !== props.demo || sub !== 'compare') return      // 다른 데모의 화면도 KeepAlive 로 남아 같은 주소를 듣는다
  // 주소의 값은 한 번만 적용한다 — 다른 서브탭에 다녀왔을 때 그 사이에 실행한 결과를 덮지 않는다
  const link = JSON.stringify([q, route.query.run, runs, method])
  if (link === s.link) return
  s.link = link
  if (typeof method === 'string' && METHOD_IDS.includes(method as MethodId)) s.active = method as MethodId
  if (typeof runs === 'string' && runs) {
    const ids = runs.split(',').map(Number).filter((n) => n > 0)
    if (ids.length) void s.open(ids).then(() => { if (typeof method === 'string' && METHOD_IDS.includes(method as MethodId)) s.active = method as MethodId })
  } else if (typeof q === 'string' && q && q !== s.question) {
    s.question = q
    if (route.query.run) void s.ask()
  }
}, { immediate: true })
</script>

<template>
  <div class="flex flex-col gap-5">
    <AskBar :store="s" @history="history = true" @open="open" />
    <section class="flex flex-col gap-3">
      <StepHead :no="2" title="26ai 기능별 실행"><span class="where">SQL, 벡터 검색, SPARQL 모두 같은 DB에서 실행</span></StepHead>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
        <MethodCard v-for="m in METHOD_IDS" :key="m" :method="m" :label="s.info?.methods[m] ?? m" :run="s.runs[m]" :active="s.active === m" :disabled="blocked(m)" :space="s.space" :profile="s.info?.profile"
          @select="s.active = m" @run="s.run(m)" @stop="s.stop(m)" />
      </div>
    </section>
    <CompareTable v-show="compared" :store="s" @open="open" />
    <section v-if="s.runs[s.active].status !== 'idle'" class="flex flex-col gap-3">
      <StepHead :no="compared ? 4 : 3" title="처리 과정과 답변">
        <span class="which" role="group" aria-label="방식"><button v-for="m in METHOD_IDS" :key="m" type="button" :class="{ on: s.active === m }" :aria-pressed="s.active === m" :disabled="s.runs[m].status === 'idle'" @click="s.active = m">{{ s.info?.methods[m] ?? m }}</button></span>
      </StepHead>
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <MethodAnswer :key="s.active" class="lg:order-2 lg:col-span-5 lg:sticky lg:top-4" :store="s" :method="s.active" :run="s.runs[s.active]" @open="open" />
        <MethodSteps class="lg:order-1 lg:col-span-7 min-w-0" :store="s" :method="s.active" :run="s.runs[s.active]" @open="open" />
      </div>
    </section>
    <RunHistory v-if="history" :store="s" @close="history = false" />
  </div>
</template>

<style scoped>
.where { font-size: 12.5px; font-weight: 400; color: var(--text-muted); }
.which { display: inline-flex; gap: 4px; margin-left: 6px; }
.which button { padding: 3px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-secondary); font-size: 12.5px; }
.which button.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
.which button:disabled { opacity: 0.45; }
</style>
