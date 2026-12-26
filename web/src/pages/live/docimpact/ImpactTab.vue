<script setup lang="ts">
/**
 * 영향도 분석 — 개정된 외부 규정 → 정비 대상 내규 → 개정안을 세 열로 잇는다. 분석하기 전에는 왼쪽만 있고, 실행하면 나머지가 채워진다.
 * 저장된 마지막 결과는 저절로 보이지 않고 [결과 조회] 로 연다 — 실행한 결과와 섞여 보이지 않게.
 * 주소: `&change=<개정 조항|all>` `&node=<내규 조항>` `&run=1`(바로 실행) `&part=order|conflicts`(아래 보조 정보). `node` · `part` 는 저장된 결과를 연다.
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AlertTriangle, ArrowRight, Check, ChevronDown, ChevronRight, Download, FileText, History, Play } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import { fmtDateTime, fmtMs, fmtNum } from '@/lib/format'
import { IMPACT_EXTRAS, needsWork, spaceUrl, targetsOf, type ImpactExtra } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import ImpactChanges from './ImpactChanges.vue'
import ImpactItems from './ImpactItems.vue'
import ImpactDetail from './ImpactDetail.vue'
import ImpactOrder from './ImpactOrder.vue'
import ImpactConflicts from './ImpactConflicts.vue'
import TabSummary from './TabSummary.vue'

const props = defineProps<{ store: DocImpactStore; demo: string }>()
const s = props.store
const route = useRoute()
const router = useRouter()

// ── 분석할 개정 ──
const revisions = computed(() => s.info?.revisions ?? [])
const chosen = ref<string[]>([])
/** 처음에는 마지막으로 분석한 개정, 없으면 전부 */
watch(revisions, (v) => {
  const keys = v.map((r) => r.key)
  const want = chosen.value.length ? chosen.value : s.info?.runs.impact?.subject ?? []
  const kept = keys.filter((k) => want.includes(k))
  chosen.value = kept.length ? kept : keys
}, { immediate: true })
const whole = computed(() => chosen.value.length === revisions.value.length)
function toggle(k: string) { chosen.value = chosen.value.includes(k) ? chosen.value.filter((x) => x !== k) : [...chosen.value, k] }
const scopeOf = (subject: string[]) => (subject.length ? subject : revisions.value.map((r) => r.key))
/** 보이는 결과 — 고른 개정과 분석한 개정이 다르면 분석 전이다 */
const shown = computed(() => { const r = s.impact; if (!r?.view || !r.run) return null; const of = scopeOf(r.run.subject); return of.length === chosen.value.length && of.every((k) => chosen.value.includes(k)) ? r : null })
const view = computed(() => shown.value?.view ?? null)
const run = computed(() => shown.value?.run ?? null)

// ── 왼쪽: 개정 조항 ──
const cards = computed(() => (s.info?.cards ?? []).filter((c) => c.revisions.some((r) => chosen.value.includes(r))))
const picked = ref<string | null>(null)                // null = 아직 고르지 않았다, '' = 전체
const change = computed(() => {
  if (view.value && picked.value === '') return ''
  const at = cards.value.find((c) => c.node === picked.value) ?? cards.value.find((c) => c.aspects.includes('기준 수치')) ?? cards.value[0]
  return at?.node ?? ''
})
const drafts = computed(() => shown.value?.advice?.items ?? {})
const keysOf = (node: string) => cards.value.find((c) => c.node === node)?.changes
const todoOf = (node: string) => (view.value ? targetsOf(view.value, node ? keysOf(node) : undefined).filter((t) => needsWork(t, drafts.value)) : [])
const counts = computed(() => (view.value ? Object.fromEntries(['', ...cards.value.map((c) => c.node)].map((n) => [n, todoOf(n).length])) : null))

// ── 가운데와 오른쪽: 닿은 내규와 고른 조 ──
const rows = computed(() => (view.value ? targetsOf(view.value, change.value ? keysOf(change.value) : undefined) : null))
const node = ref('')
const current = computed(() => rows.value?.find((r) => r.item.node === node.value) ?? rows.value?.[0] ?? null)

// ── 주소 ──
const bare = (n: string) => n.replace(/^d:/, '')
function write(q: Record<string, string | undefined>) { if (route.path === '/live') void router.replace({ query: { ...route.query, ...q } }) }
function pick(n: string) { picked.value = n; node.value = ''; write({ change: n ? bare(n) : 'all', node: undefined }) }
function select(n: string) { node.value = n; write({ change: change.value ? bare(change.value) : 'all', node: bare(n) }) }
/** 내규의 조로 바로 — 그 조를 정비 대상으로 만든 개정 조항을 고르고 연다 */
function go(n: string) {
  if (rows.value?.some((r) => r.item.node === n && (!change.value || needsWork(r, drafts.value)))) return select(n)
  picked.value = cards.value.find((c) => todoOf(c.node).some((t) => t.item.node === n))?.node ?? ''
  select(n)
}
const top = ref<HTMLElement | null>(null)
function jump(n: string) { go(n); void nextTick(() => top.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })) }

