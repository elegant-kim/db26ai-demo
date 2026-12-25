<script setup lang="ts">
/**
 * ③ Graph › RDF (2026-12-17, 설계 docs/design/09 6절) — 안쪽 나눔 `&part=define|explore|triples|infer|sparql`, 데이터 `&set=sample|<문서 세트>`.
 * 그래프 탐색(`explore`)은 기본 예제에만 있다. 나머지 나눔은 두 데이터가 같다(2026-12-24): 기본 예제(지어낸 가족 관계 — `rdf/Rdf*.vue`)와 라이브 데모의 문서 온톨로지(`rdf/Doc*.vue`,
 * 그래프가 있는 문서 세트마다 하나 — 목록과 이름은 LIVE_DEMO).
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AlertTriangle, ArrowUpRight, Share2 } from 'lucide-vue-next'
import Segmented from '@/components/demo/Segmented.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import { fmtNum } from '@/lib/format'
import { RDF_PARTS, RDF_SAMPLE_LABEL, type RdfPartId } from '@/lib/rdf'
import { useDocImpact } from '@/stores/docimpact'
import { useLiveStore } from '@/stores/live'
import { useRdfStore } from '@/stores/rdf'
import DocDefine from './rdf/DocDefine.vue'
import DocInfer from './rdf/DocInfer.vue'
import DocSparql from './rdf/DocSparql.vue'
import DocTriples from './rdf/DocTriples.vue'
import RdfDefine from './rdf/RdfDefine.vue'
import RdfExplore from './rdf/RdfExplore.vue'
import RdfTriples from './rdf/RdfTriples.vue'
import RdfInfer from './rdf/RdfInfer.vue'
import RdfSparql from './rdf/RdfSparql.vue'

const props = defineProps<{ part: RdfPartId }>()
const emit = defineEmits<{ (e: 'update:part', v: RdfPartId): void }>()
const r = useRdfStore()
const live = useLiveStore()
const route = useRoute()
const router = useRouter()
onMounted(() => { void r.load(); void live.load() })

// ── 데이터 — 주소의 `set` 을 따르고, 없으면 보던 것 그대로. 페이지가 뒤에 남아 있을 때 다른 메뉴의 주소는 듣지 않는다 ──
const SAMPLE = 'sample'
const wanted = ref(SAMPLE)
watch(() => [route.path, route.query.set] as const, ([p, v]) => { if (p === '/graph' && typeof v === 'string') wanted.value = v }, { immediate: true })
const demos = computed(() => live.demos.filter((d) => d.kind === 'docimpact' && d.space && d.graph))
const sets = computed(() => [{ value: SAMPLE, label: RDF_SAMPLE_LABEL }, ...demos.value.map((d) => ({ value: d.space!, label: `문서 온톨로지 — ${d.label}` }))])
const waiting = computed(() => wanted.value !== SAMPLE && !live.loaded)                        // 목록을 읽기 전 — 기본 예제를 잠깐 보였다가 바꾸지 않는다
const demo = computed(() => demos.value.find((d) => d.space === wanted.value) ?? null)
function choose(v: string) {
  wanted.value = v
  void router.replace({ query: { ...route.query, set: v, part: v !== SAMPLE && props.part === 'explore' ? 'define' : route.query.part } })
}
const parts = computed(() => RDF_PARTS.filter((t) => !demo.value || t.id !== 'explore').map((t) => ({ value: t.id, label: t.label })))
// 문서 온톨로지 세트를 주소로 `part=explore` 와 함께 열면 「정의」 로
watch(() => [demo.value, props.part, route.path, route.query.sub] as const, ([d, p, path, sub]) => {
  // 세트도 같이 적는다 — 고르기(choose)의 주소 바꾸기와 겹쳐도 세트가 사라지지 않게
  if (d && p === 'explore' && path === '/graph' && sub === 'rdf') void router.replace({ query: { ...route.query, set: d.space, part: 'define' } })
}, { immediate: true })

const doc = computed(() => (demo.value ? useDocImpact(demo.value.space!) : null))
watch(doc, (d) => { if (d && !d.graph) void d.loadGraph() }, { immediate: true })
const state = computed(() => doc.value?.graph ?? null)
const loaded = computed(() => (state.value?.graphs ?? []).reduce((n, g) => n + (g.triples || 0), 0))
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs" style="color: var(--text-muted);">
      <span>데이터</span>
      <Segmented size="sm" :options="sets" :model-value="demo ? wanted : SAMPLE" @update:model-value="choose" />
      <template v-if="demo">
        <template v-if="state">
          <span>적재 트리플 {{ fmtNum(loaded) }}건</span>
          <span>추론 {{ state.rulebase }} {{ state.inferred.exists ? `${fmtNum(state.inferred.triples)}건` : '없음' }}</span>
          <Badge v-if="state.graph_status !== 'READY'" tone="warm">{{ state.graph_status === 'BUILDING' ? '동기화 중' : '동기화 필요' }}</Badge>
        </template>
        <span class="flex-1"></span>
        <RouterLink :to="{ path: '/live', query: { demo: demo.key } }" class="inline-flex items-center gap-1" style="color: var(--accent-primary);">라이브 데모 <ArrowUpRight :size="13" :stroke-width="1.75" /></RouterLink>
      </template>
      <template v-else-if="r.meta">
        <span>{{ r.meta.desc }}</span>
        <template v-if="r.meta.ready">
          <span>원본 트리플 {{ fmtNum(r.meta.triples) }}건</span>
          <span v-for="i in r.meta.inferred" :key="i.rulebase">추론 {{ i.rulebase }} {{ i.exists ? `${fmtNum(i.triples)}건` : '없음' }}{{ i.exists && i.status !== 'VALID' ? ` (${i.status})` : '' }}</span>
        </template>
        <span v-else>미생성</span>
        <span v-if="!r.meta.sparql_ready" class="inline-flex items-center gap-1" style="color: var(--accent-warm);">
          <AlertTriangle :size="13" :stroke-width="1.75" /> DB Java 비활성 — SPARQL 실행 불가
        </span>
      </template>
    </div>

    <Segmented :options="parts" :model-value="part" @update:model-value="(v: string) => emit('update:part', v as RdfPartId)" />

    <!-- 문서 온톨로지 -->
    <LoadingBlock v-if="waiting" compact label="조회 중" />
    <template v-else-if="demo && doc">
      <ErrorBox v-if="doc.graphError && !state" :message="doc.graphError"><Button size="sm" variant="ghost" @click="doc.loadGraph()">다시 조회</Button></ErrorBox>
      <LoadingBlock v-else-if="!state" compact label="RDF 그래프 조회 중" />
      <DocDefine v-else-if="part === 'define' || part === 'explore'" :key="wanted" :store="doc" :state="state" />
      <EmptyState v-else-if="!state.ready" :icon="Share2" title="RDF 그래프 동기화 필요"><Button size="sm" @click="emit('update:part', 'define')">정의</Button></EmptyState>
      <KeepAlive v-else>
        <DocTriples v-if="part === 'triples'" :key="`t:${wanted}`" :space="wanted" :state="state" />
        <DocInfer v-else-if="part === 'infer'" :key="`i:${wanted}`" :space="wanted" :state="state" />
        <DocSparql v-else :key="`s:${wanted}`" :space="wanted" :state="state" />
      </KeepAlive>
    </template>

    <!-- 기본 예제 -->
    <ErrorBox v-else-if="r.error && !r.meta" :message="r.error"><Button size="sm" variant="ghost" @click="r.load(true)">다시 조회</Button></ErrorBox>
    <LoadingBlock v-else-if="!r.meta" compact label="조회 중" />
    <template v-else>
      <RdfDefine v-if="part === 'define'" />
      <EmptyState v-else-if="!r.meta.ready" :icon="Share2" title="예제 생성" desc="기본 예제 미생성">
        <Button size="sm" @click="emit('update:part', 'define')">정의</Button>
      </EmptyState>
      <KeepAlive v-else>
        <RdfExplore v-if="part === 'explore'" />
        <RdfTriples v-else-if="part === 'triples'" />
        <RdfInfer v-else-if="part === 'infer'" />
        <RdfSparql v-else />
      </KeepAlive>
    </template>
  </div>
</template>
