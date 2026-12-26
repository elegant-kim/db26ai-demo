<script setup lang="ts">
/**
 * 「1.분석」 — 입력이 둘이다(`?input=`).
 *  · bundle: 받은 자료를 넣어 시간 흐름으로 본다 — 정기 점검 한 벌(AWR 리포트 여러 장 · sar.sh 로그 · EXAchk 결과, 2026-12-04)이
 *            한 화면에 모이고, AWR 수집 결과(csv.zip, 2026-12-03)는 따로. 종류는 서버가 알아보고, LLM 을 거치지 않는다. 이쪽이 정기 점검 · 급한 AWR 분석의 본줄기다.
 *  · html:   AWR HTML 리포트 한 건을 LLM 이 읽는 옛 「AWR 분석」 — 시연용으로 남긴다(고객 자료에는 쓰지 않는다).
 * `&run=1`(또는 awr) 은 AWR 리포트 표본, `&run=hc` 는 정기 점검 한 벌, `&run=urgent` 는 급한 AWR 분석(정상 · 문제 구간), `&run=csv` · `sar` · `exachk` 는 그 표본을 바로 연다.
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { Activity, PackageOpen } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import SessionTabs from '@/components/demo/SessionTabs.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Segmented from '@/components/demo/Segmented.vue'
import AwrUpload from './awr/AwrUpload.vue'
import AwrReport from './awr/AwrReport.vue'
import BundleUpload from './bundle/BundleUpload.vue'
import BundleView from './bundle/BundleView.vue'
import { useSubTab } from '@/composables/useSubTab'
import { useRunParam } from '@/composables/useRunParam'
import { useAwrStore } from '@/stores/awr'
import { usePerfBundleStore } from '@/stores/perfBundle'
import type { SampleKind } from '@/lib/perfBundle'

type Input = 'bundle' | 'html'
const INPUTS = [
  { value: 'bundle', label: '자료 분석', hint: 'AWR 리포트 · sar.sh · EXAchk · csv.zip — LLM 미사용' },
  { value: 'html', label: 'LLM 리포트 분석(시연용)', hint: 'AWR HTML 1건 → LLM 8개 보고서 · 시연용(고객 자료 사용 금지)' },
]
const { sub: input, set: setInput } = useSubTab<Input>(['bundle', 'html'], 'bundle', 'input', '/perf')

const awr = useAwrStore()
const bundle = usePerfBundleStore()
const route = useRoute()
const RUNS: Record<string, SampleKind> = { 1: 'awr', awr: 'awr', csv: 'csv', hc: 'hc', sar: 'sar', exachk: 'exachk', urgent: 'urgent' }
void bundle.loadMeta()
// `&load=<json url>` — 저장해 둔 AWR HTML 분석 응답을 그대로 연다 (시연·캡처용, 설계서 05 §3.3)
const load = route.query.load
if (typeof load === 'string' && load && !awr.sessions.length) { setInput('html'); void awr.loadFromUrl(load) }
// `&run=` — 표본을 바로 연다(1 = AWR 리포트)
useRunParam('/perf', (v) => { if (RUNS[v] && !bundle.sessions.length) void bundle.loadSample(RUNS[v]) },
  () => (!route.query.sub || route.query.sub === 'analyze') && route.query.input !== 'html' && !route.query.load)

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
      <Card v-if="bundle.loading"><LoadingBlock :label="bundle.sent !== null ? `파일 올리는 중… ${Math.floor(bundle.sent * 100)}%` : '자료 분석 중…'" :slow-after="bundle.sent !== null ? 1800 : 60" hint="소요 시간은 파일 크기에 비례" /></Card>
      <ErrorBox :message="bundle.error" />
      <template v-if="bundle.sessions.length">
        <SessionTabs :tabs="bundleTabs" :model-value="bundle.active" closable @update:model-value="bundle.select" @close="bundle.remove" />
        <BundleView v-if="bundle.current" :key="bundle.current.id" :session="bundle.current" />
      </template>
      <EmptyState v-else-if="!bundle.loading" :icon="PackageOpen" title="자료를 넣거나 표본을 여세요"
        desc="파일 · 폴더 · zip 또는 표본" compact />
    </template>

    <template v-else>
      <AwrUpload />
      <Card v-if="awr.loading">
        <LoadingBlock label="LLM 분석 중…" hint="응답 1회 · 30~120초" :since="awr.startedAt" :slow-after="120" />
      </Card>
      <ErrorBox :message="awr.error" />
      <template v-if="awr.sessions.length">
        <SessionTabs :tabs="awrTabs" :model-value="awr.active" closable @update:model-value="awr.select" @close="awr.remove" />
        <AwrReport v-if="awr.current" :key="awr.current.id" :session="awr.current" />
      </template>
      <EmptyState v-else-if="!awr.loading" :icon="Activity" title="AWR HTML 을 올리세요" desc="분석 결과 없음" compact />
    </template>
  </div>
</template>
