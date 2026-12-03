<script setup lang="ts">
/**
 * ③ 시스템 분석 — 입력이 둘이다(`?input=`).
 *  · bundle: AWR 수집 결과(csv.zip) — 구간 전체의 시계열을 화면 6개로 본다(1단계, 2026-12-03). LLM 을 거치지 않는다.
 *  · html:   AWR HTML 리포트 한 건의 AI 분석(옛 「AWR 분석」 그대로).
 */
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { Activity, PackageOpen } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import PipelineProgress from '@/components/demo/PipelineProgress.vue'
import SessionTabs from '@/components/demo/SessionTabs.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Segmented from '@/components/demo/Segmented.vue'
import AwrUpload from './awr/AwrUpload.vue'
import AwrReport from './awr/AwrReport.vue'
import BundleUpload from './bundle/BundleUpload.vue'
import BundleView from './bundle/BundleView.vue'
import PerfPlanned from './PerfPlanned.vue'
import { useSubTab } from '@/composables/useSubTab'
import { useAwrStore } from '@/stores/awr'
import { usePerfBundleStore } from '@/stores/perfBundle'

type Input = 'bundle' | 'html'
const INPUTS = [
  { value: 'bundle', label: 'AWR 수집 결과(csv.zip)', hint: '구간 전체의 시계열 — 개요 · 부하 · 대기 · Top SQL · 메모리 · ASH' },
  { value: 'html', label: 'AWR HTML 리포트', hint: '리포트 한 건을 LLM 이 읽어 8개 보고서 · 점수 · 액션아이템으로' },
]
const { sub: input, set: setInput } = useSubTab<Input>(['bundle', 'html'], 'bundle', 'input')

const awr = useAwrStore()
const bundle = usePerfBundleStore()
const route = useRoute()
onMounted(() => {
  void bundle.loadMeta()
  // `&load=<json url>` — 저장해 둔 AWR HTML 분석 응답을 그대로 연다 (시연·캡처용, 설계서 05 §3.3)
  const u = route.query.load
  if (typeof u === 'string' && u && !awr.sessions.length) { setInput('html'); void awr.loadFromUrl(u) }
  // `&run=1` — 표본 묶음을 바로 연다
  else if (route.query.run === '1' && input.value === 'bundle' && !bundle.sessions.length) void bundle.loadSample()
})

const STEPS = [
  { label: 'HTML 파싱', detail: '23개 섹션 제목을 찾아 표 데이터를 추출하고 있습니다…' },
  { label: 'AI 분석', detail: 'LLM 이 8개 보고서와 점수·액션아이템을 작성하고 있습니다 — 가장 오래 걸리는 단계 (30~120초)' },
  { label: '결과 정리', detail: '보고서를 정리하고 있습니다…' },
]
const awrTabs = computed(() => awr.sessions.map((s) => ({ id: s.id, label: s.filename, sub: s.provider, time: s.timestamp })))
const bundleTabs = computed(() => bundle.sessions.map((s) => ({ id: s.id, label: s.filename, sub: s.view.meta.db_name || (s.sample ? '표본' : ''), time: s.timestamp })))
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex items-center gap-2 flex-wrap">
      <span class="text-xs shrink-0" style="color: var(--text-muted);">입력</span>
      <Segmented :options="INPUTS" :model-value="input" @update:model-value="(v: string) => setInput(v as Input)" />
    </div>

    <template v-if="input === 'bundle'">
      <BundleUpload />
      <Card v-if="bundle.loading"><LoadingBlock text="묶음을 풀어 읽고 있습니다…" /></Card>
      <div v-if="bundle.error" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ bundle.error }}</div>
      <template v-if="bundle.sessions.length">
        <SessionTabs :tabs="bundleTabs" :model-value="bundle.active" closable @update:model-value="bundle.select" @close="bundle.remove" />
        <BundleView v-if="bundle.current" :key="bundle.current.id" :session="bundle.current" />
      </template>
      <EmptyState v-else-if="!bundle.loading" :icon="PackageOpen" title="아직 연 묶음이 없습니다"
        desc="csv.zip 을 올리거나 「표본으로 보기」 를 누르면 됩니다. 여러 묶음을 열면 탭으로 오가며 볼 수 있습니다." compact />
      <PerfPlanned tab="analyze" title="앞으로 더해질 것" :phase="1" />
    </template>

    <template v-else>
      <AwrUpload />
      <Card v-if="awr.loading">
        <PipelineProgress title="AWR 리포트 AI 분석 중" subtitle="23개 섹션 추출 → 8개 분석 보고서 생성" :steps="STEPS" :current="awr.step"
          :percent="awr.percent" :elapsed-sec="awr.elapsedSec" :bar-percent="awr.step === 2 ? awr.percent : null" bar-estimated />
      </Card>
      <div v-if="awr.error" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ awr.error }}</div>
      <template v-if="awr.sessions.length">
        <SessionTabs :tabs="awrTabs" :model-value="awr.active" closable @update:model-value="awr.select" @close="awr.remove" />
        <AwrReport v-if="awr.current" :key="awr.current.id" :session="awr.current" />
      </template>
      <EmptyState v-else-if="!awr.loading" :icon="Activity" title="아직 분석한 리포트가 없습니다" desc="위에 AWR HTML 을 올리면 됩니다. 여러 리포트를 올리면 탭으로 나란히 비교할 수 있습니다." compact />
    </template>
  </div>
</template>
