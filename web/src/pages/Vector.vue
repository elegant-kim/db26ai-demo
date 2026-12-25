<script setup lang="ts">
import { watch } from 'vue'
import { useRoute } from 'vue-router'
import { Settings2, UploadCloud, Search, Target, Wrench, type LucideIcon } from 'lucide-vue-next'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import RecentQueriesPanel from '@/components/demo/RecentQueriesPanel.vue'
import LiveDemoLink from '@/components/demo/LiveDemoLink.vue'
import { useSubTab } from '@/composables/useSubTab'
import VectorEnv from './vector/VectorEnv.vue'
import VectorLoad from './vector/VectorLoad.vue'
import VectorSearch from './vector/VectorSearch.vue'
import VectorInternals from './vector/VectorInternals.vue'
import VectorEval from './vector/VectorEval.vue'

/**
 * 서브탭 순서 = 시연 순서 (2026-09-09 재편 P1, 사용자 확정): 환경(무엇이 준비돼 있나) → 적재(PDF 가 SQL 로 벡터가 되는 과정) →
 * 검색·RAG(주인공) → 정확도 측정 → 내부(증명·관리). NL2SQL 과 같은 문법. 옛 딥링크(docs/store/embedding)는 새 id 로 보낸다.
 */
type TabId = 'env' | 'load' | 'search' | 'eval' | 'internals'
const TABS: { id: TabId; label: string; icon: LucideIcon; disabled?: boolean; note?: string }[] = [
  { id: 'env', label: '환경', icon: Settings2 },
  { id: 'load', label: '적재', icon: UploadCloud },
  { id: 'search', label: '검색 · RAG', icon: Search },
  // 「정확도 측정」 은 비활성(2026-12-25) — 다시 열려면 이 줄의 disabled · note, 아래 useSubTab 목록의 'eval' 추가, LEGACY 의 eval 삭제
  { id: 'eval', label: '정확도 측정', icon: Target, disabled: true, note: '준비 중' },
  { id: 'internals', label: '내부', icon: Wrench },
]
const LEGACY: Record<string, TabId> = { docs: 'load', store: 'internals', embedding: 'internals', eval: 'env' }
const { sub, set } = useSubTab<TabId>(['env', 'load', 'search', 'internals'], 'env', 'sub', '/vector')
const route = useRoute()
// 이 경로에서만 — 페이지가 KeepAlive 로 남아 있어, 안 가리면 다른 메뉴의 `sub=docs`(라이브 데모 › 문서)를 여기 것으로 알고 주소를 바꾼다(2026-12-17)
watch(() => [route.path, route.query.sub] as const, ([p, q]) => { if (p !== '/vector') return; const m = LEGACY[String(q ?? '')]; if (m) set(m) }, { immediate: true })
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="vector" desc="청킹 · 임베딩 · 검색 · RAG">
      <template #actions><LiveDemoLink method="vector" /><RecentQueriesPanel endpoint="/api/vector/recent-queries" hint="V$SQL 최근 10건 — VECTOR_DISTANCE · VECTOR_EMBEDDING · CONTAINS" /></template>
    </PageHeader>
    <SubTabs :tabs="TABS" :model-value="sub" @update:model-value="(v: string) => set(v as TabId)" />
    <KeepAlive>
      <VectorEnv v-if="sub === 'env'" />
      <VectorLoad v-else-if="sub === 'load'" />
      <VectorSearch v-else-if="sub === 'search'" />
      <VectorEval v-else-if="sub === 'eval'" />
      <VectorInternals v-else />
    </KeepAlive>
  </div>
</template>
