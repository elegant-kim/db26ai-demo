<script setup lang="ts">
/**
 * ⑤ 생산성 — Lock-Free Reservations · Priority Transactions, 그리고 2026-11-30 부터 OCI 환경 모니터링(옛 Property Graph 「현황」 을 옮김).
 * 서브탭에 따라 머리글 설명과 「실행 쿼리 확인」 대상이 바뀐다.
 */
import { computed } from 'vue'
import { Lock, Zap, Cloud, type LucideIcon } from 'lucide-vue-next'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import RecentQueriesPanel from '@/components/demo/RecentQueriesPanel.vue'
import { useSubTab } from '@/composables/useSubTab'
import LockFree from './productivity/LockFree.vue'
import PriorityTx from './productivity/PriorityTx.vue'
import OciMonitor from './productivity/OciMonitor.vue'

type TabId = 'lockfree' | 'priority' | 'oci'
const TABS: { id: TabId; label: string; icon: LucideIcon }[] = [
  { id: 'lockfree', label: 'Lock-Free Reservations', icon: Lock },
  { id: 'priority', label: 'Priority Transactions', icon: Zap },
  { id: 'oci', label: 'OCI 환경 모니터링', icon: Cloud },
]
const { sub, set } = useSubTab<TabId>(['lockfree', 'priority', 'oci'], 'lockfree', 'sub', '/productivity')
const isOci = computed(() => sub.value === 'oci')
const desc = computed(() => (isOci.value
  ? '회사 테넌시 중 내 컴파트먼트의 OCI 리소스 — 수집 데이터 조회(읽기 전용)'
  : '동시성 제어 — 여러 세션을 실제로 실행한 단계별 결과'))
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="productivity" :desc="desc">
      <template #actions>
        <RecentQueriesPanel v-if="isOci" endpoint="/api/env/recent-queries?scope=all" hint="V$SQL 에서 ENV_ 표·그래프 관련 최근 10건" />
        <RecentQueriesPanel v-else endpoint="/api/productivity/recent-queries" hint="V$SQL 에서 TXN_LOCKFREE · TXN_PRIORITY_ORDER · TXN_PRIORITY · RESERVABLE 관련 최근 10건" />
      </template>
    </PageHeader>
    <SubTabs :tabs="TABS" :model-value="sub" @update:model-value="(v: string) => set(v as TabId)" />
    <KeepAlive>
      <LockFree v-if="sub === 'lockfree'" />
      <PriorityTx v-else-if="sub === 'priority'" />
      <OciMonitor v-else />
    </KeepAlive>
  </div>
</template>
