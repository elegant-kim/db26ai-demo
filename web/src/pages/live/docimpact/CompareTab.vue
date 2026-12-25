<script setup lang="ts">
/**
 * 처리방식 비교 — 자연어 질문을 받아 방식을 하나씩 실행하고, 답과 처리 과정(실행한 쿼리 · 리턴 결과)과 결과 비교를 보인다.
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

const props = defineProps<{ store: DocImpactStore; demo: string }>()
const s = props.store
const route = useRoute()
const history = ref(false)
const any = computed(() => METHOD_IDS.some((m) => s.runs[m].result))
const blocked = computed(() => s.asking || !s.question.trim() || (s.asked?.question === s.question.trim() && !s.cards.length))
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
    <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
      <MethodCard v-for="(m, i) in METHOD_IDS" :key="m" :no="i + 1" :method="m" :label="s.info?.methods[m] ?? m" :run="s.runs[m]" :active="s.active === m" :disabled="blocked" :space="s.space"
        @select="s.active = m" @run="s.run(m)" @stop="s.stop(m)" />
    </div>
    <div v-if="s.runs[s.active].status !== 'idle'" class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      <MethodAnswer :key="s.active" class="lg:col-span-5 lg:sticky lg:top-4" :store="s" :method="s.active" :run="s.runs[s.active]" @open="open" />
      <MethodSteps class="lg:col-span-7 min-w-0" :store="s" :method="s.active" :run="s.runs[s.active]" @open="open" />
    </div>
    <CompareTable v-if="any" :store="s" @open="open" />
    <RunHistory v-if="history" :store="s" @close="history = false" />
  </div>
</template>
