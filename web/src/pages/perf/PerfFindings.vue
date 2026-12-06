<script setup lang="ts">
/**
 * 「2.진단결과」(2026-12-05, 구축 3단계) — 1.분석에 넣은 자료(같은 탭 목록)를 규칙이 판정한 것을 보고, 사람이 채택 · 기각 · 직접 추가로 확정한다.
 * 안쪽 나눔 `&part=` 셋: rules = 정기 점검(규칙 전부, 영역별) · narrow = 급한 분석(두 구간 좁히기 — 부하와 시간 구성 → 대기 이벤트 → SQL → 바뀐 설정)
 * · exachk = EXAchk 항목 고르기. 주소에 없으면 서버가 고른 것(suggest — 두 구간이 폴더 둘 · 떨어진 묶음으로 들어왔으면 좁히기).
 * 판정 · 기준(선마다 출처 · 검증 상태)은 서버(app/perf_rules.py)가 화면 정의에 실어 보내고 여기는 보여 주기만 한다 — LLM 을 거치지 않는다.
 * 사람이 정한 것은 이 브라우저에만(stores/perfFindings — 자료의 지문마다). `&run=` 은 표본을 연다(1 · hc = 정기 점검 한 벌, urgent = 급한 AWR 분석 …).
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, ClipboardCheck, ExternalLink, FileText, Plus, RotateCcw } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import SessionTabs from '@/components/demo/SessionTabs.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Segmented from '@/components/demo/Segmented.vue'
import PerfPlanned from './PerfPlanned.vue'
import FindingRow from './findings/FindingRow.vue'
import FindingAdd from './findings/FindingAdd.vue'
import ExachkPicks from './findings/ExachkPicks.vue'
import CriteriaStale from './findings/CriteriaStale.vue'
import { usePerfBundleStore } from '@/stores/perfBundle'
import { usePerfFindingsStore } from '@/stores/perfFindings'
import type { SampleKind } from '@/lib/perfBundle'
import {
  AREAS, VERDICT_LABEL, VERDICT_ORDER, VERDICT_TONE, fingerprint, manualFinding,
  type Decision, type Finding, type ManualFinding, type Verdict,
} from '@/lib/perfFindings'

const bundle = usePerfBundleStore()
const fstore = usePerfFindingsStore()
const route = useRoute()
const router = useRouter()

const RUNS: Record<string, SampleKind> = { 1: 'hc', hc: 'hc', urgent: 'urgent', awr: 'awr', sar: 'sar', exachk: 'exachk' }
onMounted(() => {
  void bundle.loadMeta()
  const r = route.query.run
  if (typeof r === 'string' && RUNS[r] && !bundle.sessions.length) void bundle.loadSample(RUNS[r])
})
const openSample = (k: SampleKind) => void bundle.loadSample(k)
const goAnalyze = () => void router.push({ query: { sub: 'analyze', input: 'bundle' } })
const goReport = () => void router.push({ query: { sub: 'report' } })

const tabs = computed(() => bundle.sessions.map((s) => ({ id: s.id, label: s.filename, sub: s.view.meta.db_name || s.view.meta.title || (s.sample ? '표본' : ''), time: s.timestamp })))
const s = computed(() => bundle.current)
const F = computed(() => s.value?.view.findings ?? null)
const fp = computed(() => (s.value ? fingerprint(s.value.view.meta, s.value.sampleKind) : ''))
const book = computed(() => fstore.book(fp.value))

// ── 안쪽 나눔 ──
type Part = 'rules' | 'narrow' | 'exachk'
const parts = computed(() => {
  const f = F.value
  if (!f) return []
  const out: { value: Part; label: string; hint: string }[] = [{ value: 'rules', label: '정기 점검 — 규칙 전부', hint: '모든 규칙을 돌려 문제 · 주의 · 양호 · 판정하지 못함을 다 보여 준다' }]
  if (f.narrow) out.push({ value: 'narrow', label: '급한 분석 — 두 구간 좁히기', hint: '정상 구간 대 문제 구간 — 부하와 시간 구성 → 대기 이벤트 → SQL → 바뀐 설정' })
  if (f.exachk) out.push({ value: 'exachk', label: `EXAchk 항목 고르기 ${f.exachk.length}`, hint: 'CRITICAL · FAIL · WARNING 중 보고서에 올릴 것과 중요도 · 서비스 중 조치' })
  return out
})
const part = computed<Part>(() => {
  const ok = parts.value.map((p) => p.value)
  const q = route.query.part
  if (typeof q === 'string' && ok.includes(q as Part)) return q as Part
  return F.value?.suggest === 'narrow' && ok.includes('narrow') ? 'narrow' : 'rules'
})
const setPart = (v: string) => void router.replace({ query: { ...route.query, part: v } })

// ── 사람이 정한 것 ──
const dec = (id: string): Decision | undefined => book.value.decisions[id]
const decide = (id: string, d: Decision) => fstore.decide(fp.value, id, d)
const manualOf = (id: string): ManualFinding | undefined => book.value.manual.find((m) => m.id === id)

// ── 정기 점검: 규칙 전부 + 직접 추가한 것, 영역별 ──
const all = computed<Finding[]>(() => [...(F.value?.rules ?? []), ...book.value.manual.map(manualFinding)])
type Filter = 'all' | 'flag' | 'ok' | 'na' | 'adopted' | 'undecided'
const filter = ref<Filter>('all')
function pass(f: Finding): boolean {
  const d = dec(f.id)
  switch (filter.value) {
    case 'flag': return f.verdict === 'bad' || f.verdict === 'warn'
    case 'ok': return f.verdict === 'ok'
    case 'na': return f.verdict === 'na'
    case 'adopted': return d === 'adopt'
    case 'undecided': return f.verdict !== 'na' && !d
    default: return true
  }
}
function tally(list: Finding[], key: (id: string) => string = (id) => id) {
  const c = { bad: 0, warn: 0, ok: 0, na: 0, adopt: 0, reject: 0, undecided: 0 }
  for (const f of list) {
    c[f.verdict]++
    const d = dec(key(f.id))
    if (d) c[d]++
    else if (f.verdict !== 'na') c.undecided++
  }
  return c
}
const counts = computed(() => tally(all.value))
const FILTERS = computed(() => {
  const c = counts.value
  return [
    { value: 'all', label: `전부 ${all.value.length}` },
    { value: 'flag', label: `문제 · 주의 ${c.bad + c.warn}` },
    { value: 'ok', label: `양호 ${c.ok}` },
    { value: 'na', label: `판정하지 못함 ${c.na}` },
    { value: 'adopted', label: `채택한 것 ${c.adopt}` },
    { value: 'undecided', label: `정하지 않은 것 ${c.undecided}` },
  ]
})
const rank = (v: Verdict) => VERDICT_ORDER.indexOf(v)
const groups = computed(() => AREAS.map((area) => {
  const inArea = all.value.filter((f) => f.area === area)
  return { area, tally: tally(inArea), items: inArea.filter(pass).sort((a, b) => rank(a.verdict) - rank(b.verdict)) }
}).filter((g) => g.items.length))
const areaLine = (t: ReturnType<typeof tally>) => VERDICT_ORDER.filter((v) => t[v]).map((v) => `${VERDICT_LABEL[v]} ${t[v]}`).join(' · ')

// ── 직접 추가 · 고치기 · 지우기 ──
const adding = ref(false)
const editing = ref<string | null>(null)
const removing = ref<ManualFinding | null>(null)
function addManual(m: Omit<ManualFinding, 'id'>) {
  fstore.addManual(fp.value, m)
  adding.value = false
  if (part.value !== 'rules') setPart('rules')
  filter.value = 'all'
}
function saveEdit(id: string, m: Omit<ManualFinding, 'id'>) {
  fstore.updateManual(fp.value, { ...m, id })
  editing.value = null
}
function confirmRemove() {
  if (removing.value) fstore.removeManual(fp.value, removing.value.id)
  removing.value = null
}
const resetOpen = ref(false)
const decidedAny = computed(() => Object.keys(book.value.decisions).length + book.value.manual.length + Object.keys(book.value.exachk).length > 0)
function confirmReset() {
  fstore.reset(fp.value)
  resetOpen.value = false
}

// ── 급한 분석: 두 구간 좁히기 ──
const N = computed(() => F.value?.narrow ?? null)
// 좁히기의 결정은 구간마다 — 구간을 바꾸면 같은 규칙이라도 다른 진단결과다(되돌아오면 정한 것도 돌아온다)
const nkey = (id: string) => (N.value ? `${id}@${N.value.a.join('-')}/${N.value.b.join('-')}` : id)
const HOW: Record<string, string> = { folder: '폴더 둘로 들어온 구간', runs: '시간이 떨어진 두 묶음', peak: '부하가 가장 높았던 구간과 그 비교 구간' }
const compareInfo = computed(() => s.value?.view.screens.find((x) => x.id === 'compare')?.compare ?? null)
const sameRange = (x: number[], y: number[]) => x[0] === y[0] && x[1] === y[1]
const isDefault = computed(() => {
  const n = N.value, c = compareInfo.value
  return !!n && (!c || (sameRange(n.a, c.default.a) && sameRange(n.b, c.default.b)))
})
const steps = computed(() => (N.value?.steps ?? []).map((st) => ({ ...st, items: (N.value?.items ?? []).filter((i) => i.step === st.no) })))
const ncounts = computed(() => tally(N.value?.items ?? [], nkey))

// ── 1.분석에서 보기 ──
function showIn(screen: string, picks: Record<string, string> = {}) {
  if (!s.value) return
  bundle.show(s.value.id, screen, picks)
  void router.push({ query: { ...route.query, sub: 'analyze', input: 'bundle', screen } })
}
const show = (f: Finding) => { if (f.link?.screen) showIn(f.link.screen, f.link.picks ?? {}) }
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card v-if="bundle.loading"><LoadingBlock text="표본을 읽고 있습니다…" /></Card>
    <div v-if="bundle.error" class="err">{{ bundle.error }}</div>

    <template v-if="bundle.sessions.length">
      <SessionTabs :tabs="tabs" :model-value="bundle.active" closable @update:model-value="bundle.select" @close="bundle.remove" />

      <template v-if="s">
        <CriteriaStale v-if="F" :session="s" />
        <Card v-if="!F" compact>
          <EmptyState :icon="ClipboardCheck" title="이 자료는 아직 판정하지 않습니다"
            desc="AWR 수집 결과(csv.zip)는 1.분석에서 보기만 합니다. 판정은 AWR 리포트 · sar.sh 로그 · EXAchk 결과(정기 점검 한 벌)를 넣으면 나옵니다." compact />
        </Card>

        <template v-else>
          <div class="flex items-center gap-2 flex-wrap">
            <span class="text-xs shrink-0" style="color: var(--text-muted);">보기</span>
            <Segmented :options="parts" :model-value="part" @update:model-value="setPart" />
            <div class="ml-auto flex items-center gap-2">
              <Button size="sm" variant="secondary" :disabled="adding" @click="adding = true"><Plus :size="14" />직접 추가</Button>
              <Button size="sm" variant="secondary" title="채택한 것 · 고른 EXAchk 항목으로 보고서 초안을 만든다" @click="goReport"><FileText :size="14" />3.보고서로</Button>
              <Button size="sm" variant="ghost" :disabled="!decidedAny" title="이 자료에 대해 정한 것(채택 · 기각 · 직접 추가 · EXAchk 고르기)을 모두 지운다" @click="resetOpen = true">
                <RotateCcw :size="14" />정한 것 지우기
              </Button>
            </div>
          </div>
          <FindingAdd v-if="adding" @save="addManual" @cancel="adding = false" />

          <!-- 정기 점검 — 규칙 전부 -->
          <Card v-if="part === 'rules'" compact>
            <div class="flex items-center gap-x-3 gap-y-2 flex-wrap">
              <Segmented size="sm" :options="FILTERS" :model-value="filter" @update:model-value="(v: string) => (filter = v as Filter)" />
              <span class="text-xs" style="color: var(--text-muted);">채택 {{ counts.adopt }} · 기각 {{ counts.reject }} · 정하지 않은 것 {{ counts.undecided }}</span>
            </div>
            <div v-if="!groups.length" class="text-sm py-6 text-center" style="color: var(--text-muted);">이 거르기에 해당하는 것이 없습니다.</div>
            <section v-for="g in groups" :key="g.area" class="area">
              <div class="area-head">
                <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ g.area }}</span>
                <span class="text-xs" style="color: var(--text-muted);">{{ areaLine(g.tally) }}</span>
              </div>
              <template v-for="f in g.items" :key="f.id">
                <FindingAdd v-if="editing === f.id" :initial="manualOf(f.id)" @save="(m) => saveEdit(f.id, m)" @cancel="editing = null" />
                <FindingRow v-else :f="f" :manual="manualOf(f.id)" :decision="dec(f.id)" @decide="(d) => decide(f.id, d)" @show="show"
                  @edit="editing = f.id" @remove="removing = manualOf(f.id) ?? null" />
              </template>
            </section>
          </Card>

          <!-- 급한 분석 — 두 구간 좁히기 -->
          <template v-else-if="part === 'narrow' && N">
            <Card compact>
              <div class="flex items-start gap-3 flex-wrap">
                <div class="min-w-0 flex-1 flex flex-col gap-1.5">
                  <div class="flex items-center gap-2 flex-wrap text-sm" style="color: var(--text-primary);">
                    <Badge tone="positive">정상 구간</Badge><span class="font-medium">{{ N.a_label }}</span>
                    <ArrowRight :size="14" style="color: var(--text-muted);" />
                    <Badge tone="negative">문제 구간</Badge><span class="font-medium">{{ N.b_label }}</span>
                  </div>
                  <p class="text-xs m-0" style="color: var(--text-muted); line-height: 1.55;">
                    <template v-if="isDefault">처음 고른 구간: {{ N.why || HOW[N.how] || '기본 구간' }}.</template>
                    <template v-else>1.분석 › 두 구간 비교에서 고른 구간입니다.</template>
                    값은 모두 초당 · 인스턴스 합이고, 문제 구간이 정상 구간보다 늘어난 것을 단계마다 큰 것부터 적습니다.
                  </p>
                </div>
                <Button size="sm" variant="secondary" @click="showIn('compare')"><ExternalLink :size="14" />구간 바꾸기 — 1.분석 › 두 구간 비교</Button>
              </div>
              <div class="flex items-center gap-2 flex-wrap mt-3">
                <Badge v-for="v in VERDICT_ORDER" :key="v" :tone="VERDICT_TONE[v]">{{ VERDICT_LABEL[v] }} {{ ncounts[v] }}</Badge>
                <span class="text-xs ml-1" style="color: var(--text-muted);">채택 {{ ncounts.adopt }} · 기각 {{ ncounts.reject }} · 정하지 않은 것 {{ ncounts.undecided }}</span>
              </div>
            </Card>
            <Card v-for="st in steps" :key="st.no" :title="`${st.no}. ${st.label}`" compact>
              <div v-if="!st.items.length" class="text-sm" style="color: var(--text-muted);">찾은 것 없음 — 이 단계에서 두 구간의 차이가 작습니다.</div>
              <FindingRow v-for="f in st.items" :key="f.id" :f="f" :decision="dec(nkey(f.id))" @decide="(d) => decide(nkey(f.id), d)" @show="show" />
            </Card>
            <Card v-if="book.manual.length" title="직접 추가한 것" compact>
              <template v-for="m in book.manual" :key="m.id">
                <FindingAdd v-if="editing === m.id" :initial="m" @save="(x) => saveEdit(m.id, x)" @cancel="editing = null" />
                <FindingRow v-else :f="manualFinding(m)" :manual="m" :decision="dec(m.id)" @decide="(d) => decide(m.id, d)"
                  @edit="editing = m.id" @remove="removing = m" />
              </template>
            </Card>
          </template>

          <!-- EXAchk 항목 고르기 -->
          <Card v-else-if="part === 'exachk' && F.exachk" compact>
            <ExachkPicks :picks="F.exachk" :choices="book.exachk" @choose="(id, c) => fstore.chooseExachk(fp, id, c)" @show="(id) => showIn('exachk_item', { check: id })" />
          </Card>

          <p class="text-xs m-0" style="color: var(--text-muted); line-height: 1.6;">
            {{ F.note }} 사람이 정한 것(채택 · 기각 · 직접 추가 · EXAchk 고르기)은 이 브라우저에만 남고, 같은 자료를 다시 넣으면 돌아옵니다.
          </p>
        </template>
      </template>
    </template>

    <EmptyState v-else-if="!bundle.loading" :icon="ClipboardCheck" title="아직 넣은 자료가 없습니다"
      desc="1.분석에서 자료를 넣거나 표본을 열면, 규칙이 판정한 것이 여기에 나옵니다. 1.분석과 같은 자료 목록을 씁니다.">
      <Button size="sm" variant="secondary" @click="openSample('hc')">정기 점검 표본 열기</Button>
      <Button size="sm" variant="secondary" @click="openSample('urgent')">급한 AWR 분석 표본 열기</Button>
      <Button size="sm" variant="ghost" @click="goAnalyze">1.분석에서 자료 넣기</Button>
    </EmptyState>

    <PerfPlanned tab="findings" title="앞으로 더해질 것" badge="다른 사이트 자료를 받은 뒤" />

    <ConfirmModal :open="!!removing" title="직접 추가한 진단결과를 지울까요?" danger confirm-label="지우기" @confirm="confirmRemove" @cancel="removing = null">
      「{{ removing?.title }}」 — 이 브라우저에만 있던 글이라 지우면 되돌릴 수 없습니다.
    </ConfirmModal>
    <ConfirmModal :open="resetOpen" title="이 자료에 대해 정한 것을 모두 지울까요?" danger confirm-label="모두 지우기" @confirm="confirmReset" @cancel="resetOpen = false">
      채택 · 기각, 직접 추가한 진단결과, EXAchk 고르기가 모두 처음으로 돌아갑니다. 되돌릴 수 없습니다.
    </ConfirmModal>
  </div>
</template>

<style scoped>
.err { padding: 10px 12px; border-radius: 6px; font-size: 14px; color: var(--text-primary); background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); }
.area { margin-top: 14px; }
.area-head { display: flex; align-items: baseline; gap: 10px; padding: 6px 4px; border-bottom: 1px solid var(--border-strong); }
</style>
