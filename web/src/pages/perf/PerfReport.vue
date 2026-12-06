<script setup lang="ts">
/**
 * 「3.보고서」(2026-12-06, 구축 4단계) — 1.분석에 넣은 자료(같은 탭 목록)와 2.진단결과에서 사람이 정한 것으로 보고서 초안을 만든다.
 * 보고서는 서버(app/perf_report.py)가 만들고 여기는 설정 · 미리 보기 · 내려받기만 한다 — LLM 을 거치지 않는다.
 * 왼쪽 설정: 종류(정기 점검 결과서 · 급한 분석 보고) · 담을 것 · 제목 · 작성일 · 메모 · SQL 글 · 이름 바꾸기(별칭 · 더 바꿀 말 · 남은 이름 경고).
 * 오른쪽: 미리 보기(스크립트를 막은 틀) · HTML 내려받기 · Markdown + 차트 zip · Markdown 복사 · 인쇄.
 * 설정은 2.진단결과와 같은 자리(stores/perfFindings 의 report — 이 브라우저, 자료의 지문마다). 설정을 바꾸면 잠깐 기다렸다가 다시 만든다(한 번에 하나).
 * `&run=` 은 넣은 자료가 없을 때 표본을 연다(1 · hc = 정기 점검 한 벌, urgent = 급한 AWR 분석 …) — 2.진단결과와 같다.
 */
import { computed, onActivated, onDeactivated, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AlertTriangle, ClipboardCopy, Download, FileArchive, FileText, Plus, Printer, RefreshCw, Stethoscope, X } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SessionTabs from '@/components/demo/SessionTabs.vue'
import CriteriaStale from './findings/CriteriaStale.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Segmented from '@/components/demo/Segmented.vue'
import PerfPlanned from './PerfPlanned.vue'
import { usePerfBundleStore } from '@/stores/perfBundle'
import { usePerfFindingsStore } from '@/stores/perfFindings'
import { useSystemStore } from '@/stores/system'
import { errorMessage } from '@/lib/api'
import type { SampleKind } from '@/lib/perfBundle'
import { fingerprint } from '@/lib/perfFindings'
import {
  REPORT_TYPES, adoptedCount, buildReport, previewDoc, reportBody, reportFileName, reportZip, saveBlob,
  type ReportInclude, type ReportName, type ReportPrefs, type ReportResult, type ReportType,
} from '@/lib/perfReport'

const bundle = usePerfBundleStore()
const fstore = usePerfFindingsStore()
const system = useSystemStore()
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
const goFindings = () => void router.push({ query: { sub: 'findings' } })

const tabs = computed(() => bundle.sessions.map((s) => ({ id: s.id, label: s.filename, sub: s.view.meta.db_name || s.view.meta.title || (s.sample ? '표본' : ''), time: s.timestamp })))
const s = computed(() => bundle.current)
const F = computed(() => s.value?.view.findings ?? null)
const fp = computed(() => (s.value ? fingerprint(s.value.view.meta, s.value.sampleKind) : ''))
const book = computed(() => fstore.book(fp.value))
const prefs = computed<ReportPrefs>(() => book.value.report ?? {})
const setPrefs = (patch: Partial<ReportPrefs>, wait = 700) => { fstore.setReport(fp.value, patch); schedule(wait) }

// ── 설정 ──
const types = computed(() => REPORT_TYPES.filter((t) => t.value === 'hc' || F.value?.narrow))
const type = computed<ReportType>(() => {
  const t = prefs.value.type
  if (t && types.value.some((x) => x.value === t)) return t
  return F.value?.suggest === 'narrow' && F.value?.narrow ? 'urgent' : 'hc'
})
const INCLUDES: { value: ReportInclude; label: string; hint: string }[] = [
  { value: 'adopted', label: '채택한 것만', hint: '2.진단결과에서 채택한 것(직접 추가한 것 포함)만 담는다' },
  { value: 'pending', label: '정하지 않은 문제 · 주의도', hint: '아직 정하지 않은 문제 · 주의도 담고 「확인 전」 표시를 단다 — 기각한 것은 담지 않는다' },
]
const include = computed<ReportInclude>(() => prefs.value.include ?? 'adopted')
const tally = computed(() => (s.value ? adoptedCount(s.value.view, book.value, type.value) : { adopted: 0, undecided: 0 }))
const today = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const memoHint = computed(() => (type.value === 'urgent'
  ? '증상 — 무엇이 언제부터 어떻게 느려졌나(요약 맨 위에 들어간다)'
  : '메모 — 점검 개요에 붙는 글(점검 계기 · 특이 사항). 비워 두어도 된다'))

