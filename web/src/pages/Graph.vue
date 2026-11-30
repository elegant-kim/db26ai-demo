<script setup lang="ts">
/**
 * ④ Property Graph — OCI 환경을 그래프로 (2026-11-28 개편).
 * 옛 화면(SH 표 위의 SALES_GRAPH — 그래프 관리·SQL vs SQL/PGQ·관계 탐색·시각화)을 대체한다.
 * 출처(샘플/실제)와 가림은 페이지 공통 — 서브탭이 같은 값을 본다. 기본은 샘플(고객 시연).
 * 서브탭(2026-11-30): 그래프 탐색(예: OCI 인프라) → 질문(자연어 → SQL/PGQ) → SQL/PGQ(정의·JOIN vs MATCH).
 * 「현황」·「변경 이력」·「질문(표로)」 은 생산성 › OCI 환경 모니터링으로 옮겼다 — 그래프 기능이 아니라 운영 화면이라서.
 * 그쪽의 [그래프] 버튼은 `?sub=explore&source=…&focus=<노드 id>` 로 들어온다 — 처리는 그래프 탐색(GraphExplore)이 한 곳에서 한다.
 */
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Orbit, GitCompareArrows, EyeOff, MessageSquareText } from 'lucide-vue-next'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import Segmented from '@/components/demo/Segmented.vue'
import Toggle from '@/components/ui/Toggle.vue'
import RecentQueriesPanel from '@/components/demo/RecentQueriesPanel.vue'
import { useSubTab } from '@/composables/useSubTab'
import { useGraphStore } from '@/stores/graph'
import type { EnvSource } from '@/lib/graph'
import EnvAsk from '@/components/demo/EnvAsk.vue'
import GraphExplore from './graph/GraphExplore.vue'
import GraphPgq from './graph/GraphPgq.vue'

const TABS = [
  { id: 'explore', label: '그래프 탐색', icon: Orbit },
  { id: 'ask', label: '질문', icon: MessageSquareText },
  { id: 'pgq', label: 'SQL/PGQ', icon: GitCompareArrows },
] as const
type TabId = (typeof TABS)[number]['id']
const { sub, set } = useSubTab<TabId>(TABS.map((t) => t.id), 'explore')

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
    <PageHeader menu="graph" desc="표는 그대로 두고 그 위에 그래프를 정의해, SQL 안에서 MATCH 로 관계를 따라갑니다. 예시 데이터는 OCI 인프라 — 리소스가 점, '쓴다 · 안에 있다' 가 선입니다. 노드를 누를 때마다 SQL/PGQ 한 문장이 실행됩니다.">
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
      <GraphExplore v-if="sub === 'explore'" />
      <EnvAsk v-else-if="sub === 'ask'" :source="g.source" :mask="g.mask" mode="pgq" />
      <GraphPgq v-else />
    </KeepAlive>
  </div>
</template>