const extra = ref<ImpactExtra | ''>('')
function unfold(id: ImpactExtra) { extra.value = extra.value === id ? '' : id; write({ part: extra.value || undefined }) }

// ── 실행 ──
async function analyze() {
  node.value = ''
  if (route.query.run || route.query.node) write({ run: undefined, node: undefined })
  await s.analyze(whole.value ? [] : chosen.value)
}
async function openSaved() { if (await s.openSaved()) { const of = scopeOf(s.impact!.run!.subject); chosen.value = revisions.value.map((r) => r.key).filter((k) => of.includes(k)) } }
onMounted(() => { void s.loadSaved() })

let link = ''                                          // 주소의 값은 한 번만 적용한다 — 다른 서브탭에 다녀와도 그 사이에 고른 것을 되돌리지 않는다
watch(() => [route.path, route.query.demo, route.query.sub, route.query.change, route.query.node, route.query.part, route.query.run] as const, async ([path, demo, sub, c, n, part, now]) => {
  if (path !== '/live' || demo !== props.demo || sub !== 'impact') return       // 다른 데모의 화면도 KeepAlive 로 남아 같은 주소를 듣는다
  const next = JSON.stringify([c, n, part, now])
  if (next === link) return
  link = next
  // 고르지 않은 개정의 조항을 가리키면 그 개정으로 바꾼다
  const at = typeof c === 'string' ? s.info?.cards.find((x) => x.node === `d:${bare(c)}`) : undefined
  if (at && !at.revisions.some((r) => chosen.value.includes(r))) chosen.value = [...at.revisions]
  if (typeof c === 'string') picked.value = c === 'all' ? '' : `d:${bare(c)}`
  const fold = IMPACT_EXTRAS.find((x) => x.id === part)?.id ?? ''
  if (fold) extra.value = fold
  if (now && !view.value) await analyze()
  else if ((n || fold) && !view.value) await openSaved()
  if (typeof n === 'string' && view.value) { const at = `d:${bare(n)}`; if (typeof c === 'string') node.value = at; else go(at) }
}, { immediate: true })