// 이름 바꾸기 — 이름표는 서버가 만든 보고서에서 온다(나온 횟수와 같이). 별칭은 사람이 고친 것만 남긴다
const aliasOn = computed(() => prefs.value.alias !== false)
const extra = computed<[string, string][]>(() => prefs.value.extra ?? [])
// 칠 때마다(input) 저장만 하고, 칸을 벗어나거나 Enter(change)에서 다시 만든다. 친 글자를 저장해 두는 까닭 — 칸의 값이 저장된 값과 같아야
// 다른 까닭으로 화면을 다시 그릴 때(앞 칸을 반영한 보고서가 도착할 때) 치던 글자가 지워지지 않는다(2026-12-06 화면 확인에서 「바꿀 말」 이 사라졌다)
const aliasValue = (n: ReportName) => prefs.value.aliases?.[n.name] ?? n.alias
function typeAlias(name: string, alias: string) {
  fstore.setReport(fp.value, { aliases: { ...(prefs.value.aliases ?? {}), [name]: alias } })
}
function setAlias(name: string, alias: string, dflt: string) {
  const next = { ...(prefs.value.aliases ?? {}) }
  const v = alias.trim()
  if (!v || v === dflt) delete next[name]
  else next[name] = v
  setPrefs({ aliases: next }, 0)
}
const addExtra = () => fstore.setReport(fp.value, { extra: [...extra.value, ['', '']] })      // 빈 줄은 보내지 않는다 — 글을 쓰면 그때 다시 만든다
function editExtra(i: number, col: 0 | 1, v: string, commit: boolean) {
  const rows = extra.value.map((r, j) => (j === i ? (col ? [r[0], v] : [v, r[1]]) : r)) as [string, string][]
  if (commit) setPrefs({ extra: rows }, 0)
  else fstore.setReport(fp.value, { extra: rows })
}
const dropExtra = (i: number) => setPrefs({ extra: extra.value.filter((_, j) => j !== i) }, 0)
const names = computed(() => rep.value?.names ?? [])
const shownNames = computed(() => names.value.filter((n) => n.kind !== 'extra'))

// ── 만들기 — 설정 · 결정이 바뀌면 잠깐 기다렸다가, 한 번에 하나. 이 서브탭이 보일 때만 ──
const rep = ref<ReportResult | null>(null)
const repFor = ref('')            // 지금 보이는 보고서가 어느 자료의 것인가(지문)
const building = ref(false)
const err = ref('')
const active = ref(true)
let dirty = true
let again = false
let timer: ReturnType<typeof setTimeout> | undefined
/** 설정 · 결정이 바뀌었는데 아직 다시 만들지 않았다 — 내보내기는 다시 만든 것을 기다린다(바꾸자마자 누르면 옛 보고서가 나가던 것) */
const stale = ref(true)
let waiters: (() => void)[] = []
const settle = () => { for (const w of waiters.splice(0)) w() }

function schedule(ms = 500) {
  dirty = true
  stale.value = true
  if (!active.value) return
  clearTimeout(timer)
  timer = setTimeout(() => void run(), ms)
}
async function run() {
  const ss = s.value
  if (!ss || !ss.view.findings) { settle(); return }
  if (building.value) { again = true; return }
  clearTimeout(timer)
  dirty = false
  building.value = true
  err.value = ''
  const want = fp.value
  try {
    const r = await buildReport(reportBody(ss.view, ss.sampleKind, book.value, { ...prefs.value, type: type.value }))
    if (fp.value !== want) return
    if (!r.success) { err.value = r.error || '보고서를 만들지 못했습니다.'; return }
    rep.value = r
    repFor.value = want
  } catch (e) {
    err.value = errorMessage(e, '보고서를 만들지 못했습니다.')
  } finally {
    building.value = false
    if (again) { again = false; schedule(0) }
    else { stale.value = dirty; settle() }
  }
}
/** 지금 설정으로 만든 보고서 — 다시 만들 것이 남았으면 바로 만들고 기다린다. 못 만들었으면 null */
async function fresh(): Promise<ReportResult | null> {
  if (stale.value || building.value) {
    const done = new Promise<void>((res) => waiters.push(res))
    if (!building.value) void run()
    await done
  }
  return !stale.value && !err.value ? shown.value : null
}
// 결정 · 직접 추가 · EXAchk 고르기 · 지금 견주는 두 구간 · 판정에 쓴 기준(같은 자료로 다시 판정)이 바뀌면(2.진단결과 · 1.분석에서) 다시
const sig = computed(() => {
  const b = book.value
  const cmp = s.value?.view.screens.find((x) => x.id === 'compare')?.compare
  return JSON.stringify([s.value?.id, b.decisions, b.manual, b.exachk, cmp?.a, cmp?.b, F.value?.narrow?.a, F.value?.narrow?.b, F.value?.criteria?.rev])
})
watch(sig, () => schedule(300), { immediate: true })
watch(fp, () => { rep.value = null; err.value = '' })
onActivated(() => { active.value = true; if (dirty) schedule(0) })
onDeactivated(() => { active.value = false; clearTimeout(timer) })
const shown = computed(() => (rep.value && repFor.value === fp.value ? rep.value : null))
// 다시 만들면 틀이 새로 그려진다 — 읽던 자리를 지킨다(같은 자료일 때만. 틀이 같은 출처라 스크롤을 읽고 쓸 수 있다)
let keepScroll = 0
watch(shown, () => { try { keepScroll = frame.value?.contentWindow?.scrollY ?? 0 } catch { keepScroll = 0 } }, { flush: 'pre' })
function onFrameLoad() { try { frame.value?.contentWindow?.scrollTo(0, keepScroll) } catch { /* 못 읽으면 맨 위에서 */ } }

