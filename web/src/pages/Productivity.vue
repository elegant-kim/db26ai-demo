<script setup lang="ts">
/**
 * ⑤ 생산성 — Lock-Free Reservations · Priority Transactions, 그리고 2026-12-01 부터 OCI 환경 모니터링(옛 Property Graph 「현황」 을 옮김).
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
const { sub, set } = useSubTab<TabId>(['lockfree', 'priority', 'oci'], 'lockfree')
const isOci = computed(() => sub.value === 'oci')
const desc = computed(() => (isOci.value
  ? '회사 테넌시 중 내 컴파트먼트의 OCI 리소스 — 무엇이 켜져 있고, 누가 관리하고, 무엇이 바뀌었나. 데이터 쪽 수집기가 주 1회 채웁니다(이 앱은 읽기만).'
  : '26ai 가 동시성 문제를 DB 안에서 어떻게 줄이는지, 세션 여러 개를 실제로 돌려 단계별로 보여줍니다.'))
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="productivity" :desc="desc">
      <template #actions>
        <RecentQueriesPanel v-if="isOci" endpoint="/api/env/recent-queries?scope=all" hint="V$SQL 에서 ENV_ 표·그래프 관련 최근 10건" />
        <RecentQueriesPanel v-else endpoint="/api/productivity/recent-queries" hint="V$SQL 에서 DEMO_LOCKFREE · DEMO_PRIORITY · TXN_PRIORITY · RESERVABLE 관련 최근 10건" />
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