const busy = computed(() => (s.impactBusy === 'run' ? '영향도 분석 실행 중' : s.impactBusy === 'load' ? '조회 중' : ''))
const drafted = computed(() => { const done = s.progress.filter((p) => p.state === '완료').length; return s.progress.length ? `${done} / ${s.progress.length}` : '' })
const open = (n: string) => { void s.show(n) }
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card>
      <TabSummary tab="impact" />
      <div class="flex flex-wrap items-center gap-x-4 gap-y-3">
        <span class="lab">개정</span>
        <div class="flex-1 min-w-0 flex flex-wrap gap-2">
          <button v-if="revisions.length > 2" type="button" class="rev" :class="{ on: whole }" :aria-pressed="whole" @click="chosen = whole ? [] : revisions.map((r) => r.key)"><Check v-if="whole" :size="13" :stroke-width="2.25" /><span class="font-medium">전체</span><span class="d">{{ revisions.length }}건</span></button>
          <button v-for="r in revisions" :key="r.key" type="button" class="rev" :class="{ on: chosen.includes(r.key) }" :aria-pressed="chosen.includes(r.key)" :title="r.doc_title" @click="toggle(r.key)">
            <Check v-if="chosen.includes(r.key)" :size="13" :stroke-width="2.25" /><span class="font-medium">{{ r.label || r.doc_short }}</span><span class="d">시행 {{ r.effective || '미정' }}, 변경 {{ r.changes }}건</span>
          </button>
        </div>
        <Button :busy="s.impactBusy === 'run'" :disabled="!chosen.length || !!s.impactBusy" @click="analyze"><Play :size="14" :stroke-width="2" /> 분석 실행</Button>
      </div>
      <div v-if="run || s.saved?.run" class="line">
        <template v-if="run">
          <span>분석 일시 <b>{{ fmtDateTime(run.created_at) }}</b></span>
          <span>응답 시간 <b>{{ fmtMs(run.elapsed_ms) }}</b></span>
          <span v-if="view?.queries">SPARQL <b>{{ view.queries.length }}건, {{ fmtNum(view.queries.reduce((n, q) => n + q.count, 0)) }}행</b></span>
          <Badge v-if="shown?.outdated" tone="warm">그래프 변경됨</Badge>
          <span class="flex-1"></span>
          <Button size="sm" variant="secondary" :busy="s.impactBusy === 'advice'" :disabled="!!s.impactBusy" @click="s.draft()"><FileText :size="13" :stroke-width="1.75" /> 개정안 전체 {{ shown?.advice ? '재생성' : '생성' }}<template v-if="s.impactBusy === 'advice'"> {{ drafted }}</template></Button>
          <a class="dl" :href="spaceUrl(s.space, '/report')" download><Download :size="13" :stroke-width="1.75" /> 보고서</a>
        </template>
        <template v-else>
          <span>최근 분석 <b>{{ fmtDateTime(s.saved!.run!.created_at) }}</b></span>
          <Button size="sm" variant="secondary" :disabled="!!s.impactBusy" @click="openSaved"><History :size="13" :stroke-width="1.75" /> 결과 조회</Button>
        </template>
      </div>
    </Card>

    <div v-if="s.impactError" class="err"><AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" />{{ s.impactError }}</div>

    <div ref="top" class="cols">
      <ImpactChanges class="col" :cards="cards" :selected="change" :counts="counts" :view="view" @select="pick" @open="open" />
      <ArrowRight class="arrow" :class="{ on: view }" :size="20" :stroke-width="2" />
      <ImpactItems :key="change" class="col" :rows="rows" :selected="current?.item.node ?? ''" :drafts="drafts" :busy="busy" @select="select" />
      <ArrowRight class="arrow" :class="{ on: view }" :size="20" :stroke-width="2" />
      <ImpactDetail class="col" :store="s" :view="view" :target="current" @open="open" />
    </div>

    <template v-if="view">
      <Card v-for="x in IMPACT_EXTRAS" :key="x.id" compact>
        <button type="button" class="fold" :aria-expanded="extra === x.id" @click="unfold(x.id)">
          <component :is="extra === x.id ? ChevronDown : ChevronRight" :size="16" :stroke-width="2" />{{ x.label }}
          <span v-if="x.id === 'order'">{{ view.phases.map((p) => `${p.approval_label || '승인권자 미정'} ${p.items.length}건`).join(' → ') }}</span><span v-else>{{ view.conflicts.length }}건</span>
        </button>
        <div v-if="extra === x.id" class="mt-4"><ImpactOrder v-if="x.id === 'order'" :view="view" @select="jump" /><ImpactConflicts v-else :view="view" @open="open" /></div>
      </Card>
    </template>
  </div>
</template>

<style scoped>
.lab { font-size: 12px; color: var(--text-muted); }
.rev { display: inline-flex; align-items: center; gap: 7px; padding: 6px 12px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-secondary); font-size: 13px; }
.rev:hover { border-color: var(--accent-primary); }
.rev.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
.rev .d { font-size: 12px; opacity: 0.8; }
.line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; min-height: 28px; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border-default); font-size: 12px; color: var(--text-muted); }
b { font-weight: 500; color: var(--text-secondary); }
.dl { display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: var(--radius-control); background: var(--bg-surface); color: var(--text-primary); font-size: 12px; font-weight: 500; box-shadow: inset 0 0 0 1px var(--border-strong); }
.err { display: flex; gap: 8px; margin: 0; padding: 10px 12px; border-left: 3px solid var(--accent-negative); border-radius: var(--radius-control); background: var(--accent-negative-soft); color: var(--text-primary); font-size: 13px; }
.cols { display: grid; grid-template-columns: minmax(0, 1fr) 20px minmax(0, 1fr) 20px minmax(0, 1.55fr); gap: 8px; scroll-margin-top: 16px; }
.col { display: flex; flex-direction: column; min-width: 0; max-height: max(560px, calc(100vh - 330px)); }
.arrow { align-self: center; color: var(--border-strong); transition: color 0.2s; }
.arrow.on { color: var(--accent-primary); }
@media (max-width: 1180px) {
  .cols { grid-template-columns: minmax(0, 1fr); }
  .col { max-height: none; }
  .arrow { justify-self: center; transform: rotate(90deg); }
}
.fold { display: flex; align-items: center; gap: 7px; width: 100%; padding: 0; border: none; background: transparent; font-size: 14px; font-weight: 600; color: var(--text-primary); text-align: left; }
.fold:hover { color: var(--accent-primary); }
.fold span { margin-left: 6px; font-size: 13px; font-weight: 400; color: var(--text-secondary); }
</style>