// ── 내보내기 ──
const frame = ref<HTMLIFrameElement | null>(null)
const zipping = ref(false)
const notFresh = () => system.toast(err.value || '보고서를 다시 만들지 못했습니다 — 「다시 만들기」 를 눌러 주세요.', 'error')
async function downloadHtml() {
  const r = await fresh()
  if (!r) return notFresh()
  saveBlob(new Blob([r.html], { type: 'text/html;charset=utf-8' }), reportFileName(r.title, r.date, 'html'))
}
async function downloadZip() {
  const ss = s.value
  const r = await fresh()
  if (!ss || !r) return notFresh()
  zipping.value = true
  try {
    const blob = await reportZip(reportBody(ss.view, ss.sampleKind, book.value, { ...prefs.value, type: type.value }))
    saveBlob(blob, reportFileName(r.title, r.date, 'zip'))
  } catch (e) {
    system.toast(e instanceof Error ? e.message : 'zip 을 만들지 못했습니다.', 'error')
  } finally { zipping.value = false }
}
async function copyMd() {
  const r = await fresh()
  if (!r) return notFresh()
  try {
    await navigator.clipboard.writeText(r.md)
    system.toast('Markdown 을 복사했습니다 — 차트는 charts/… 링크로 남습니다(차트 파일은 zip 에).', 'success')
  } catch { system.toast('복사하지 못했습니다 — 브라우저가 클립보드를 막았습니다. zip 을 내려받아 주세요.', 'error') }
}
/** 틀이 새 보고서를 다 읽을 때까지(3초까지) */
function frameLoaded(): Promise<void> {
  return new Promise((res) => {
    const f = frame.value
    if (!f) return res()
    const t = setTimeout(res, 3000)
    f.addEventListener('load', () => { clearTimeout(t); res() }, { once: true })
  })
}
async function printIt() {
  const before = shown.value?.html
  const r = await fresh()
  if (!r) return notFresh()
  if (r.html !== before) await frameLoaded()       // 다시 만들었으면 새 글이 틀에 들어간 뒤에 인쇄한다
  try { frame.value?.contentWindow?.print() } catch { system.toast('이 틀에서는 인쇄할 수 없습니다 — HTML 을 내려받아 브라우저에서 인쇄해 주세요.', 'error') }
}
const countLine = computed(() => {
  const c = shown.value?.counts
  if (!c) return ''
  return [`진단결과 ${c.findings}건`, c.pending ? `그중 확인 전 ${c.pending}건` : '', `차트 ${c.charts}개`, c.exachk ? `EXAchk 항목 ${c.exachk}개` : '',
    c.na ? `판정하지 못한 규칙 ${c.na}개(부록)` : ''].filter(Boolean).join(' · ')
})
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
          <EmptyState :icon="FileText" title="이 자료로는 보고서를 만들지 않습니다"
            desc="AWR 수집 결과(csv.zip)는 1.분석에서 보기만 합니다. 보고서는 AWR 리포트 · sar.sh 로그 · EXAchk 결과(정기 점검 한 벌)를 넣으면 만들 수 있습니다." compact />
        </Card>

        <div v-else class="layout">
          <!-- 왼쪽: 설정 -->
          <div class="flex flex-col gap-4 min-w-0">
            <Card title="보고서" compact>
              <div class="flex flex-col gap-3">
                <div class="field">
                  <span class="lbl">종류</span>
                  <Segmented size="sm" :options="types" :model-value="type" @update:model-value="(v: string) => setPrefs({ type: v as ReportType }, 0)" />
                </div>
                <div class="field">
                  <span class="lbl">담을 것</span>
                  <Segmented size="sm" :options="INCLUDES" :model-value="include" @update:model-value="(v: string) => setPrefs({ include: v as ReportInclude }, 0)" />
                  <p class="hint">
                    채택 {{ tally.adopted }}건 · 정하지 않은 문제 · 주의 {{ tally.undecided }}건 — 고르는 곳은
                    <button type="button" class="lnk" @click="goFindings">2.진단결과</button>.
                  </p>
                </div>
                <label class="field">
                  <span class="lbl">제목</span>
                  <input class="inp" type="text" maxlength="200" :value="prefs.title ?? ''" :placeholder="shown?.title || '비우면 「DB 이름 + 종류」'"
                    @input="(e) => setPrefs({ title: (e.target as HTMLInputElement).value })" />
                </label>
                <label class="field">
                  <span class="lbl">작성일</span>
                  <input class="inp w-auto" type="date" :value="prefs.date || today()" @change="(e) => setPrefs({ date: (e.target as HTMLInputElement).value || undefined }, 0)" />
                </label>
                <label class="field">
                  <span class="lbl">{{ type === 'urgent' ? '증상' : '메모' }}</span>
                  <textarea class="inp" rows="3" maxlength="4000" :value="prefs.memo ?? ''" :placeholder="memoHint"
                    @input="(e) => setPrefs({ memo: (e.target as HTMLTextAreaElement).value }, 900)" />
                </label>
                <label class="check">
                  <input type="checkbox" :checked="prefs.sql_text === true" @change="(e) => setPrefs({ sql_text: (e.target as HTMLInputElement).checked }, 0)" />
                  <span>SQL 글 · 모듈 이름 넣기 <span class="hint-inline">— 스키마 · 표 · 응용 이름이 들어 있다. 넣는다면 그 이름은 아래 「더 바꿀 말」 로 가린다(앱이 찾아 주지 않는다)</span></span>
                </label>
              </div>
            </Card>

            <Card title="이름 바꾸기" compact>
              <label class="check">
                <input type="checkbox" :checked="aliasOn" @change="(e) => setPrefs({ alias: (e.target as HTMLInputElement).checked }, 0)" />
                <span>DB · 인스턴스 · 서버 · 셀 이름을 별칭으로 바꾼다 <span class="hint-inline">— 끄면 실제 이름 그대로(고객에게 내는 판)</span></span>
              </label>
              <table v-if="shownNames.length" class="names">
                <thead><tr><th>원래 이름</th><th>종류</th><th>별칭</th><th class="r" title="보고서에 나온 곳의 수">나온 곳</th></tr></thead>
                <tbody>
                  <tr v-for="n in shownNames" :key="n.name" :class="{ dim: !n.count }">
                    <td class="mono nm" :title="n.name">{{ n.name }}</td>
                    <td class="kd">{{ n.kind_label }}</td>
                    <td><input class="inp sm" type="text" maxlength="60" :value="aliasValue(n)" :placeholder="n.default" :disabled="!aliasOn"
                      @input="(e) => typeAlias(n.name, (e.target as HTMLInputElement).value)"
                      @change="(e) => setAlias(n.name, (e.target as HTMLInputElement).value, n.default)" /></td>
                    <td class="r">{{ n.count || '—' }}</td>
                  </tr>
                </tbody>
              </table>
              <p v-else-if="shown" class="hint">자료에서 본 이름이 없습니다.</p>

              <div class="mt-3 flex flex-col gap-1.5">
                <div class="flex items-baseline gap-2">
                  <span class="lbl">더 바꿀 말</span>
                  <span class="hint-inline">스키마 · 응용 · 업무 이름처럼 자료가 모르는 것 — 다른 글자에 붙어 있어도 바꾼다</span>
                </div>
                <div v-for="(r, i) in extra" :key="i" class="flex items-center gap-1.5">
                  <input class="inp sm" type="text" maxlength="80" placeholder="원래 말" :value="r[0]"
                    @input="(e) => editExtra(i, 0, (e.target as HTMLInputElement).value, false)" @change="(e) => editExtra(i, 0, (e.target as HTMLInputElement).value, true)" />
                  <span style="color: var(--text-muted);">→</span>
                  <input class="inp sm" type="text" maxlength="60" placeholder="바꿀 말(비우면 ***)" :value="r[1]"
                    @input="(e) => editExtra(i, 1, (e.target as HTMLInputElement).value, false)" @change="(e) => editExtra(i, 1, (e.target as HTMLInputElement).value, true)" />
                  <button type="button" class="icon-btn" title="이 줄 지우기" @click="dropExtra(i)"><X :size="14" /></button>
                </div>
                <div><Button size="sm" variant="ghost" @click="addExtra"><Plus :size="14" />말 더하기</Button></div>
              </div>

              <div v-if="shown?.leftover.length" class="warn mt-3">
                <div class="flex items-center gap-1.5 font-medium"><AlertTriangle :size="14" />바꾼 뒤에도 원래 이름이 남아 있습니다</div>
                <ul>
                  <li v-for="l in shown.leftover" :key="l.name">
                    <span class="mono">{{ l.name }}</span>({{ l.kind_label }}) {{ l.count }}곳
                    <span v-for="(w, j) in l.where" :key="j" class="where">… {{ w }} …</span>
                  </li>
                </ul>
                <p class="m-0">다른 글자에 붙어 있어 바꾸지 않은 곳입니다 — 붙은 낱말을 「더 바꿀 말」 에 넣으면 바뀝니다.</p>
              </div>
            </Card>
          </div>

          <!-- 오른쪽: 미리 보기 -->
          <Card compact class="min-w-0">
            <div class="flex items-center gap-2 flex-wrap mb-3">
              <div class="min-w-0 flex-1">
                <div class="text-sm font-semibold truncate" style="color: var(--text-primary);">{{ shown?.title || '보고서 미리 보기' }}</div>
                <div class="text-xs" style="color: var(--text-muted);">
                  <template v-if="building">만드는 중…</template>
                  <template v-else-if="shown">{{ countLine }}</template>
                </div>
              </div>
              <Button size="sm" :disabled="!shown" @click="downloadHtml"><Download :size="14" />HTML 내려받기</Button>
              <Button size="sm" variant="secondary" :disabled="!shown || zipping" @click="downloadZip"><FileArchive :size="14" />{{ zipping ? '묶는 중…' : 'Markdown + 차트(zip)' }}</Button>
              <Button size="sm" variant="secondary" :disabled="!shown" @click="copyMd"><ClipboardCopy :size="14" />Markdown 복사</Button>
              <Button size="sm" variant="ghost" :disabled="!shown" title="인쇄 창에서 「PDF 로 저장」 을 고르면 PDF" @click="printIt"><Printer :size="14" />인쇄 · PDF</Button>
              <Button size="sm" variant="ghost" :disabled="building" title="지금 설정으로 다시 만든다" @click="schedule(0)"><RefreshCw :size="14" /></Button>
            </div>
            <div v-if="err" class="err mb-3">{{ err }}</div>
            <div v-if="shown && !tally.adopted && include === 'adopted'" class="info mb-3">
              <Stethoscope :size="15" class="shrink-0" />
              <span>채택한 진단결과가 없습니다 — 보고서에는 자원 현황 · 차트 · EXAchk 만 들어갑니다.
                <button type="button" class="lnk" @click="goFindings">2.진단결과에서 고르기</button> 또는 위 「정하지 않은 문제 · 주의도」.</span>
            </div>
            <div class="frame-wrap">
              <iframe v-if="shown" ref="frame" class="frame" title="보고서 미리 보기" sandbox="allow-same-origin allow-modals" :srcdoc="previewDoc(shown.html)" @load="onFrameLoad" />
              <div v-else class="frame-empty"><LoadingBlock v-if="building || !err" text="보고서를 만들고 있습니다…" /></div>
            </div>
            <p class="text-xs mt-2 mb-0" style="color: var(--text-muted); line-height: 1.6;">
              숫자 · 판정은 1.분석 · 2.진단결과의 것을 그대로 옮기고 글은 틀에 채웠습니다 — LLM 을 거치지 않았습니다. 서버는 만든 보고서를 남기지 않고,
              설정은 이 브라우저에만 남습니다. 보고서 HTML 에는 스크립트가 없어 그대로 메일 · 문서에 붙일 수 있습니다.
            </p>
          </Card>
        </div>
      </template>
    </template>

    <EmptyState v-else-if="!bundle.loading" :icon="FileText" title="아직 넣은 자료가 없습니다"
      desc="1.분석에서 자료를 넣거나 표본을 열면, 2.진단결과에서 정한 것으로 보고서 초안을 만듭니다. 1.분석 · 2.진단결과와 같은 자료 목록을 씁니다.">
      <Button size="sm" variant="secondary" @click="openSample('hc')">정기 점검 표본 열기</Button>
      <Button size="sm" variant="secondary" @click="openSample('urgent')">급한 AWR 분석 표본 열기</Button>
      <Button size="sm" variant="ghost" @click="goAnalyze">1.분석에서 자료 넣기</Button>
    </EmptyState>

    <PerfPlanned tab="report" title="앞으로 더해질 것" badge="그 뒤에" />
  </div>
