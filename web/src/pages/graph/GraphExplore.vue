<script setup lang="ts">
/**
 * 그래프 탐색 — 2D 구성도(2026-12-25 부터 이것만). 포함 관계는 상자, 선은 "기댄다" 관계만, 부속은 접고, 프로젝트는 필터(`GraphMap2D` + `lib/graphMap.ts`).
 * 누를 때마다 SQL/PGQ 한 문장이 DB 에서 돈다 — 오른쪽 패널이 그 문장과 결과(이웃 표)를 보여 준다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { RotateCcw, Maximize, Radar, X, ArrowRight, ArrowLeft, MousePointerClick, Scan } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Toggle from '@/components/ui/Toggle.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import GraphMap2D from '@/components/demo/GraphMap2D.vue'
import { FAMILIES, buildMap } from '@/lib/graphMap'
import { fmtNum } from '@/lib/format'
import { MANAGED_LABEL, MANAGED_TONE, REL_LABEL, RULE_LABEL, projectColorVar, type EnvNode } from '@/lib/graph'
import { useGraphStore } from '@/stores/graph'

const g = useGraphStore()
const route = useRoute()
const router = useRouter()
const map2d = ref<InstanceType<typeof GraphMap2D> | null>(null)

// 전체를 한 번 읽어 두고(SQL/PGQ 한 문장), 프로젝트 필터와 부속 접힘은 화면에서
const project = ref('')               // '' = 전체
const showParts = ref(false)
const mapError = ref<string | null>(null)
async function ensureFull() { if (!g.fullLoaded) await g.full() }
const mapModel = computed(() => buildMap(g.nodeList, g.edges, { project: project.value, showParts: showParts.value }))
const projectOptions = computed(() => {
  const has = new Set(g.nodeList.filter((n) => n.kind === 'resource').map((n) => n.project))
  return [{ value: '', label: '전체' }, ...g.nodeList.filter((n) => n.kind === 'project' && has.has(n.project)).map((n) => ({ value: n.project, label: n.name }))]
})
const hops = ref('2')
const direction = ref<'in' | 'out'>('in')

// 생산성 › OCI 환경 모니터링의 [그래프] — `?source=…&focus=<노드 id>` 로 들어오면 그 출처로 바꾸고 그 리소스를 펼친다.
// 페이지가 KeepAlive 로 남아 있어 마운트는 처음 한 번뿐이다 — 주소를 지켜보다가 처리한다. 출처 바꾸기 → 시작 화면 → 펼치기를 한 줄로
// 이어야 한다: 따로 하면 늦게 끝난 시작 화면 읽기가 펼친 노드를 지운다. 그동안 아래의 출처 감시는 쉰다(navigating).
let navigating = false
watch(() => [route.path, route.query.focus, route.query.source], async () => {
  const focus = typeof route.query.focus === 'string' ? route.query.focus : ''
  const qs = route.query.source
  if (route.path !== '/graph' || (!focus && qs !== 'sample' && qs !== 'real')) return
  navigating = true
  try {
    await g.init()
    if (qs === 'sample' || qs === 'real') g.setSource(qs, false)      // 잠깐 넘어온 것 — 이 화면의 기본값(샘플)은 그대로 둔다
    await g.seed()
    await ensureFull()
    if (focus) await pick(focus)
  } finally { navigating = false }
  const { focus: _f, source: _s, ...rest } = route.query
  void router.replace({ query: rest })
}, { immediate: true })

onMounted(async () => {
  if (route.query.focus || route.query.source) return      // 위 감시가 처리한다
  await g.seed()
  await ensureFull()
})
watch(() => [g.source, g.mask], async () => { if (navigating) return; project.value = ''; await g.seed(); await ensureFull() })

const REL_COLOR: Record<string, string> = {
  USES: '--cat-1', ACL_ALLOWS: '--cat-2', IN_SUBNET: '--cat-3', IN_VCN: '--cat-3', PROTECTED_BY: '--cat-4', ATTACHED_TO: '--cat-7',
  MANAGED_BY: '--cat-5', IN_VAULT: '--cat-6', GRANTS_ACCESS: '--cat-6', IN_COMPARTMENT: '--graph-dim', BELONGS_TO: '--graph-dim',
}
const colorVar = (n: EnvNode) => projectColorVar(g.projectKeys, n.project)

async function pick(id: string) {
  await g.expand(id)
  // 접힌 부속을 골랐으면(이웃 목록 · 주소의 focus) 펼쳐서 구성도에 보이게 한다
  if (g.selectedId === id && g.center?.kind === 'resource' && !project.value && !mapModel.value.nodes.some((n) => n.id === id)) showParts.value = true
}
async function reset() {
  g.clearImpact()
  project.value = ''; showParts.value = false
  await ensureFull()
  setTimeout(() => map2d.value?.fit(), 100)
}
async function impact() { await g.showImpact(Number(hops.value), direction.value) }

const c = computed(() => g.center)
const outs = computed(() => g.neighbors.filter((n) => n.direction === 'OUT'))
const ins = computed(() => g.neighbors.filter((n) => n.direction === 'IN'))
const members = computed(() => (c.value?.kind === 'project' ? g.nodeList.filter((n) => n.kind === 'resource' && n.project === c.value!.project) : []))
const bindText = computed(() => Object.entries(g.lastQuery?.binds ?? {}).map(([k, v]) => `:${k} = '${v}'`).join(' · '))
const impactByHop = computed(() => {
  const out: Record<number, EnvNode[]> = {}
  for (const n of g.impact?.list ?? []) (out[n.hops ?? 1] ??= []).push(n)
  return Object.entries(out).map(([h, list]) => ({ hop: Number(h), list }))
})
</script>

<template>
  <div class="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_400px] gap-5 items-start">
    <!-- 왼쪽: 2D 구성도 -->
    <Card title="그래프 탐색" subtitle="2D 구성도" :icon="Scan">
      <template #actions>
        <Button variant="secondary" size="sm" title="전체가 보이게" @click="map2d?.fit()"><Maximize :size="13" :stroke-width="1.75" /> 맞춤</Button>
        <Button variant="ghost" size="sm" :busy="g.busy === 'seed'" title="필터 해제" @click="reset"><RotateCcw :size="13" :stroke-width="1.75" /> 처음으로</Button>
      </template>

      <div class="flex flex-wrap items-center gap-x-4 gap-y-2 mb-3 text-xs" style="color: var(--text-muted);">
        <span class="inline-flex flex-wrap items-center gap-2">프로젝트
          <Segmented size="sm" :options="projectOptions" v-model="project" />
        </span>
        <Toggle v-model="showParts" label="부속 리소스 표시" hint="라우트 테이블 · 게이트웨이 · 보안 목록 · 공인 IP · 시크릿" />
        <span class="flex-1"></span>
        <span>리소스 {{ fmtNum(mapModel.stats.shown) }} · 선 {{ fmtNum(mapModel.stats.depend) }} · 상자에 담긴 것 {{ fmtNum(mapModel.stats.boxed) }} · 접힌 부속 {{ fmtNum(mapModel.stats.folded) }}</span>
        <span v-if="project && mapModel.stats.borrowed">점선 테두리 = 다른 프로젝트 {{ mapModel.stats.borrowed }}건</span>
      </div>

      <ErrorBox class="mb-3" :message="g.lastError"><Button size="sm" variant="ghost" :busy="g.busy === 'seed'" @click="g.seed(true)">다시 조회</Button></ErrorBox>
      <div v-if="mapError" class="px-3 py-2.5 rounded-md text-sm mb-3" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">{{ mapError }}</div>
      <GraphMap2D ref="map2d" :model="mapModel" :selected-id="g.selectedId" :highlight="g.impact?.ids ?? null" :height="620"
        @node-click="pick" @summary-click="showParts = true" @failed="(m: string) => mapError = m" />
      <div class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs" style="color: var(--text-secondary);">
        <span style="color: var(--text-muted);">색 = 종류</span>
        <span v-for="f in FAMILIES" :key="f.key" class="inline-flex items-center gap-1.5"><span class="inline-block w-2.5 h-2.5 rounded-sm" :style="{ background: `var(${f.colorVar})` }"></span>{{ f.label }}</span>
        <span style="color: var(--text-muted);">· 굵은 테두리 = 켜짐 · 점선 칸 = 접힌 부속</span>
      </div>
      <div class="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs" style="color: var(--text-secondary);">
        <span style="color: var(--text-muted);">선 = 의존 관계(화살표: 의존하는 쪽 → 의존 대상)</span>
        <span class="inline-flex items-center gap-1.5"><span class="inline-block w-4 h-[2px]" style="background: var(--text-primary);"></span>쓴다</span>
        <span class="inline-flex items-center gap-1.5"><span class="inline-block w-4" style="border-top: 2px dashed var(--cat-2);"></span>접속 허용</span>
        <span class="inline-flex items-center gap-1.5"><span class="inline-block w-4" style="border-top: 2px dashed var(--cat-4);"></span>권한 부여</span>
        <span class="inline-flex items-center gap-1.5"><span class="inline-block w-4" style="border-top: 2px dotted var(--cat-7);"></span>관리</span>
        <span style="color: var(--text-muted);">· 포함 · 부착 관계 = 상자 · 접힘</span>
      </div>
    </Card>

    <!-- 오른쪽: 고른 노드 · 실행한 SQL/PGQ -->
    <div class="flex flex-col gap-5">
      <Card title="실행한 SQL/PGQ" :subtitle="g.lastQuery ? g.lastQuery.title : '노드 선택 전'" compact>
        <template v-if="g.lastQuery">
          <SqlBlock :code="g.lastQuery.sql" label="SQL/PGQ" badge="GRAPH_TABLE" :elapsed-ms="g.lastQuery.elapsedMs" max-height="230px" />
          <div class="mt-1.5 text-xs flex flex-wrap gap-x-3" style="color: var(--text-muted);">
            <span>{{ fmtNum(g.lastQuery.rows) }}건</span><span v-if="bindText" class="font-mono">{{ bindText }}</span><span>이번 탐색 {{ g.queryLog.length }}번째</span>
          </div>
        </template>
      </Card>

      <Card :title="c ? c.name : '고른 노드'" :subtitle="c ? (c.kind === 'project' ? '프로젝트' : `${c.type} · ${c.compartment ?? ''}`) : undefined" compact>
        <EmptyState v-if="!c" :icon="MousePointerClick" title="노드 선택" desc="속성 · 관계 · 영향 범위" compact />
        <div v-else class="flex flex-col gap-3 text-sm">
          <div v-if="c.kind === 'resource'" class="flex flex-wrap items-center gap-1.5">
            <Badge :tone="c.running ? 'positive' : 'default'">{{ c.state }}</Badge>
            <Badge :tone="MANAGED_TONE[c.managed_kind ?? 'manual']" :title="c.managed_by ?? ''">{{ MANAGED_LABEL[c.managed_kind ?? 'manual'] }}</Badge>
            <span class="inline-flex items-center gap-1 text-xs" style="color: var(--text-secondary);"><span class="inline-block w-2.5 h-2.5 rounded-full" :style="{ background: `var(${colorVar(c)})` }"></span>{{ c.project }}</span>
            <Badge v-for="(f, i) in c.findings" :key="i" :tone="f.severity === 'WARN' ? 'negative' : 'default'" :title="f.message">{{ RULE_LABEL[f.rule_key] ?? f.rule_key }}</Badge>
          </div>
          <div v-if="c.kind === 'resource'" class="text-xs font-mono break-all" style="color: var(--text-muted);">{{ c.ocid }}</div>
          <ul v-if="c.findings?.length" class="m-0 pl-4 text-xs flex flex-col gap-0.5" style="color: var(--text-secondary);"><li v-for="(f, i) in c.findings" :key="i">{{ f.message }}</li></ul>

          <!-- 영향 범위 -->
          <div class="rounded-md p-2.5 flex flex-col gap-2" style="background: var(--bg-surface); border: 1px solid var(--border-default);">
            <div class="flex flex-wrap items-center gap-2">
              <Segmented size="sm" :options="[{ value: 'in', label: '영향 대상(역방향)', hint: '이 노드를 삭제하면 영향받는 리소스' }, { value: 'out', label: '의존 대상(정방향)', hint: '이 노드가 의존하는 리소스' }]" :model-value="direction" @update:model-value="(v: string) => direction = v as 'in' | 'out'" />
              <Segmented size="sm" :options="[{ value: '1', label: '1단계' }, { value: '2', label: '2단계' }, { value: '3', label: '3단계' }]" v-model="hops" />
            </div>
            <div class="flex items-center gap-2">
              <Button size="sm" :busy="g.busy === 'impact'" @click="impact"><Radar :size="13" :stroke-width="1.75" /> 영향 범위 보기</Button>
              <Button v-if="g.impact" variant="ghost" size="sm" @click="g.clearImpact()"><X :size="13" :stroke-width="1.75" /> 강조 해제</Button>
            </div>
            <div v-if="g.impact" class="text-xs" style="color: var(--text-secondary);">
              {{ g.impact.direction === 'in' ? '영향 대상' : '의존 대상' }} <strong style="color: var(--text-primary);">{{ g.impact.list.length }}건</strong> ({{ g.impact.hops }}단계까지) — 「{{ g.impact.originName }}」
              <div v-for="h in impactByHop" :key="h.hop" class="mt-1"><span style="color: var(--text-muted);">{{ h.hop }}단계</span>
                <button v-for="n in h.list" :key="n.id" type="button" class="chip" :title="`${n.type} · ${n.project}`" @click="pick(n.id)">{{ n.name }}</button>
              </div>
              <div v-if="!g.impact.list.length" class="mt-1" style="color: var(--text-muted);">0건</div>
            </div>
          </div>

          <!-- 이웃 -->
          <template v-if="c.kind === 'resource'">
            <div v-for="grp in [{ t: '나가는 관계(의존 대상)', list: outs, icon: ArrowRight }, { t: '들어오는 관계(영향 대상)', list: ins, icon: ArrowLeft }]" :key="grp.t">
              <div class="text-xs mb-1 flex items-center gap-1" style="color: var(--text-muted);"><component :is="grp.icon" :size="12" :stroke-width="2" /> {{ grp.t }} · {{ grp.list.length }}</div>
              <button v-for="n in grp.list" :key="n.direction + n.id + n.rel_type" type="button" class="nb" @click="pick(n.id)">
                <span class="font-mono text-[11px] shrink-0" :style="{ color: `var(${REL_COLOR[n.rel_type] ?? '--cat-7'})` }" :title="REL_LABEL[n.rel_type]">{{ n.rel_type }}</span>
                <span class="min-w-0 flex-1 truncate" style="color: var(--text-primary);">{{ n.name }}</span>
                <span class="text-[11px] shrink-0" style="color: var(--text-muted);">{{ n.type }}<template v-if="n.rel_source === 'curated'"> · 수동 정의</template></span>
              </button>
              <div v-if="!grp.list.length" class="text-xs pl-4" style="color: var(--text-muted);">없음</div>
            </div>
          </template>
          <div v-else>
            <div class="text-xs mb-1" style="color: var(--text-muted);">소속 리소스 · {{ members.length }}</div>
            <button v-for="n in members" :key="n.id" type="button" class="nb" @click="pick(n.id)">
              <span class="inline-block w-2 h-2 rounded-full shrink-0" :style="{ background: n.running ? 'var(--accent-positive)' : 'var(--border-strong)' }"></span>
              <span class="min-w-0 flex-1 truncate" style="color: var(--text-primary);">{{ n.name }}</span>
              <span class="text-[11px] shrink-0" style="color: var(--text-muted);">{{ n.type }}</span>
            </button>
          </div>
        </div>
      </Card>
    </div>
  </div>
</template>

<style scoped>
.nb { display: flex; align-items: center; gap: 8px; width: 100%; padding: 5px 8px; border: 0; border-radius: var(--radius-control); background: transparent; font-size: 13px; text-align: left; }
.nb:hover { background: var(--bg-hover); }
.chip { margin: 2px 0 0 6px; padding: 1px 7px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-primary); font-size: 11px; }
.chip:hover { border-color: var(--accent-primary); }
</style>
