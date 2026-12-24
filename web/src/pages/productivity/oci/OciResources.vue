<script setup lang="ts">
/**
 * OCI 환경 모니터링 › 리소스 — 프로젝트 → 컴파트먼트 → 리소스 목록 (요청서 화면 2). 옛 Property Graph 「현황」 의 아랫부분 (2026-11-30).
 * 필터(프로젝트·종류·관리 주체·상태·글자), 관리 주체 배지, 태그(Purpose·AutoStop·ExpiryDate) 와 누락. 행을 누르면 OCID·details 를 펼친다.
 * 필터 값은 스토어에 있다 — 「현황」 의 프로젝트 행을 누르면 그 프로젝트로 걸러져 여기로 온다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Boxes, Orbit, Search, ChevronRight, ChevronDown } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import OciQueries from './OciQueries.vue'
import { fmtDateTime, fmtNum } from '@/lib/format'
import { MANAGED_LABEL, MANAGED_TONE, RULE_LABEL, projectColorVar, type EnvNode } from '@/lib/graph'
import { useOciMonStore } from '@/stores/ocimon'

const emit = defineEmits<{ explore: [string] }>()
const o = useOciMonStore()
onMounted(() => { void o.loadStatus() })
watch(() => [o.source, o.mask], () => { void o.loadStatus() })

const f = o.filter
const items = computed(() => o.resources?.items ?? [])
const all = (what: string) => ({ value: '', label: `${what}: 전체` })
const uniq = (xs: (string | null | undefined)[]) => [...new Set(xs.filter((x): x is string => !!x))].sort()
const projectOptions = computed(() => [all('프로젝트'), ...(o.overview?.projects ?? []).map((p) => ({ value: p.project_key, label: `${p.name} (${p.resources})` }))])
const typeOptions = computed(() => [all('종류'), ...uniq(items.value.map((i) => i.type)).map((t) => ({ value: t, label: t }))])
const managedOptions = computed(() => [all('관리 주체'), ...uniq(items.value.map((i) => i.managed_kind)).map((k) => ({ value: k, label: MANAGED_LABEL[k] ?? k }))])
const stateOptions = [all('상태'), { value: 'running', label: '켜져 있음' }, { value: 'finding', label: '점검에 걸림' }, { value: 'notag', label: 'Purpose 없음' }]

const filtered = computed(() => {
  const t = f.text.trim().toLowerCase()
  return items.value.filter((i) =>
    (f.showSystem || f.managed === 'system' || f.project === 'system' || i.managed_kind !== 'system')
    && (!f.project || i.project === f.project)
    && (!f.type || i.type === f.type)
    && (!f.managed || i.managed_kind === f.managed)
    && (f.state !== 'running' || i.running)
    && (f.state !== 'finding' || (i.findings?.length ?? 0) > 0)
    && (f.state !== 'notag' || (i.missing_tags?.length ?? 0) > 0)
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
  const order = o.projectKeys
  return [...by.values()].sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key))
})
const closed = ref<Set<string>>(new Set())
function toggle(key: string) { const s = new Set(closed.value); if (s.has(key)) s.delete(key); else s.add(key); closed.value = s }
const opened = ref<string | null>(null)
const color = (key: string) => `var(${projectColorVar(o.projectKeys, key)})`
const detailText = (d: unknown) => (d && typeof d === 'object' && Object.keys(d as object).length ? JSON.stringify(d, null, 2) : '')
</script>

<template>
  <div class="flex flex-col gap-5">
    <ErrorBox :message="o.lastError"><Button size="sm" variant="ghost" :busy="o.busy === 'status'" @click="o.loadStatus(true)">다시 조회</Button></ErrorBox>
    <LoadingBlock v-if="!o.resources && o.busy === 'status'" label="조회 중" />

    <Card v-if="o.resources" title="리소스 목록" :subtitle="`프로젝트 → 컴파트먼트 → 리소스 · ${fmtNum(filtered.length)} / ${fmtNum(items.length)}건`" :icon="Boxes">
      <template #actions><Badge v-if="o.resources.truncated" tone="warm">상위 {{ fmtNum(o.resources.limit) }}건</Badge></template>
      <div class="flex flex-wrap items-center gap-2 mb-3">
        <div class="w-[190px]"><SearchableSelect v-model="f.project" :options="projectOptions" :searchable="false" placeholder="프로젝트" /></div>
        <div class="w-[190px]"><SearchableSelect v-model="f.type" :options="typeOptions" placeholder="종류" /></div>
        <div class="w-[140px]"><SearchableSelect v-model="f.managed" :options="managedOptions" :searchable="false" placeholder="관리 주체" /></div>
        <div class="w-[150px]"><SearchableSelect v-model="f.state" :options="stateOptions" :searchable="false" placeholder="상태" /></div>
        <label class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-sm flex-1 min-w-[180px]" style="border: 1px solid var(--border-default); background: var(--bg-surface);">
          <Search :size="14" :stroke-width="1.75" style="color: var(--text-muted);" />
          <input v-model="f.text" type="text" placeholder="이름 · 종류 · 컴파트먼트" class="flex-1 bg-transparent outline-none border-0 text-sm" style="color: var(--text-primary);" />
        </label>
        <label class="inline-flex items-center gap-1.5 text-xs" style="color: var(--text-secondary);"><input v-model="f.showSystem" type="checkbox" /> 자동 생성 포함</label>
      </div>

      <EmptyState v-if="!filtered.length" title="조건에 맞는 리소스 없음" compact />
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
                <td class="pl-6 pr-2 py-1.5"><span class="inline-block w-2 h-2 rounded-full mr-2 align-middle" :title="r.running ? '켜져 있음' : ''" :style="{ background: r.running ? 'var(--accent-positive)' : 'var(--border-strong)' }"></span><button type="button" class="namebtn" :aria-expanded="opened === r.id" @click.stop="opened = opened === r.id ? null : r.id">{{ r.name }}</button></td>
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
                <td class="px-2 py-1.5"><span class="inline-flex flex-wrap gap-1"><Badge v-for="(x, i) in r.findings" :key="i" :tone="x.severity === 'WARN' ? 'negative' : 'default'">{{ RULE_LABEL[x.rule_key] ?? x.rule_key }}</Badge></span></td>
                <td class="px-2 py-1.5 text-right"><Button variant="ghost" size="sm" title="Property Graph 에서 보기" @click.stop="emit('explore', r.id)"><Orbit :size="13" :stroke-width="1.75" /></Button></td>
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
      <div class="mt-3"><OciQueries :queries="o.resources.queries" :elapsed-ms="o.resources.elapsed_ms" /></div>
    </Card>
  </div>
</template>

<style scoped>
.row:hover { background: var(--bg-hover); }
.namebtn { border: 0; background: transparent; padding: 0; color: var(--text-primary); cursor: pointer; text-align: left; }
.namebtn:hover, .namebtn:focus-visible { color: var(--accent-primary); text-decoration: underline; }
</style>
