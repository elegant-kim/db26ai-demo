<script setup lang="ts">
/**
 * ⑦ 라이브 데모 › 문서 영향분석 (2026-12-17, 설계 docs/design/09).
 * 외부 규범 문서가 바뀌면 영향 받는 내부 조항을 찾고 고칠 방향을 안내한다 — 같은 일을 세 방식(자연어 처리만 · 벡터 검색 포함 · 온톨로지 함께)으로 견준다.
 * 지금은 뼈대다(구축 1단계) — 서브탭마다 들어올 내용과 구축 단계를 보인다. 정본은 `lib/live.ts` 의 DOCIMPACT_TABS.
 * 제목은 목록(DB 의 LIVE_DEMO)의 이름이다 — 시연 대상의 이름을 코드에 적지 않는다.
 */
import { computed } from 'vue'
import { FileSearch, Columns3, Files, Hammer, type LucideIcon } from 'lucide-vue-next'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import { useSubTab } from '@/composables/useSubTab'
import { DOCIMPACT_TABS, type DocImpactTabId, type LiveDemo } from '@/lib/live'
import LiveDemoPicker from './LiveDemoPicker.vue'

const props = defineProps<{ demo: LiveDemo }>()
const ICONS: Record<DocImpactTabId, LucideIcon> = { impact: FileSearch, compare: Columns3, docs: Files }
const TABS = DOCIMPACT_TABS.map((t) => ({ id: t.id, label: t.label, icon: ICONS[t.id] }))
const { sub, set } = useSubTab<DocImpactTabId>(DOCIMPACT_TABS.map((t) => t.id), 'impact', 'sub', '/live')
const def = computed(() => DOCIMPACT_TABS.find((t) => t.id === sub.value)!)
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="live" :title="props.demo.label" subtitle="문서 영향분석 — Select AI · AI Vector Search · RDF Graph"
      desc="외부 기관의 지침 · 기준이 새로 나오거나 바뀌면, 영향 받는 내부 문서의 조항을 찾고 어디를 어떻게 고칠지 안내합니다. 같은 일을 「자연어 처리만」 · 「벡터 검색 포함」 · 「온톨로지 함께」 세 방식으로 견줍니다.">
      <template #actions><LiveDemoPicker /></template>
    </PageHeader>
    <SubTabs :tabs="TABS" :model-value="sub" @update:model-value="(v: string) => set(v as DocImpactTabId)" />

    <Card :title="`${def.label} — 준비 중`" :icon="Hammer" subtitle="아직 자리만 있습니다. 아래가 여기에 들어올 내용입니다.">
      <template #actions><Badge tone="info">구축 {{ def.phase }}단계</Badge></template>
      <ul class="m-0 p-0 list-none flex flex-col">
        <li v-for="(it, i) in def.items" :key="it.name" class="py-2.5 flex flex-col sm:flex-row sm:items-baseline gap-1 sm:gap-4"
          :style="{ borderTop: i ? '1px solid var(--border-default)' : 'none' }">
          <span class="text-sm font-medium shrink-0 sm:w-52" style="color: var(--text-primary);">{{ it.name }}</span>
          <span class="text-sm" style="color: var(--text-secondary); line-height: 1.55;">{{ it.desc }}</span>
        </li>
      </ul>
    </Card>
  </div>
</template>
