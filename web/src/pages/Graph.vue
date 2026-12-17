<script setup lang="ts">
/**
 * ④ Graph = [Property Graph | RDF] (2026-12-17, 옛 「Property Graph」 — 설계 docs/design/09 2 · 6절).
 * 위 나눔은 `?sub=pg|rdf`, Property Graph 의 서브탭(그래프 탐색 · 질문 · SQL/PGQ)은 `&part=explore|ask|pgq` 가 됐다.
 * 옛 주소(`?sub=explore` …)는 라우터가 새 자리로 넘긴다. RDF 의 안쪽 나눔은 `&part=define|triples|infer|sparql`(GraphRdf) — 같은 `part` 를 쓰므로
 * 위 나눔을 바꿀 때 그쪽에서 마지막에 보던 나눔을 주소에 같이 적는다.
 *
 * Property Graph — OCI 환경을 그래프로 (2026-11-28 개편).
 * 옛 화면(SH 표 위의 SALES_GRAPH — 그래프 관리·SQL vs SQL/PGQ·관계 탐색·시각화)을 대체한다.
 * 출처(샘플/실제)와 가림은 페이지 공통 — 서브탭이 같은 값을 본다. 기본은 샘플(고객 시연).
 * 서브탭(2026-11-30): 그래프 탐색(예: OCI 인프라) → 질문(자연어 → SQL/PGQ) → SQL/PGQ(정의·JOIN vs MATCH).
 * 「현황」·「변경 이력」·「질문(표로)」 은 생산성 › OCI 환경 모니터링으로 옮겼다 — 그래프 기능이 아니라 운영 화면이라서.
 * 그쪽의 [그래프] 버튼은 `?sub=pg&part=explore&source=…&focus=<노드 id>` 로 들어온다 — 처리는 그래프 탐색(GraphExplore)이 한 곳에서 한다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { EyeOff, Network, Share2 } from 'lucide-vue-next'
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
import GraphRdf from './graph/GraphRdf.vue'
import { RDF_PARTS, type RdfPartId } from '@/lib/rdf'

// 위 나눔 — 그래프의 두 모델. 기본은 Property Graph(옛 화면)
const KINDS = [
  { id: 'pg', label: 'Property Graph', icon: Network },
  { id: 'rdf', label: 'RDF', icon: Share2 },
] as const
type KindId = (typeof KINDS)[number]['id']
const { sub: kind } = useSubTab<KindId>(KINDS.map((k) => k.id), 'pg', 'sub', '/graph')

const TABS = [
  { id: 'explore', label: '그래프 탐색' },
  { id: 'ask', label: '질문' },
  { id: 'pgq', label: 'SQL/PGQ' },
] as const
type TabId = (typeof TABS)[number]['id']
const { sub, set } = useSubTab<TabId>(TABS.map((t) => t.id), 'explore', 'part', '/graph')

// RDF 의 안쪽 나눔 — Property Graph 와 같은 `part` 를 쓴다(값이 겹치지 않아 서로의 것은 흘려보낸다)
const { sub: rdfPart, set: setRdfPart } = useSubTab<RdfPartId>(RDF_PARTS.map((t) => t.id), 'define', 'part', '/graph')
const route = useRoute()
const router = useRouter()
function setKind(v: KindId) {
  kind.value = v
  void router.replace({ query: { ...route.query, sub: v, part: v === 'pg' ? sub.value : rdfPart.value } })
}

const g = useGraphStore()
onMounted(() => { void g.init() })
// Property Graph 쪽은 처음 볼 때 만들고 그 뒤로는 남겨 둔다 — RDF 로 바로 들어온 화면에서 3D 가 크기 0 인 자리에 만들어지지 않게
const pgSeen = ref(kind.value === 'pg')
watch(kind, (v) => { if (v === 'pg') pgSeen.value = true })

const HEAD = {
  pg: { title: 'Property Graph', subtitle: 'SQL/PGQ — 예: OCI 인프라 관계',
    desc: "표는 그대로 두고 그 위에 그래프를 정의해, SQL 안에서 MATCH 로 관계를 따라갑니다. 예시 데이터는 OCI 인프라 — 리소스가 점, '쓴다 · 안에 있다' 가 선입니다. 노드를 누를 때마다 SQL/PGQ 한 문장이 실행됩니다." },
  rdf: { title: 'RDF Graph', subtitle: '트리플 · 추론 · SPARQL',
    desc: '사실을 「주어 · 술어 · 목적어」 한 줄씩 담고, 규칙(상위 종류 · 상위 관계 · 전이)으로 적지 않은 사실까지 DB 가 추론합니다. Property Graph 가 "이미 있는 표 위의 관계 탐색" 이라면, RDF 는 "뜻과 규칙을 데이터로 두는 것" 입니다.' },
} as const
const head = computed(() => HEAD[kind.value])

const sourceOptions = computed(() => (g.meta?.sources ?? []).map((s) => ({ value: s.id, label: s.label, disabled: !s.available })))
const realInfo = computed(() => g.meta?.sources.find((s) => s.id === 'real') ?? null)
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="graph" :title="head.title" :subtitle="head.subtitle" :desc="head.desc">
      <template #actions><RecentQueriesPanel v-if="kind === 'pg'" endpoint="/api/env/recent-queries" hint="V$SQL 에서 ENV_GRAPH 관련 최근 10건" /></template>
    </PageHeader>
    <SubTabs :tabs="KINDS as any" :model-value="kind" @update:model-value="(v: string) => setKind(v as KindId)" />

    <!-- v-show — RDF 를 보고 와도 그래프 탐색이 펼친 모습 그대로다 -->
    <div v-if="pgSeen" v-show="kind === 'pg'" class="flex flex-col gap-5">
      <Segmented :options="TABS.map((t) => ({ value: t.id, label: t.label }))" :model-value="sub" @update:model-value="(v: string) => set(v as TabId)" />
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

      <KeepAlive>
        <GraphExplore v-if="sub === 'explore'" />
        <EnvAsk v-else-if="sub === 'ask'" :source="g.source" :mask="g.mask" mode="pgq" />
        <GraphPgq v-else />
      </KeepAlive>
    </div>

    <GraphRdf v-if="kind === 'rdf'" :part="rdfPart" @update:part="setRdfPart" />
  </div>
</template>
