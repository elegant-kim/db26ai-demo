<script setup lang="ts">
/**
 * 「1.분석」 — 입력이 둘이다(`?input=`).
 *  · bundle: 받은 자료를 넣어 시간 흐름으로 본다 — 정기 점검 한 벌(AWR 리포트 여러 장 · sar.sh 로그 · EXAchk 결과, 2026-12-04)이
 *            한 화면에 모이고, AWR 수집 결과(csv.zip, 2026-12-03)는 따로. 종류는 서버가 알아보고, LLM 을 거치지 않는다. 이쪽이 정기 점검 · 급한 AWR 분석의 본줄기다.
 *  · html:   AWR HTML 리포트 한 건을 LLM 이 읽는 옛 「AWR 분석」 — 시연용으로 남긴다(고객 자료에는 쓰지 않는다).
 * `&run=1`(또는 awr) 은 AWR 리포트 표본, `&run=hc` 는 정기 점검 한 벌, `&run=urgent` 는 급한 AWR 분석(정상 · 문제 구간), `&run=csv` · `sar` · `exachk` 는 그 표본을 바로 연다.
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
import type { SampleKind } from '@/lib/perfBundle'

type Input = 'bundle' | 'html'
const INPUTS = [
  { value: 'bundle', label: '자료 분석', hint: 'AWR 리포트 여러 장 · sar.sh 로그 · EXAchk 결과(정기 점검 한 벌) · AWR 수집 결과(csv.zip)를 시간 흐름으로 — LLM 을 거치지 않는다' },
  { value: 'html', label: 'LLM 리포트 분석(시연용)', hint: 'AWR HTML 리포트 한 건을 LLM 이 읽어 8개 보고서 · 점수 · 액션아이템으로 — 고객 자료에는 쓰지 않는다' },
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
  // `&run=` — 표본을 바로 연다(1 = AWR 리포트)
  else if (typeof route.query.run === 'string' && RUNS[route.query.run] && input.value === 'bundle' && !bundle.sessions.length) void bundle.loadSample(RUNS[route.query.run])
})
const RUNS: Record<string, SampleKind> = { 1: 'awr', awr: 'awr', csv: 'csv', hc: 'hc', sar: 'sar', exachk: 'exachk', urgent: 'urgent' }

const STEPS = [
  { label: 'HTML 파싱', detail: '23개 섹션 제목을 찾아 표 데이터를 추출하고 있습니다…' },
  { label: 'AI 분석', detail: 'LLM 이 8개 보고서와 점수·액션아이템을 작성하고 있습니다 — 가장 오래 걸리는 단계 (30~120초)' },
  { label: '결과 정리', detail: '보고서를 정리하고 있습니다…' },
]
const awrTabs = computed(() => awr.sessions.map((s) => ({ id: s.id, label: s.filename, sub: s.provider, time: s.timestamp })))
const bundleTabs = computed(() => bundle.sessions.map((s) => ({ id: s.id, label: s.filename, sub: s.view.meta.db_name || s.view.meta.title || (s.sample ? '표본' : ''), time: s.timestamp })))
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex items-center gap-2 flex-wrap">
      <span class="text-xs shrink-0" style="color: var(--text-muted);">방식</span>
      <Segmented :options="INPUTS" :model-value="input" @update:model-value="(v: string) => setInput(v as Input)" />
    </div>

    <template v-if="input === 'bundle'">
      <BundleUpload />
      <Card v-if="bundle.loading"><LoadingBlock text="자료를 읽고 있습니다 — 리포트 100장 · 로그 일주일치에 몇 초, 올리는 시간은 크기에 따라 더 걸립니다…" /></Card>
      <div v-if="bundle.error" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ bundle.error }}</div>
      <template v-if="bundle.sessions.length">
        <SessionTabs :tabs="bundleTabs" :model-value="bundle.active" closable @update:model-value="bundle.select" @close="bundle.remove" />
        <BundleView v-if="bundle.current" :key="bundle.current.id" :session="bundle.current" />
      </template>
      <EmptyState v-else-if="!bundle.loading" :icon="PackageOpen" title="아직 넣은 자료가 없습니다"
        desc="위에서 자료를 넣거나 표본을 열면 됩니다. 여러 벌을 열면 탭으로 오가며 볼 수 있습니다." compact />
      <PerfPlanned tab="analyze" title="앞으로 더해질 것" badge="CSV 한 벌을 받은 뒤" />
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
