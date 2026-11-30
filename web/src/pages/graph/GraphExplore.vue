<script setup lang="ts">
/**
 * 그래프 탐색 — 3D 로 돌려 보다가(또는 2D 평면에서) 노드를 누르면 그 노드를 중심으로 이웃이 펼쳐진다.
 * 보기(3D/2D)는 데이터 출처(샘플/실제)와 따로 고른다 — 같은 데이터를 두 보기로 견줘야 무엇이 어색한지 가려진다(2026-11-30).
 * 고른 보기는 브라우저에 기억하고, `?view=2d|3d` 로 링크에서 정할 수 있다.
 * 누를 때마다 SQL/PGQ 한 문장이 DB 에서 돈다 — 오른쪽 패널이 그 문장과 결과(이웃 표)를 보여 준다.
 * 3D 는 탐색용, 정확히 읽는 것은 패널의 표다. WebGL 이 없으면 패널만으로 같은 탐색을 한다(이웃 이름을 눌러 이동).
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Orbit, RotateCcw, Maximize2, Radar, X, ArrowRight, ArrowLeft, MousePointerClick, Scan } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Toggle from '@/components/ui/Toggle.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Graph3D, { type G3Link, type G3Node } from '@/components/demo/Graph3D.vue'
import { fmtNum } from '@/lib/format'
import { MANAGED_LABEL, MANAGED_TONE, REL_LABEL, RULE_LABEL, projectColorVar, type EnvNode } from '@/lib/graph'
import { useGraphStore } from '@/stores/graph'

const g = useGraphStore()
const route = useRoute()
const g3 = ref<InstanceType<typeof Graph3D> | null>(null)
const unsupported = ref<string | null>(null)
const autoRotate = ref(true)
const VIEW_KEY = 'db26ai.graph.view'
function initialView(): '3d' | '2d' {
  const q = route.query.view
  if (q === '2d' || q === '3d') return q
  try { const s = localStorage.getItem(VIEW_KEY); if (s === '2d' || s === '3d') return s } catch { /* 저장소를 못 쓰는 환경 — 기본값으로 */ }
  return '3d'
}
const view = ref<'3d' | '2d'>(initialView())
function setView(v: string) {
  if (v !== '2d' && v !== '3d') return
  view.value = v
  try { localStorage.setItem(VIEW_KEY, v) } catch { /* noop */ }
  setTimeout(() => g3.value?.fit(), 1200)      // 그래프를 다시 띄운다(:key) — 자리를 잡은 뒤 전체가 보이게
}
const hops = ref('2')
const direction = ref<'in' | 'out'>('in')

onMounted(async () => {
  await g.seed()
  // `?run=1` — 시연·캡처용: 전체를 펼친 모습으로 시작한다 (설계서 05 §3.3)
  if (route.query.run !== undefined && g.nodeList.length <= 8) { await g.full(); setTimeout(() => g3.value?.fit(), 1800) }
})
watch(() => [g.source, g.mask], () => { void g.seed() })

// ── 그리기 규칙: 색 = 프로젝트, 크기 = 종류의 무게, 선 색 = 관계 종류 ──
const BIG = new Set(['Vcn', 'AutonomousDatabase', 'Instance', 'Vault', 'LoadBalancer', 'OrmStack'])
const REL_COLOR: Record<string, string> = {
  USES: '--cat-1', ACL_ALLOWS: '--cat-2', IN_SUBNET: '--cat-3', IN_VCN: '--cat-3', PROTECTED_BY: '--cat-4', ATTACHED_TO: '--cat-7',
  MANAGED_BY: '--cat-5', IN_VAULT: '--cat-6', GRANTS_ACCESS: '--cat-6', IN_COMPARTMENT: '--graph-dim', BELONGS_TO: '--graph-dim',
}
const colorVar = (n: EnvNode) => projectColorVar(g.projectKeys, n.project)
const g3nodes = computed<G3Node[]>(() => g.nodeList.map((n) => ({
  id: n.id, label: n.kind === 'project' ? `${n.name}${n.count ? ` (${n.count})` : ''}` : n.name,
  colorVar: colorVar(n), size: n.kind === 'project' ? 9 : (BIG.has(n.type ?? '') ? 3 : 1.2), emphasis: n.kind === 'project',
  homeId: n.kind === 'resource' ? `p:${n.project}` : undefined,
})))
const g3links = computed<G3Link[]>(() => g.edges.map((e) => ({
  source: e.source, target: e.target, colorVar: REL_COLOR[e.type] ?? '--cat-7', faint: e.kind === 'belongs_to',
  label: e.kind === 'belongs_to' ? '' : `${e.type} — ${REL_LABEL[e.type] ?? ''}${e.note ? ` · ${e.note}` : ''}`,
})))
const usedRels = computed(() => [...new Set(g.edges.filter((e) => e.kind === 'relates').map((e) => e.type))].sort())
const projects = computed(() => g.nodeList.filter((n) => n.kind === 'project'))

