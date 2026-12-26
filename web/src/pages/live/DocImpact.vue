<script setup lang="ts">
/**
 * ⑦ 라이브 데모 › 문서 변경 영향도 분석 (2026-12-24, 설계 docs/design/10 11절).
 * 서브탭 `&sub=docs|impact|compare|converged`(없으면 첫 탭). 데모 한 줄이 문서 세트 하나(`demo.space`)를 연다 — 제목은 목록(DB 의 APP_DEMO)의 이름이다.
 * 화면은 조작과 결과만 둔다 — 쓰는 법과 설계의 까닭은 매뉴얼 · 설계서의 것이다.
 */
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { AlertTriangle, ChevronRight, Columns3, Database, FileSearch, Files, FolderOpen, type LucideIcon } from 'lucide-vue-next'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { useSubTab } from '@/composables/useSubTab'
import { fmtDateTime } from '@/lib/format'
import { DOCIMPACT_TABS, type DocImpactTabId, type LiveDemo } from '@/lib/live'
import { useDocImpact } from '@/stores/docimpact'
import LiveDemoPicker from './LiveDemoPicker.vue'
import LiveHelp from './LiveHelp.vue'
import CompareTab from './docimpact/CompareTab.vue'
import ImpactTab from './docimpact/ImpactTab.vue'
import DocsTab from './docimpact/DocsTab.vue'
import ConvergedTab from './docimpact/ConvergedTab.vue'
import ClausePanel from './docimpact/ClausePanel.vue'

const props = defineProps<{ demo: LiveDemo }>()
const s = useDocImpact(props.demo.space || 'default')
const ICONS: Record<DocImpactTabId, LucideIcon> = { impact: FileSearch, compare: Columns3, converged: Database, docs: Files }
const TABS = DOCIMPACT_TABS.map((t) => ({ id: t.id, label: t.label, icon: ICONS[t.id] }))
const { sub, set } = useSubTab<DocImpactTabId>(DOCIMPACT_TABS.map((t) => t.id), DOCIMPACT_TABS[0].id, 'sub', '/live')
onMounted(() => { void s.load() })
const graph = computed(() => s.info?.graph)
const cautions = computed(() => s.info?.cautions ?? [])
const router = useRouter()
function openGraph() { void router.push({ path: '/graph', query: { sub: 'rdf', part: 'define', set: props.demo.space } }) }
const GRAPH_STATUS: Record<string, string> = { STALE: '동기화 필요', BUILDING: '동기화 중', FAILED: '동기화 실패', NONE: '미생성' }
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="live" :title="props.demo.label" subtitle="문서 변경 영향도 분석">
      <template #actions><LiveDemoPicker /><LiveHelp :sub="sub" /></template>
    </PageHeader>
    <div class="flex flex-wrap items-center gap-3">
      <SubTabs :tabs="TABS" :model-value="sub" @update:model-value="(v: string) => set(v as DocImpactTabId)" />
      <span class="flex-1"></span>
      <button v-if="graph && graph.status !== 'READY'" type="button" class="graph" @click="openGraph">
        <i :class="graph.status"></i>RDF 그래프 {{ GRAPH_STATUS[graph.status] ?? graph.status }}<span v-if="graph.built_at">{{ fmtDateTime(graph.built_at) }}</span>
      </button>
    </div>
    <div v-if="cautions.length === 1" class="caution"><AlertTriangle :size="15" :stroke-width="1.75" class="shrink-0 mt-0.5" />{{ cautions[0].text }}</div>
    <details v-else-if="cautions.length" class="caution many">
      <summary><AlertTriangle :size="15" :stroke-width="1.75" class="shrink-0" />확인 필요 {{ cautions.length }}건<ChevronRight :size="14" :stroke-width="1.75" class="turn shrink-0" /></summary>
      <ul><li v-for="c in cautions" :key="c.code + c.text">{{ c.text }}</li></ul>
    </details>

    <Card v-if="s.error"><EmptyState :icon="FolderOpen" :title="s.error"><Button size="sm" variant="secondary" @click="s.load(true)">다시 조회</Button></EmptyState></Card>
    <Card v-else-if="!s.info"><LoadingBlock label="문서 세트를 조회하는 중" /></Card>
    <DocsTab v-else-if="sub === 'docs'" :store="s" />
    <Card v-else-if="!s.info.ready"><EmptyState :icon="FolderOpen" :title="s.info.reason"><Button size="sm" variant="secondary" @click="openGraph">RDF 그래프</Button></EmptyState></Card>
    <KeepAlive v-else>
      <ImpactTab v-if="sub === 'impact'" :store="s" :demo="props.demo.key" />
      <CompareTab v-else-if="sub === 'compare'" :store="s" :demo="props.demo.key" />
      <ConvergedTab v-else :store="s" :demo="props.demo.key" />
    </KeepAlive>
    <ClausePanel :store="s" :methods="sub === 'compare'" />
  </div>
</template>

<style scoped>
.graph { display: inline-flex; align-items: center; gap: 6px; padding: 4px 8px; border: none; border-radius: var(--radius-control); background: transparent; font-size: 12px; color: var(--text-secondary); }
.graph:hover { background: var(--bg-hover); color: var(--text-primary); }
.graph span { color: var(--text-muted); font-variant-numeric: tabular-nums; }
.graph i { width: 8px; height: 8px; border-radius: 50%; background: var(--text-muted); }
.graph i.STALE, .graph i.BUILDING { background: var(--accent-warm); }
.graph i.FAILED { background: var(--accent-negative); }
.caution { display: flex; gap: 8px; padding: 8px 12px; border-left: 3px solid var(--accent-warm); border-radius: var(--radius-control); background: var(--accent-warm-soft); font-size: 13px; color: var(--text-primary); }
.caution.many { display: block; }
.caution summary { display: flex; align-items: center; gap: 8px; cursor: pointer; list-style: none; }
.caution summary::-webkit-details-marker { display: none; }
.caution[open] .turn { transform: rotate(90deg); }
.caution ul { margin: 6px 0 2px 23px; display: flex; flex-direction: column; gap: 4px; }
</style>