</template>

<style scoped>
.layout { display: grid; grid-template-columns: minmax(320px, 400px) minmax(0, 1fr); gap: 20px; align-items: start; }
@media (max-width: 1100px) { .layout { grid-template-columns: minmax(0, 1fr); } }
.field { display: flex; flex-direction: column; gap: 6px; }
.lbl { font-size: 12px; font-weight: 600; color: var(--text-secondary); white-space: nowrap; }
.hint { margin: 2px 0 0; font-size: 12px; color: var(--text-muted); line-height: 1.55; }
.hint-inline { font-size: 12px; color: var(--text-muted); }
.lnk { color: var(--accent-primary); background: none; border: 0; padding: 0; cursor: pointer; font: inherit; text-decoration: underline; text-underline-offset: 2px; }
.check { display: flex; gap: 8px; align-items: flex-start; font-size: 13px; color: var(--text-primary); line-height: 1.5; cursor: pointer; }
.check input { margin-top: 3px; }
.inp { width: 100%; padding: 7px 10px; border-radius: var(--radius-control, 6px); font-size: 13.5px; color: var(--text-primary); background: var(--bg-elevated); border: 1px solid var(--border-default); outline: none; line-height: 1.5; }
.inp:focus { border-color: var(--accent-primary); }
.inp:disabled { opacity: 0.55; }
.inp.sm { padding: 4px 8px; font-size: 12.5px; }
.inp.w-auto { width: auto; }
textarea.inp { resize: vertical; }
.names { width: 100%; margin-top: 10px; border-collapse: collapse; font-size: 12.5px; }
.names th { text-align: left; font-weight: 600; color: var(--text-secondary); padding: 4px 6px; border-bottom: 1px solid var(--border-strong); white-space: nowrap; }
.names td { padding: 3px 6px; border-bottom: 1px solid var(--border-default); color: var(--text-primary); vertical-align: middle; }
.names .r { text-align: right; font-variant-numeric: tabular-nums; }
.names tr.dim td { color: var(--text-muted); }
/* 이름 · 종류는 꺾지 않는다(democel0 / 1 로 갈렸다) — 긴 이름(도메인이 붙은 것)은 말줄임, 전체는 title 로 */
.names td.nm { white-space: nowrap; max-width: 140px; overflow: hidden; text-overflow: ellipsis; word-break: normal; }
.names td.kd { white-space: nowrap; }
.mono { font-family: var(--font-mono); font-size: 12px; word-break: break-all; }
.icon-btn { display: inline-flex; padding: 4px; border-radius: 4px; border: 0; background: none; color: var(--text-muted); cursor: pointer; }
.icon-btn:hover { color: var(--text-primary); background: var(--bg-surface); }
.warn { padding: 8px 12px; border-radius: 6px; font-size: 12.5px; color: var(--text-primary); background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); line-height: 1.55; }
.warn ul { margin: 4px 0; padding-left: 18px; }
.warn .where { display: block; color: var(--text-muted); font-size: 12px; }
.info { display: flex; gap: 8px; align-items: flex-start; padding: 8px 12px; border-radius: 6px; font-size: 13px; color: var(--text-primary); background: var(--accent-info-soft); border-left: 3px solid var(--accent-info); line-height: 1.55; }
.err { padding: 10px 12px; border-radius: 6px; font-size: 14px; color: var(--text-primary); background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); }
.frame-wrap { border: 1px solid var(--border-default); border-radius: 8px; overflow: hidden; background: var(--bg-surface); }
.frame { display: block; width: 100%; height: max(560px, calc(100vh - 300px)); border: 0; background: var(--bg-surface); }
.frame-empty { display: flex; align-items: center; justify-content: center; height: 420px; background: var(--bg-surface); }
</style>