async function pick(id: string) {
  autoRotate.value = false
  await g.expand(id)
  setTimeout(() => g3.value?.flyTo(id), 60)
  setTimeout(() => g3.value?.flyTo(id, 700), 1500)      // 새 이웃이 붙으며 노드가 밀린다 — 자리를 잡은 뒤 한 번 더 맞춘다
}
async function reset() { g.clearImpact(); await g.seed(true); autoRotate.value = true; setTimeout(() => g3.value?.fit(), 900) }
async function showAll() { await g.full(); setTimeout(() => g3.value?.fit(), 1600) }
async function impact() { await g.showImpact(Number(hops.value), direction.value); setTimeout(() => g3.value?.fit(), 1400) }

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
    <!-- 왼쪽: 그래프 (3D 또는 2D) -->
    <Card title="그래프 탐색" :subtitle="view === '3d' ? '끌어서 돌리고 · 휠로 확대 · 노드를 누르면 그 노드를 중심으로 이웃이 펼쳐집니다' : '끌어서 옮기고 · 휠로 확대 · 노드를 누르면 그 노드를 중심으로 이웃이 펼쳐집니다'" :icon="view === '3d' ? Orbit : Scan">
      <template #actions>
        <Button variant="secondary" size="sm" :busy="g.busy === 'full'" title="모든 리소스와 관계를 한 번에" @click="showAll"><Maximize2 :size="13" :stroke-width="1.75" /> 전체 펼치기</Button>
        <Button variant="ghost" size="sm" :busy="g.busy === 'seed'" title="프로젝트만 남기고 처음부터" @click="reset"><RotateCcw :size="13" :stroke-width="1.75" /> 처음으로</Button>
      </template>

      <div class="flex flex-wrap items-center gap-x-4 gap-y-2 mb-3">
        <span class="inline-flex items-center gap-2 text-xs" style="color: var(--text-muted);">보기
          <Segmented size="sm" :options="[{ value: '3d', label: '3D 입체', hint: '지구본처럼 돌려 본다' }, { value: '2d', label: '2D 평면', hint: '같은 그래프를 평면에 펼친다 — 돌리지 않고 끌어서 옮긴다' }]" :model-value="view" @update:model-value="setView" />
        </span>
        <Toggle v-if="view === '3d'" v-model="autoRotate" label="자동 회전" />
        <Toggle v-model="g.includeSystem" label="자동 생성 포함" hint="OCI 가 자동으로 만든 리소스(VNIC·부트 볼륨·DNS) — 다음 펼치기부터 적용" />
        <Toggle v-model="g.includeCompartment" label="컴파트먼트 포함" hint="컴파트먼트 노드와 IN_COMPARTMENT 관계 — 모든 리소스가 이어져 그림이 뭉칩니다. 다음 펼치기부터 적용" />
        <span class="flex-1"></span>
        <span class="text-xs" style="color: var(--text-muted);">노드 {{ fmtNum(g.nodeList.length) }} · 간선 {{ fmtNum(g.edges.length) }}</span>
      </div>

      <div v-if="g.lastError" class="px-3 py-2 rounded-md text-sm mb-3" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ g.lastError }}</div>
      <div v-if="unsupported" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
        {{ unsupported }} 오른쪽 패널에서 이웃 이름을 눌러 같은 탐색을 할 수 있습니다 — 실행되는 SQL/PGQ 는 같습니다.
      </div>
      <Graph3D v-else ref="g3" :key="view" :dims="view === '2d' ? 2 : 3" :nodes="g3nodes" :links="g3links" :selected-id="g.selectedId" :highlight="g.impact?.ids ?? null" :anchor-id="g.anchorId"
        :auto-rotate="autoRotate" :height="620" @node-click="pick" @grab="autoRotate = false" @unsupported="(m: string) => unsupported = m" />

      <!-- 범례 -->
      <div class="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs" style="color: var(--text-secondary);">
        <span style="color: var(--text-muted);">색 = 프로젝트</span>
        <button v-for="p in projects" :key="p.id" type="button" class="inline-flex items-center gap-1.5 bg-transparent border-0 p-0 text-xs" style="color: var(--text-secondary);" :title="`「${p.name}」 펼치기`" @click="pick(p.id)">
          <span class="inline-block w-2.5 h-2.5 rounded-full" :style="{ background: `var(${colorVar(p)})` }"></span>{{ p.name }}
        </button>
      </div>
      <div v-if="usedRels.length" class="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs" style="color: var(--text-secondary);">
        <span style="color: var(--text-muted);">선 = 관계(화살표: 기대는 쪽 → 기댐을 받는 쪽)</span>
        <span v-for="r in usedRels" :key="r" class="inline-flex items-center gap-1.5" :title="REL_LABEL[r]"><span class="inline-block w-4 h-[3px] rounded" :style="{ background: `var(${REL_COLOR[r] ?? '--cat-7'})` }"></span><span class="font-mono">{{ r }}</span></span>
      </div>
    </Card>

    <!-- 오른쪽: 고른 노드 · 실행한 SQL/PGQ -->
    <div class="flex flex-col gap-5">
      <Card title="방금 실행한 SQL/PGQ" :subtitle="g.lastQuery ? g.lastQuery.title : '노드를 누르면 여기에 그 문장이 나옵니다'" compact>
        <template v-if="g.lastQuery">
          <SqlBlock :code="g.lastQuery.sql" label="SQL/PGQ" badge="GRAPH_TABLE" :elapsed-ms="g.lastQuery.elapsedMs" max-height="230px" />
          <div class="mt-1.5 text-xs flex flex-wrap gap-x-3" style="color: var(--text-muted);">
            <span>{{ fmtNum(g.lastQuery.rows) }}행</span><span v-if="bindText" class="font-mono">{{ bindText }}</span><span>이번 탐색에서 {{ g.queryLog.length }}번째 문장</span>
          </div>
        </template>
      </Card>

      <Card :title="c ? c.name : '고른 노드'" :subtitle="c ? (c.kind === 'project' ? '프로젝트' : `${c.type} · ${c.compartment ?? ''}`) : undefined" compact>
        <EmptyState v-if="!c" :icon="MousePointerClick" title="노드를 눌러 보세요" desc="프로젝트를 누르면 소속 리소스가, 리소스를 누르면 연결된 관계와 이웃이 펼쳐집니다." compact />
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
              <Segmented size="sm" :options="[{ value: 'in', label: '이것에 기대는 것', hint: '이 노드를 지우면 영향받는 쪽 — 들어오는 화살표를 거슬러 간다' }, { value: 'out', label: '이것이 기대는 것', hint: '이 노드가 의존하는 쪽 — 나가는 화살표를 따라간다' }]" :model-value="direction" @update:model-value="(v: string) => direction = v as 'in' | 'out'" />
              <Segmented size="sm" :options="[{ value: '1', label: '1단계' }, { value: '2', label: '2단계' }, { value: '3', label: '3단계' }]" v-model="hops" />
            </div>
            <div class="flex items-center gap-2">
              <Button size="sm" :busy="g.busy === 'impact'" @click="impact"><Radar :size="13" :stroke-width="1.75" /> 영향 범위 보기</Button>
              <Button v-if="g.impact" variant="ghost" size="sm" @click="g.clearImpact()"><X :size="13" :stroke-width="1.75" /> 강조 해제</Button>
            </div>
            <div v-if="g.impact" class="text-xs" style="color: var(--text-secondary);">
              「{{ g.impact.originName }}」 {{ g.impact.direction === 'in' ? '에 기대는' : '이 기대는' }} 리소스 <strong style="color: var(--text-primary);">{{ g.impact.list.length }}개</strong> ({{ g.impact.hops }}단계까지)
              <div v-for="h in impactByHop" :key="h.hop" class="mt-1"><span style="color: var(--text-muted);">{{ h.hop }}단계</span>
                <button v-for="n in h.list" :key="n.id" type="button" class="chip" :title="`${n.type} · ${n.project}`" @click="pick(n.id)">{{ n.name }}</button>
              </div>
              <div v-if="!g.impact.list.length" class="mt-1" style="color: var(--text-muted);">해당 방향으로 이어진 리소스가 없습니다.</div>
            </div>
          </div>

          <!-- 이웃 -->
          <template v-if="c.kind === 'resource'">
            <div v-for="grp in [{ t: '나가는 관계 — 이것이 기대는 것', list: outs, icon: ArrowRight }, { t: '들어오는 관계 — 이것에 기대는 것', list: ins, icon: ArrowLeft }]" :key="grp.t">
              <div class="text-xs mb-1 flex items-center gap-1" style="color: var(--text-muted);"><component :is="grp.icon" :size="12" :stroke-width="2" /> {{ grp.t }} · {{ grp.list.length }}</div>
              <button v-for="n in grp.list" :key="n.direction + n.id + n.rel_type" type="button" class="nb" @click="pick(n.id)">
                <span class="font-mono text-[11px] shrink-0" :style="{ color: `var(${REL_COLOR[n.rel_type] ?? '--cat-7'})` }" :title="REL_LABEL[n.rel_type]">{{ n.rel_type }}</span>
                <span class="min-w-0 flex-1 truncate" style="color: var(--text-primary);">{{ n.name }}</span>
                <span class="text-[11px] shrink-0" style="color: var(--text-muted);">{{ n.type }}<template v-if="n.rel_source === 'curated'"> · 사람이 정의</template></span>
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
