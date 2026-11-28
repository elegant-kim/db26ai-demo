<script setup lang="ts">
/**
 * 현황 — "무엇이 켜져 있나 · 무엇이 남았나" 를 그래프 없이 바로 본다(요청서 화면 요구 1·2).
 * 위: 요약 카드 → 점검 결과 → 아래: 프로젝트 → 컴파트먼트 → 리소스 목록(필터, 관리 주체 배지, 태그 누락).
 * 리소스나 점검 항목의 [그래프] 를 누르면 「그래프 탐색」 으로 넘어가 그 노드를 펼친다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Boxes, Power, Wrench, ShieldAlert, History, Share2, Orbit, Search, ChevronRight, ChevronDown, RefreshCw } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Stat from '@/components/ui/Stat.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { fmtDateTime, fmtNum } from '@/lib/format'
import { MANAGED_LABEL, MANAGED_TONE, RULE_LABEL, projectColorVar, type EnvNode } from '@/lib/graph'
import { useGraphStore } from '@/stores/graph'

const emit = defineEmits<{ explore: [string] }>()
const g = useGraphStore()
onMounted(() => { void g.loadStatus() })
watch(() => [g.source, g.mask], () => { void g.loadStatus() })

const o = computed(() => g.overview)
const items = computed(() => g.resources?.items ?? [])
const changeText = computed(() => {
  const c = o.value?.changes ?? {}
  const n = (c.CREATED ?? 0) + (c.UPDATED ?? 0) + (c.DELETED ?? 0)
  return { n, hint: n ? `생김 ${c.CREATED ?? 0} · 바뀜 ${c.UPDATED ?? 0} · 지워짐 ${c.DELETED ?? 0}` : (o.value?.run && o.value.run.runs < 2 ? '수집이 한 번뿐입니다' : '변경 없음') }
})

// ── 필터 ──
const fProject = ref('')
const fType = ref('')
const fManaged = ref('')
const fState = ref('')
const fText = ref('')
const showSystem = ref(false)
const all = (what: string) => ({ value: '', label: `${what}: 전체` })
const uniq = (xs: (string | null | undefined)[]) => [...new Set(xs.filter((x): x is string => !!x))].sort()
const projectOptions = computed(() => [all('프로젝트'), ...(o.value?.projects ?? []).map((p) => ({ value: p.project_key, label: `${p.name} (${p.resources})` }))])
const typeOptions = computed(() => [all('종류'), ...uniq(items.value.map((i) => i.type)).map((t) => ({ value: t, label: t }))])
const managedOptions = computed(() => [all('관리 주체'), ...uniq(items.value.map((i) => i.managed_kind)).map((k) => ({ value: k, label: MANAGED_LABEL[k] ?? k }))])
const stateOptions = [all('상태'), { value: 'running', label: '켜져 있음' }, { value: 'finding', label: '점검에 걸림' }, { value: 'notag', label: 'Purpose 없음' }]

const filtered = computed(() => {
  const t = fText.value.trim().toLowerCase()
  return items.value.filter((i) =>
    (showSystem.value || fManaged.value === 'system' || fProject.value === 'system' || i.managed_kind !== 'system')
    && (!fProject.value || i.project === fProject.value)
    && (!fType.value || i.type === fType.value)
    && (!fManaged.value || i.managed_kind === fManaged.value)
    && (fState.value !== 'running' || i.running)
    && (fState.value !== 'finding' || (i.findings?.length ?? 0) > 0)
    && (fState.value !== 'notag' || (i.missing_tags?.length ?? 0) > 0)
    && (!t || [i.name, i.type, i.compartment, i.ocid].some((v) => String(v ?? '').toLowerCase().includes(t))))
})
// 프로젝트 → 컴파트먼트 → 리소스
const groups = computed(() => {
  const by = new Map<string, { key: string; name: string; comps: Map<string, EnvNode[]>; count: number; running: number }>()
  for (const i of filtered.value) {
    let p = by.get(i.project)
    if (!p) { p = { key: i.project, name: i.project_name ?? i.project, comps: new Map(), count: 0, running: 0 }; by.set(i.project, p) }
    const c = i.compartment ?? '(컴파트먼트 없음)'
    if (!p.comps.has(c)) p.comps.set(c, [])
    p.comps.get(c)!.push(i)
    p.count++; if (i.running) p.running++
  }
  const order = g.projectKeys
  return [...by.values()].sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key))
})
const closed = ref<Set<string>>(new Set())
function toggle(key: string) { const s = new Set(closed.value); if (s.has(key)) s.delete(key); else s.add(key); closed.value = s }
const opened = ref<string | null>(null)
const color = (key: string) => `var(${projectColorVar(g.projectKeys, key)})`
const detailText = (d: unknown) => (d && typeof d === 'object' && Object.keys(d as object).length ? JSON.stringify(d, null, 2) : '')
</script>

<template>
  <div class="flex flex-col gap-5">
    <div v-if="g.lastError" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ g.lastError }}</div>
    <LoadingBlock v-if="!o && g.busy === 'status'" label="환경 현황을 읽는 중…" />

    <template v-if="o">
      <!-- 마지막 수집 -->
      <div class="flex flex-wrap items-center gap-2 text-sm" style="color: var(--text-secondary);">
        <template v-if="o.run">
          <span>마지막 수집 <strong style="color: var(--text-primary);">{{ fmtDateTime(o.run.collected_at) }}</strong> · 회차 {{ o.run.run_id }} · 범위 <span class="font-mono text-xs">{{ o.run.scope_root }}</span></span>
          <span v-if="o.run.note" style="color: var(--text-muted);">— {{ o.run.note }}</span>
        </template>
        <span v-else>수집 기록이 없습니다.</span>
        <Badge v-if="o.masked" tone="info">가림 켜짐</Badge>
        <span class="flex-1"></span>
        <Button variant="ghost" size="sm" :busy="g.busy === 'status'" @click="g.loadStatus(true)"><RefreshCw :size="13" :stroke-width="1.75" /> 다시 읽기</Button>
      </div>

      <!-- 요약 -->
      <div class="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
        <Stat label="리소스" :value="fmtNum(o.totals.resources)" :hint="`${o.totals.types}종 · 프로젝트 ${o.projects.length}`" :icon="Boxes" />
        <Stat label="켜져 있음" :value="fmtNum(o.totals.running)" :hint="`VM ${o.totals.running_vm} · DB ${o.totals.running_db}`" :tone="o.totals.running ? 'warm' : 'default'" :icon="Power" />
        <Stat label="코드 밖(수작업)" :value="fmtNum(o.totals.unmanaged)" :hint="`자동 생성 ${o.totals.auto_created}개는 따로`" :tone="o.totals.unmanaged ? 'warm' : 'positive'" :icon="Wrench" />
        <Stat label="점검 결과" :value="fmtNum(o.findings.total)" :hint="`주의 ${o.findings.warn} · 참고 ${o.findings.total - o.findings.warn}`" :tone="o.findings.warn ? 'negative' : 'positive'" :icon="ShieldAlert" />
        <Stat label="지난 수집 대비 변경" :value="fmtNum(changeText.n)" :hint="changeText.hint" :icon="History" />
        <Stat label="관계" :value="fmtNum(o.relations.total)" :hint="`${o.relations.by_type.length}종 — 그래프의 간선`" :icon="Share2" />
      </div>

      <div class="grid grid-cols-1 xl:grid-cols-5 gap-5">
        <!-- 프로젝트별 -->
        <Card title="프로젝트별" subtitle="누가 무엇을 얼마나 쓰나" class="xl:col-span-2">
          <table class="w-full text-sm" style="border-collapse: collapse;">
            <thead><tr class="text-xs text-left" style="color: var(--text-muted);"><th class="py-1.5 font-medium">프로젝트</th><th class="py-1.5 font-medium text-right">리소스</th><th class="py-1.5 font-medium text-right">켜짐</th><th class="py-1.5 font-medium text-right">수작업</th></tr></thead>
            <tbody>
              <tr v-for="p in o.projects" :key="p.project_key" class="cursor-pointer" style="border-top: 1px solid var(--border-default);" :title="p.description ?? ''" @click="fProject = fProject === p.project_key ? '' : p.project_key">
                <td class="py-1.5"><span class="inline-block w-2.5 h-2.5 rounded-full mr-2 align-middle" :style="{ background: color(p.project_key) }"></span><span :style="{ color: 'var(--text-primary)', fontWeight: fProject === p.project_key ? 600 : 400 }">{{ p.name }}</span>
                  <span class="ml-1.5 font-mono text-xs" style="color: var(--text-muted);">{{ p.project_key }}</span></td>
                <td class="py-1.5 text-right tabular-nums">{{ p.resources }}</td>
                <td class="py-1.5 text-right tabular-nums" :style="{ color: p.running ? 'var(--accent-warm)' : 'var(--text-muted)' }">{{ p.running }}</td>
                <td class="py-1.5 text-right tabular-nums" :style="{ color: p.unmanaged ? 'var(--accent-warm)' : 'var(--text-muted)' }">{{ p.unmanaged }}</td>
              </tr>
            </tbody>
          </table>
          <div class="mt-3"><SqlBlock :code="o.sql_executed" label="이 표의 SQL" max-height="150px" :elapsed-ms="o.elapsed_ms" /></div>
        </Card>

        <!-- 점검 결과 -->
        <Card title="점검 결과" :subtitle="`수집할 때마다 다시 계산 — 주의 ${o.findings.warn}건이 먼저`" :icon="ShieldAlert" class="xl:col-span-3">
          <EmptyState v-if="!o.findings.items.length" title="걸린 것이 없습니다" compact />
          <ul v-else class="m-0 p-0 list-none flex flex-col" style="max-height: 330px; overflow: auto;">
            <li v-for="(f, i) in o.findings.items" :key="i" class="flex items-start gap-2 py-2 text-sm" :style="{ borderTop: i ? '1px solid var(--border-default)' : 'none' }">
              <Badge :tone="f.severity === 'WARN' ? 'negative' : 'default'">{{ RULE_LABEL[f.rule_key] ?? f.rule_key }}</Badge>
              <div class="min-w-0 flex-1">
                <div><strong style="color: var(--text-primary);">{{ f.name }}</strong> <span class="text-xs" style="color: var(--text-muted);">{{ f.type }} · {{ f.project }}</span></div>
                <div style="color: var(--text-secondary);">{{ f.message }}</div>
              </div>
              <Button variant="ghost" size="sm" title="그래프에서 이 리소스의 관계를 본다" @click="emit('explore', f.node_id)"><Orbit :size="13" :stroke-width="1.75" /> 그래프</Button>
            </li>
          </ul>
        </Card>
      </div>

      <!-- 목록 -->
      <Card title="리소스 목록" :subtitle="`프로젝트 → 컴파트먼트 → 리소스 · ${fmtNum(filtered.length)} / ${fmtNum(items.length)}개`" :icon="Boxes">
        <div class="flex flex-wrap items-center gap-2 mb-3">
          <div class="w-[190px]"><SearchableSelect v-model="fProject" :options="projectOptions" :searchable="false" placeholder="프로젝트" /></div>
          <div class="w-[190px]"><SearchableSelect v-model="fType" :options="typeOptions" placeholder="종류" /></div>
          <div class="w-[140px]"><SearchableSelect v-model="fManaged" :options="managedOptions" :searchable="false" placeholder="관리 주체" /></div>
          <div class="w-[150px]"><SearchableSelect v-model="fState" :options="stateOptions" :searchable="false" placeholder="상태" /></div>
          <label class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-sm flex-1 min-w-[180px]" style="border: 1px solid var(--border-default); background: var(--bg-surface);">
            <Search :size="14" :stroke-width="1.75" style="color: var(--text-muted);" />
            <input v-model="fText" type="text" placeholder="이름 · 종류 · 컴파트먼트" class="flex-1 bg-transparent outline-none border-0 text-sm" style="color: var(--text-primary);" />
          </label>
          <label class="inline-flex items-center gap-1.5 text-xs" style="color: var(--text-secondary);"><input v-model="showSystem" type="checkbox" /> 자동 생성 포함</label>
        </div>

        <EmptyState v-if="!filtered.length" title="조건에 맞는 리소스가 없습니다" compact />
        <div v-for="p in groups" :key="p.key" class="mb-2 rounded-md overflow-hidden" style="border: 1px solid var(--border-default);">
          <button type="button" class="w-full flex items-center gap-2 px-3 py-2 text-sm text-left" style="background: var(--bg-surface); border: 0;" @click="toggle(p.key)">
            <component :is="closed.has(p.key) ? ChevronRight : ChevronDown" :size="14" :stroke-width="2" style="color: var(--text-muted);" />
            <span class="inline-block w-2.5 h-2.5 rounded-full" :style="{ background: color(p.key) }"></span>
            <strong style="color: var(--text-primary);">{{ p.name }}</strong>
            <span class="text-xs" style="color: var(--text-muted);">리소스 {{ p.count }} · 켜짐 {{ p.running }}</span>
          </button>
          <table v-if="!closed.has(p.key)" class="w-full text-sm" style="border-collapse: collapse;">
            <template v-for="[comp, rows] in p.comps" :key="comp">
              <tr><td colspan="7" class="px-3 pt-2 pb-1 text-xs font-mono" style="color: var(--text-muted); border-top: 1px solid var(--border-default);">{{ comp }} · {{ rows.length }}</td></tr>
              <template v-for="r in rows" :key="r.id">
                <tr class="cursor-pointer row" @click="opened = opened === r.id ? null : r.id">
                  <td class="pl-6 pr-2 py-1.5"><span class="inline-block w-2 h-2 rounded-full mr-2 align-middle" :title="r.running ? '켜져 있음' : ''" :style="{ background: r.running ? 'var(--accent-positive)' : 'var(--border-strong)' }"></span><span style="color: var(--text-primary);">{{ r.name }}</span></td>
                  <td class="px-2 py-1.5 text-xs" style="color: var(--text-secondary);">{{ r.type }}</td>
                  <td class="px-2 py-1.5 text-xs font-mono" style="color: var(--text-muted);">{{ r.state }}</td>
                  <td class="px-2 py-1.5"><Badge :tone="MANAGED_TONE[r.managed_kind ?? 'manual']" :title="r.managed_by ?? ''">{{ MANAGED_LABEL[r.managed_kind ?? 'manual'] }}</Badge></td>
                  <td class="px-2 py-1.5 text-xs">
                    <span v-if="r.tags?.purpose" style="color: var(--text-secondary);">{{ r.tags.purpose }}</span>
                    <Badge v-else-if="r.missing_tags?.length" tone="warm">Purpose 없음</Badge>
                    <span v-else style="color: var(--text-muted);">—</span>
                    <span v-if="r.tags?.auto_stop === 'true'" class="ml-1.5" style="color: var(--text-muted);" title="AutoStop=true">· 자동 중지</span>
                    <span v-if="r.tags?.expiry" class="ml-1.5" style="color: var(--text-muted);" title="ExpiryDate">· ~{{ r.tags.expiry }}</span>
                  </td>
                  <td class="px-2 py-1.5"><span class="inline-flex flex-wrap gap-1"><Badge v-for="(f, i) in r.findings" :key="i" :tone="f.severity === 'WARN' ? 'negative' : 'default'">{{ RULE_LABEL[f.rule_key] ?? f.rule_key }}</Badge></span></td>
                  <td class="px-2 py-1.5 text-right"><Button variant="ghost" size="sm" title="그래프에서 관계 보기" @click.stop="emit('explore', r.id)"><Orbit :size="13" :stroke-width="1.75" /></Button></td>
                </tr>
                <tr v-if="opened === r.id">
                  <td colspan="7" class="pl-6 pr-3 pb-3">
                    <div class="text-xs flex flex-wrap gap-x-5 gap-y-1 mb-2" style="color: var(--text-secondary);">
                      <span>OCID <span class="font-mono" style="color: var(--text-primary);">{{ r.ocid }}</span></span>
                      <span>관리 주체 <span class="font-mono">{{ r.managed_by }}</span></span>
                      <span v-if="r.created">생성 {{ fmtDateTime(r.created) }}</span>
                      <span v-if="r.tags?.owner">Owner {{ r.tags.owner }}</span>
                    </div>
                    <SqlBlock v-if="detailText(r.details)" :code="detailText(r.details)" lang="json" label="details" max-height="200px" />
                  </td>
                </tr>
              </template>
            </template>
          </table>
        </div>
      </Card>
    </template>
  </div>
</template>

<style scoped>
.row:hover { background: var(--bg-hover); }
</style>
