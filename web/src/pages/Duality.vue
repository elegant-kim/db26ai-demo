<script setup lang="ts">
import { onMounted } from 'vue'
import { Layers, GitCompareArrows, FileJson, ShieldCheck, type LucideIcon } from 'lucide-vue-next'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import Button from '@/components/ui/Button.vue'
import RecentQueriesPanel from '@/components/demo/RecentQueriesPanel.vue'
import { useSubTab } from '@/composables/useSubTab'
import { useDualityStore } from '@/stores/duality'
import DualityViews from './duality/DualityViews.vue'
import DualityCompare from './duality/DualityCompare.vue'
import DualityCrud from './duality/DualityCrud.vue'
import DualityEtag from './duality/DualityEtag.vue'

type TabId = 'views' | 'compare' | 'crud' | 'etag'
const TABS: { id: TabId; label: string; icon: LucideIcon }[] = [
  { id: 'views', label: '뷰 관리', icon: Layers },
  { id: 'compare', label: '관계형 vs JSON', icon: GitCompareArrows },
  { id: 'crud', label: '문서 CRUD', icon: FileJson },
  { id: 'etag', label: 'ETag 동시성', icon: ShieldCheck },
]
const { sub, set } = useSubTab<TabId>(['views', 'compare', 'crud', 'etag'], 'views', 'sub', '/duality')
const d = useDualityStore()
onMounted(() => { void d.loadViews() })
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="duality" desc="Duality View — 관계형 테이블을 JSON 문서로 조회 · 수정">
      <template #actions><RecentQueriesPanel endpoint="/api/duality/recent-queries" hint="V$SQL — JDV_ORDER_DV · JDV_CUSTOMER_DV · JDV_PRODUCT_DV · JDV_ORDER 문장 최근 10건" /></template>
    </PageHeader>
    <SubTabs :tabs="TABS" :model-value="sub" @update:model-value="(v: string) => set(v as TabId)" />
    <ErrorBox :message="d.viewsError" title="뷰 목록 조회 실패" mono>
      <Button size="sm" variant="secondary" @click="d.loadViews(true)">다시 조회</Button>
    </ErrorBox>
    <KeepAlive>
      <DualityViews v-if="sub === 'views'" />
      <DualityCompare v-else-if="sub === 'compare'" />
      <DualityCrud v-else-if="sub === 'crud'" />
      <DualityEtag v-else />
    </KeepAlive>
  </div>
</template>
