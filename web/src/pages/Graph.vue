<script setup lang="ts">
/**
 * ④ Property Graph — OCI 환경을 그래프로 (2026-11-28 개편).
 * 옛 화면(SH 표 위의 SALES_GRAPH — 그래프 관리·SQL vs SQL/PGQ·관계 탐색·시각화)을 대체한다.
 * 출처(샘플/실제)와 가림은 페이지 공통 — 서브탭이 같은 값을 본다.
 * 서브탭(2026-11-30): 현황 → 그래프 탐색 → 변경 이력 → 질문(Select AI → SQL/PGQ) → SQL/PGQ(정의·JOIN vs MATCH). 요청서 화면 1~5 순서.
 */
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { LayoutDashboard, Orbit, GitCompareArrows, EyeOff, History, MessageSquareText } from 'lucide-vue-next'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import Segmented from '@/components/demo/Segmented.vue'
import Toggle from '@/components/ui/Toggle.vue'
import RecentQueriesPanel from '@/components/demo/RecentQueriesPanel.vue'
import { useSubTab } from '@/composables/useSubTab'
import { useGraphStore } from '@/stores/graph'
import type { EnvSource } from '@/lib/graph'
import GraphStatus from './graph/GraphStatus.vue'
import GraphExplore from './graph/GraphExplore.vue'
import GraphPgq from './graph/GraphPgq.vue'
import GraphHistory from './graph/GraphHistory.vue'
import GraphAsk from './graph/GraphAsk.vue'

const TABS = [
  { id: 'status', label: '현황', icon: LayoutDashboard },
  { id: 'explore', label: '그래프 탐색', icon: Orbit },
  { id: 'history', label: '변경 이력', icon: History },
  { id: 'ask', label: '질문', icon: MessageSquareText },
  { id: 'pgq', label: 'SQL/PGQ', icon: GitCompareArrows },
] as const
type TabId = (typeof TABS)[number]['id']
const { sub, set } = useSubTab<TabId>(TABS.map((t) => t.id), 'status')

// 옛 서브탭 딥링크(?sub=manage|compare|pattern|viz) → 새 서브탭
const LEGACY: Record<string, TabId> = { manage: 'pgq', compare: 'pgq', pattern: 'explore', viz: 'explore' }
const route = useRoute()
const router = useRouter()
const g = useGraphStore()
onMounted(() => {
  const old = LEGACY[String(route.query.sub ?? '')]
  if (old) { sub.value = old; void router.replace({ query: { ...route.query, sub: old } }) }
  void g.init()
})

const sourceOptions = computed(() => (g.meta?.sources ?? []).map((s) => ({ value: s.id, label: s.label, disabled: !s.available })))
const realInfo = computed(() => g.meta?.sources.find((s) => s.id === 'real') ?? null)
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="graph" desc="클라우드 환경의 리소스와 관계를 그래프로 봅니다 — 노드를 누를 때마다 SQL/PGQ(GRAPH_TABLE … MATCH) 한 문장이 실행됩니다.">
      <template #actions><RecentQueriesPanel endpoint="/api/env/recent-queries" hint="V$SQL 에서 ENV_GRAPH 관련 최근 10건" /></template>
    </PageHeader>

    <div class="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs" style="color: var(--text-muted);">
      <span>데이터</span>
      <Segmented v-if="g.meta" size="sm" :options="sourceOptions.filter((o) => !o.disabled)" :model-value="g.source" @update:model-value="(v: string) => g.setSource(v as EnvSource)" />
      <span v-if="g.sourceInfo">{{ g.sourceInfo.desc }} · {{ g.sourceInfo.note }}</span>
      <span v-if="realInfo && !realInfo.available" :title="realInfo.note">· 실제 환경: 꺼짐</span>
      <span class="flex-1"></span>
      <span class="inline-flex items-center gap-1.5" :title="g.maskLocked ? '설정(ENV_MASK=lock)으로 항상 가립니다' : 'OCID · IP · 이메일을 가립니다'">
        <EyeOff :size="13" :stroke-width="1.75" />
        <Toggle :model-value="g.mask" :disabled="g.maskLocked" label="시연 모드(가림)" @update:model-value="(v: boolean) => g.setMask(v)" />
      </span>
    </div>

    <SubTabs :tabs="TABS as any" :model-value="sub" @update:model-value="(v: string) => set(v as TabId)" />
    <KeepAlive>
      <GraphStatus v-if="sub === 'status'" @explore="(id: string) => { set('explore'); void g.expand(id) }" />
      <GraphExplore v-else-if="sub === 'explore'" />
      <GraphHistory v-else-if="sub === 'history'" @explore="(id: string) => { set('explore'); void g.expand(id) }" />
      <GraphAsk v-else-if="sub === 'ask'" />
      <GraphPgq v-else />
    </KeepAlive>
  </div>
</template>
