<script setup lang="ts">
/**
 * ③ Graph = [Property Graph | RDF] (2026-12-17, 옛 「Property Graph」 — 설계 docs/design/09 2 · 6절).
 * 위 나눔은 `?sub=common|pg|rdf`. Property Graph 는 데이터를 고른다(`&data=social|bank|oci`, 2026-12-25) — 예제 세트 둘(pages/graph/pgx)과 OCI 환경.
 * 안쪽 나눔(정의 · 그래프 탐색 · 질문 · SQL/PGQ)은 `&part=define|explore|ask|pgq` — 예제 세트의 「질문」 은 서버의 `ask` 가 참인 세트에만 있다.
 * 옛 주소(`?sub=explore` …)는 라우터가 새 자리로 넘긴다. RDF 의 안쪽 나눔은 `&part=define|triples|infer|sparql`(GraphRdf) — 같은 `part` 를 쓰므로
 * 위 나눔을 바꿀 때 그쪽에서 마지막에 보던 나눔을 주소에 같이 적는다.
 *
 * data=oci — OCI 환경을 그래프로 (2026-11-28 개편).
 * 옛 화면(SH 표 위의 SALES_GRAPH — 그래프 관리·SQL vs SQL/PGQ·관계 탐색·시각화)을 대체한다.
 * 출처는 샘플 환경만(2026-12-25). 생산성 › OCI 환경 모니터링의 [그래프] 로 넘어온 주소만 실제 환경을 (가려서) 열고, 나눔 · 데이터를 바꾸면 샘플로 돌아간다.
 * 서브탭(RDF 와 같은 뼈대, 2026-12-25): 정의(DDL · 샘플 그래프) → 그래프 탐색 → 질문(자연어 → SQL/PGQ) → SQL/PGQ(JOIN vs MATCH).
 * 「현황」·「변경 이력」·「질문(표로)」 은 생산성 › OCI 환경 모니터링으로 옮겼다 — 그래프 기능이 아니라 운영 화면이라서.
 * 그쪽의 [그래프] 버튼은 `?sub=pg&part=explore&source=…&focus=<노드 id>` 로 들어온다 — 처리는 그래프 탐색(GraphExplore)이 한 곳에서 한다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { BookOpen, Network, Share2 } from 'lucide-vue-next'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import Segmented from '@/components/demo/Segmented.vue'
import Button from '@/components/ui/Button.vue'
import RecentQueriesPanel from '@/components/demo/RecentQueriesPanel.vue'
import LiveDemoLink from '@/components/demo/LiveDemoLink.vue'
import { useSubTab } from '@/composables/useSubTab'
import { useGraphStore } from '@/stores/graph'
import { usePgxStore } from '@/stores/pgx'
import { pgxRecentEndpoint } from '@/lib/pgx'
import PgxDefine from './graph/pgx/PgxDefine.vue'
import PgxExplore from './graph/pgx/PgxExplore.vue'
import PgxCompare from './graph/pgx/PgxCompare.vue'
import PgxAsk from './graph/pgx/PgxAsk.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import EnvAsk from '@/components/demo/EnvAsk.vue'
import GraphDefine from './graph/GraphDefine.vue'
import GraphExplore from './graph/GraphExplore.vue'
import GraphPgq from './graph/GraphPgq.vue'
import GraphRdf from './graph/GraphRdf.vue'
import GraphCommon from './graph/GraphCommon.vue'
import { RDF_PARTS, type RdfPartId } from '@/lib/rdf'

// 위 나눔 — 「공통」(그래프가 무엇이고 왜 · 어떻게 — 설명은 여기 한 곳) 다음에 두 모델. 처음 들어오면 공통부터 본다(2026-12-25)
const KINDS = [
  { id: 'common', label: '공통', icon: BookOpen },
  { id: 'pg', label: 'Property Graph', icon: Network },
  { id: 'rdf', label: 'RDF', icon: Share2 },
] as const
type KindId = (typeof KINDS)[number]['id']
const { sub: kind } = useSubTab<KindId>(KINDS.map((k) => k.id), 'common', 'sub', '/graph')

const TABS = [
  { id: 'define', label: '정의' },
  { id: 'explore', label: '그래프 탐색' },
  { id: 'ask', label: '질문' },
  { id: 'pgq', label: 'SQL/PGQ' },
] as const
type TabId = (typeof TABS)[number]['id']
const route = useRoute()
const router = useRouter()
// Property Graph 의 안쪽 나눔 — RDF 와 `part` 의 값(정의 · 그래프 탐색)이 겹치므로 위 나눔이 RDF · 공통일 때의 주소는 흘려보낸다
const sub = ref<TabId>('explore')
watch(() => [route.path, route.query.sub, route.query.part] as const, ([p, k, v]) => {
  if (p !== '/graph' || (k !== undefined && k !== 'pg')) return
  const hit = TABS.find((t) => t.id === v)
  if (hit) sub.value = hit.id
}, { immediate: true })
function set(v: TabId) {
  g.toSample()
  sub.value = v
  // 예제 세트에서는 실행 지시(run · q)를 나눔에 따라가지 않게 지운다
  const { run: _r, q: _q, ...rest } = route.query
  // data 를 늘 적는다 — `part=ask` 인데 data 가 없는 주소는 라우터가 OCI 환경으로 넘긴다
  void router.replace({ query: { ...(pgData.value === 'oci' ? route.query : rest), sub: 'pg', data: pgData.value, part: v } })
}

// Property Graph 의 데이터 — 예제 세트(서버의 meta) 또는 OCI 환경. 위 나눔이 pg 인 주소만 듣고, 주소에 없으면 기본 예제
const DEFAULT_DATA = 'social'
const pgData = ref(DEFAULT_DATA)
watch(() => [route.path, route.query.sub, route.query.data] as const, ([p, k, v]) => {
  if (p !== '/graph' || k !== 'pg') return
  pgData.value = typeof v === 'string' && /^[a-z]+$/.test(v) ? v : DEFAULT_DATA
}, { immediate: true })
function setData(v: string) {
  g.toSample()
  pgData.value = v
  const { run: _r, q: _q, focus: _f, source: _s, view: _v, ...rest } = route.query
  void router.replace({ query: { ...rest, sub: 'pg', data: v, part: v !== 'oci' && sub.value === 'ask' && px.setOf(v)?.ask === false ? 'explore' : sub.value } })
}
const isOci = computed(() => pgData.value === 'oci')

// RDF 의 안쪽 나눔 — Property Graph 와 같은 `part` 를 쓰고 값(정의 · 그래프 탐색)이 겹친다. 위 나눔이 RDF 인 주소만 듣는다
const rdfPart = ref<RdfPartId>('define')
watch(() => [route.path, route.query.sub, route.query.part] as const, ([p, k, v]) => {
  if (p !== '/graph' || k !== 'rdf') return
  const hit = RDF_PARTS.find((t) => t.id === v)
  if (hit) rdfPart.value = hit.id
}, { immediate: true })
function setRdfPart(v: RdfPartId) {
  rdfPart.value = v
  void router.replace({ query: { ...route.query, part: v } })
}
function setKind(v: KindId) {
  g.toSample()
  kind.value = v
  // 공통의 안쪽 나눔은 GraphCommon 이 스스로 정한다 — 여기서는 part 를 비워 넘긴다
  void router.replace({ query: { ...route.query, sub: v, data: v === 'pg' ? pgData.value : route.query.data, part: v === 'pg' ? sub.value : v === 'rdf' ? rdfPart.value : undefined } })
}

const g = useGraphStore()
onMounted(() => { void g.init() })
// Property Graph 쪽은 처음 볼 때 만들고 그 뒤로는 남겨 둔다 — RDF 로 바로 들어온 화면에서 3D 가 크기 0 인 자리에 만들어지지 않게
const pgSeen = ref(kind.value === 'pg')
watch(kind, (v) => { if (v === 'pg') pgSeen.value = true })
// OCI 환경의 화면도 처음 고를 때 만든다(3D 가 크기 0 인 자리에 만들어지지 않게)
const ociSeen = ref(kind.value === 'pg' && isOci.value)
watch([kind, isOci], () => { if (kind.value === 'pg' && isOci.value) ociSeen.value = true })

const px = usePgxStore()
watch(pgSeen, (v) => { if (v) void px.loadMeta() }, { immediate: true })
const pgxSet = computed(() => (isOci.value ? null : px.setOf(pgData.value)))
const dataOptions = computed(() => [
  ...(px.meta?.sets.filter((s) => !s.hidden) ?? []).map((s) => ({ value: s.id, label: s.id === DEFAULT_DATA ? `기본 예제(${s.label})` : s.label })),
  { value: 'oci', label: 'OCI 환경' },
])
// 「질문」 은 질문이 있는 세트에만. 상태를 아직 못 읽었는데 주소가 「질문」 이면 그대로 연다(그 화면이 오류를 보인다)
const hasAsk = computed(() => (pgxSet.value ? !!pgxSet.value.ask : sub.value === 'ask'))
const pgxTabs = computed(() => TABS.filter((t) => t.id !== 'ask' || hasAsk.value))
const pgxPart = computed(() => (sub.value === 'ask' && !hasAsk.value ? 'explore' : sub.value))

const HEAD = {
  common: { title: 'Graph', subtitle: 'Property Graph · RDF', desc: '그래프 데이터 모델 — 무엇 · 왜 · Oracle 에서의 사용' },
  pg: { title: 'Property Graph', subtitle: 'SQL/PGQ — 예: OCI 인프라 관계', desc: '기존 테이블 위의 SQL Property Graph · SQL/PGQ · 예시: OCI 인프라' },
  rdf: { title: 'RDF Graph', subtitle: '트리플 · 추론 · SPARQL', desc: 'RDF 트리플 · 추론 · SPARQL(SEM_MATCH)' },
} as const
const head = computed(() => {
  if (kind.value !== 'pg' || isOci.value) return HEAD[kind.value]
  const s = pgxSet.value
  return { title: HEAD.pg.title, subtitle: s ? `SQL/PGQ — 예: ${s.label}` : 'SQL/PGQ', desc: s ? `SQL Property Graph · SQL/PGQ · ${s.desc}` : HEAD.common.desc }
})

// 주소로 다른 나눔 · 데이터에 바로 들어온 경우까지 — 넘어온 실제 환경은 그래프 탐색에만 남는다
watch([sub, kind, pgData], () => { if (!(kind.value === 'pg' && isOci.value && sub.value === 'explore')) g.toSample() })
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="graph" :title="head.title" :subtitle="head.subtitle" :desc="head.desc">
      <template #actions>
        <LiveDemoLink v-if="kind === 'rdf'" method="ontology" :space="typeof route.query.set === 'string' ? route.query.set : undefined" />
        <RecentQueriesPanel v-if="kind === 'pg' && isOci" key="pg" endpoint="/api/env/recent-queries" hint="V$SQL 에서 ENV_GRAPH 관련 최근 10건" />
        <RecentQueriesPanel v-else-if="kind === 'pg'" :key="pgData" :endpoint="pgxRecentEndpoint(pgData)" :hint="`V$SQL 에서 ${pgxSet?.graph_name ?? '예제 그래프'} 관련 최근 10건`" />
        <RecentQueriesPanel v-else-if="kind === 'rdf'" key="rdf" endpoint="/api/rdf/recent-queries" hint="V$SQL 에서 SEM_MATCH · DEMO_RDF 관련 최근 10건" />
      </template>
    </PageHeader>
    <SubTabs :tabs="KINDS as any" :model-value="kind" @update:model-value="(v: string) => setKind(v as KindId)" />

    <GraphCommon v-if="kind === 'common'" />

    <!-- v-show — RDF 를 보고 와도 그래프 탐색이 펼친 모습 그대로다 -->
    <div v-if="pgSeen" v-show="kind === 'pg'" class="flex flex-col gap-5">
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs" style="color: var(--text-muted);">
        <span>데이터</span>
        <Segmented size="sm" :options="dataOptions" :model-value="pgData" @update:model-value="setData" />
        <template v-if="isOci && g.source === 'real'">
          <span>실제 환경 · OCID · IP 가림</span>
          <Button variant="secondary" size="sm" @click="g.toSample()">샘플 환경으로</Button>
        </template>
        <span v-else-if="isOci">{{ g.sourceInfo ? `${g.sourceInfo.desc} · ${g.sourceInfo.note}` : '' }}</span>
        <span v-else>{{ pgxSet?.desc }}</span>
      </div>
      <ErrorBox :message="isOci ? '' : px.error"><button type="button" class="underline bg-transparent border-0" @click="px.loadMeta(true)">다시 조회</button></ErrorBox>

      <div v-if="ociSeen" v-show="isOci" class="flex flex-col gap-5">
        <Segmented :options="TABS.map((t) => ({ value: t.id, label: t.label }))" :model-value="sub" @update:model-value="(v: string) => set(v as TabId)" />
        <KeepAlive>
          <GraphDefine v-if="sub === 'define'" />
          <GraphExplore v-else-if="sub === 'explore'" />
          <EnvAsk v-else-if="sub === 'ask'" :source="g.source" :mask="g.mask" mode="pgq" />
          <GraphPgq v-else />
        </KeepAlive>
      </div>

      <Segmented v-if="!isOci" :options="pgxTabs.map((t) => ({ value: t.id, label: t.label }))" :model-value="pgxPart" @update:model-value="(v: string) => set(v as TabId)" />
      <!-- KeepAlive 는 늘 둔다 — OCI 환경을 보고 와도 예제의 고른 질의 · 강조가 남는다 -->
      <KeepAlive>
        <PgxDefine v-if="!isOci && pgxPart === 'define'" :key="`${pgData}-define`" :set-id="pgData" />
        <PgxExplore v-else-if="!isOci && pgxPart === 'explore'" :key="`${pgData}-explore`" :set-id="pgData" />
        <PgxAsk v-else-if="!isOci && pgxPart === 'ask'" :key="`${pgData}-ask`" :set-id="pgData" @define="set('define')" />
        <PgxCompare v-else-if="!isOci" :key="`${pgData}-pgq`" :set-id="pgData" />
      </KeepAlive>
    </div>

    <GraphRdf v-if="kind === 'rdf'" :part="rdfPart" @update:part="setRdfPart" />
  </div>
</template>
