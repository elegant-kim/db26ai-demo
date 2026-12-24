<script setup lang="ts">
/** 문서 — 문서 목록, 온톨로지 모델, RDF 그래프. 안쪽 나눔은 `&part=`. 그래프가 준비되지 않은 문서 세트에서도 열린다. */
import Segmented from '@/components/demo/Segmented.vue'
import { useSubTab } from '@/composables/useSubTab'
import { DOC_PARTS, type DocPart } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import DocList from './DocList.vue'
import OntologyModel from './OntologyModel.vue'
import GraphPanel from './GraphPanel.vue'

defineProps<{ store: DocImpactStore }>()
const { sub: part, set } = useSubTab<DocPart>(DOC_PARTS.map((p) => p.id), 'list', 'part', '/live')
</script>

<template>
  <div class="flex flex-col gap-5">
    <Segmented :options="DOC_PARTS.map((p) => ({ value: p.id, label: p.label }))" :model-value="part" @update:model-value="(v: string) => set(v as DocPart)" />
    <DocList v-if="part === 'list'" :store="store" />
    <OntologyModel v-else-if="part === 'model'" :store="store" />
    <GraphPanel v-else :store="store" />
  </div>
</template>
