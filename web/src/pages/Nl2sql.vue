<script setup lang="ts">
import { onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { MessageSquareText, Settings2, Table2, History, ThumbsUp, Target, Sparkles, SearchCheck, type LucideIcon } from 'lucide-vue-next'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import RecentQueriesPanel from '@/components/demo/RecentQueriesPanel.vue'
import LiveDemoLink from '@/components/demo/LiveDemoLink.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import { useSubTab } from '@/composables/useSubTab'
import { useNl2sqlStore } from '@/stores/nl2sql'
import Nl2sqlEnv from './nl2sql/Nl2sqlEnv.vue'
import Nl2sqlAsk from './nl2sql/Nl2sqlAsk.vue'
import Nl2sqlSchema from './nl2sql/Nl2sqlSchema.vue'
import Nl2sqlHistory from './nl2sql/Nl2sqlHistory.vue'
import Nl2sqlFewshot from './nl2sql/Nl2sqlFewshot.vue'
import Nl2sqlEval from './nl2sql/Nl2sqlEval.vue'
import Nl2sqlSynth from './nl2sql/Nl2sqlSynth.vue'
import Nl2sqlTas from './nl2sql/Nl2sqlTas.vue'

/**
 * 서브탭 순서 = 시연 순서 (2026-09-07 재설계, 사용자 확정): 환경(세팅을 보여준다) → 질문(주인공) → 스키마·Annotation(심화) → 이력(2026-09-29 PoC 1-C, 모든 호출의 기록).
 * 프로필은 페이지 공통 — 헤더 우측 셀렉트 하나를 세 서브탭이 같이 본다.
 */
type TabId = 'env' | 'ask' | 'schema' | 'history' | 'fewshot' | 'eval' | 'tas' | 'synth'
const TABS: { id: TabId; label: string; icon: LucideIcon }[] = [
  { id: 'env', label: '환경', icon: Settings2 },
  { id: 'schema', label: '스키마 · Annotation', icon: Table2 },   // 2026-10-01 사용자 요청: 질문보다 앞 — 무엇을 보는지 먼저
  { id: 'ask', label: '질문', icon: MessageSquareText },
  { id: 'fewshot', label: '피드백 · Few-shot', icon: ThumbsUp },   // 2026-10-01: 이력보다 앞
  { id: 'eval', label: '정확도 측정', icon: Target },
  { id: 'tas', label: 'Trusted Answer Search', icon: SearchCheck },
  { id: 'synth', label: '합성 데이터', icon: Sparkles },
  { id: 'history', label: '이력', icon: History },
]
const { sub, set } = useSubTab<TabId>(['env', 'ask', 'schema', 'history', 'fewshot', 'eval', 'tas', 'synth'], 'env', 'sub', '/nl2sql')
const s = useNl2sqlStore()
const route = useRoute()
onMounted(() => { void s.init(route.query.profile) })
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="nl2sql" desc="DBMS_CLOUD_AI — 자연어에서 SQL 생성 · 실행">
      <template #actions>
        <LiveDemoLink method="nlp" />
        <RecentQueriesPanel endpoint="/api/nl2sql/recent-queries" hint="V$SQL — DBMS_CLOUD_AI · SELECT AI 최근 10건" />
        <span class="text-xs" style="color: var(--text-muted);">AI 프로필</span>
        <div class="w-[260px]"><SearchableSelect :model-value="s.profile" :options="s.profileOptions" placeholder="AI 프로필" :searchable="false" @update:model-value="(v: string) => s.selectProfile(v)" /></div>
      </template>
    </PageHeader>
    <SubTabs :tabs="TABS" :model-value="sub" @update:model-value="(v: string) => set(v as TabId)" />
    <KeepAlive>
      <Nl2sqlEnv v-if="sub === 'env'" />
      <Nl2sqlAsk v-else-if="sub === 'ask'" />
      <Nl2sqlHistory v-else-if="sub === 'history'" />
      <Nl2sqlFewshot v-else-if="sub === 'fewshot'" />
      <Nl2sqlEval v-else-if="sub === 'eval'" />
      <Nl2sqlTas v-else-if="sub === 'tas'" />
      <Nl2sqlSynth v-else-if="sub === 'synth'" />
      <Nl2sqlSchema v-else />
    </KeepAlive>
  </div>
</template>
