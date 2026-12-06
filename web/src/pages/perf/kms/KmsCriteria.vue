<script setup lang="ts">
/**
 * 참고-KMS › 판정 기준(2026-12-06, 5단계) — 2.진단결과의 규칙이 쓰는 선을 보고 고친다.
 * 코드의 기본(Oracle 문서 · 일반 지식)에 지식 라이브러리의 `판정기준.json` 을 덮어써 판정한다 — 받은 자료에서 온 선과 그 근거는 그 파일에만 있다.
 * 규칙마다 지금 쓰는 선(선마다 출처 · 어디서 온 기준 · 검증 상태) · 코드의 기본 · 기준 버전 · 메모 · 같이 볼 항목 · 권고(앱 · 보고서).
 * 아래 「적용하지 않은 기준」 = 받은 자료에 있지만 규칙이 없거나 잰 것이 달라 판정에 쓰지 않는 것과 그 까닭.
 * 주소: `&part=criteria` · `&crit=<규칙>`(그 규칙을 펼친다 — 2.진단결과의 「판정 기준 보기」). 고치기는 이 Mac 에서 연 화면에서만(서버가 다시 본다).
 * 찾기는 참고-KMS 위의 찾기 칸이 넘겨 준다(`q` — 용어집처럼 이 자리에서 거른다). locked = 표본 라이브러리를 보는 중이라 고치지 않는다.
 */
import { computed, nextTick, onActivated, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { BookOpen, ChevronRight, Pencil, Plus, Save, Scale, Trash2, X } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import Card from '@/components/ui/Card.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import { errorMessage } from '@/lib/api'
import { AREAS, STATUS_TONE, VERDICT_LABEL, criterionLine, type Criterion } from '@/lib/perfFindings'
import { fieldErrors, isConflict, type KmsEntryMeta } from '@/lib/perfKms'
import { ORIGIN_HINT, ORIGIN_TONE, STATUS_HINT, saveCriteriaRefs, sourceOnly, type CritRef, type CritRule } from '@/lib/perfCriteria'
import { usePerfCriteriaStore } from '@/stores/perfCriteria'
import { useSystemStore } from '@/stores/system'
import KmsCriteriaEditor from './KmsCriteriaEditor.vue'

const props = defineProps<{ entries: KmsEntryMeta[]; q?: string; locked?: boolean }>()
const emit = defineEmits<{ open: [code: string] }>()
const route = useRoute()
const router = useRouter()
const crit = usePerfCriteriaStore()
const system = useSystemStore()
onMounted(() => void crit.load())
onActivated(() => void crit.load())

const v = computed(() => crit.view)
const editable = computed(() => !!v.value?.editable && !props.locked)
const openRule = computed(() => (route.query.sub === 'kms' && typeof route.query.crit === 'string' ? route.query.crit : ''))
function nav(rule: string) {
  const next: Record<string, string> = {}
  for (const [k, x] of Object.entries({ ...route.query, crit: rule || undefined })) if (typeof x === 'string' && x) next[k] = x
  void router.replace({ query: next })
}
const toggle = (r: CritRule) => nav(openRule.value === r.rule ? '' : r.rule)

// 2.진단결과의 「판정 기준 보기」 로 들어오면 그 규칙으로 내려간다
const rowEls = new Map<string, HTMLElement>()
const setRow = (rule: string) => (el: unknown) => { if (el instanceof HTMLElement) rowEls.set(rule, el); else rowEls.delete(rule) }
watch([openRule, v], async ([r]) => {
  if (!r || !v.value) return
  await nextTick()
  rowEls.get(r)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
}, { immediate: true })

// ── 거르기 ──
type Show = 'all' | 'changed' | 'nolines'
const show = ref<Show>('all')
const SHOW = computed(() => {
  const c = v.value?.counts
  return [
    { value: 'all', label: `전부 ${c?.rules ?? 0}` },
    { value: 'changed', label: `바꾼 것 ${c?.changed ?? 0}`, hint: '코드의 기본 대신 이 라이브러리의 선 · 기준 버전으로 판정하는 규칙' },
    { value: 'nolines', label: `선이 없는 것 ${c?.no_lines ?? 0}`, hint: '선이 코드에 없는 규칙 — 여기에 선을 두면 판정한다' },
  ]
})
const ORDER = [...AREAS, '두 구간'] as string[]
const groups = computed(() => {
  const k = (props.q ?? '').trim().toLowerCase()
  const pass = (r: CritRule) => (show.value === 'changed' ? r.changed || !!r.override : show.value === 'nolines' ? !r.effective.lines.length : true)
    && (!k || [r.name, r.rule, r.measure, ...r.names].some((x) => x.toLowerCase().includes(k)))
  return ORDER.map((area) => ({ area, items: (v.value?.rules ?? []).filter((r) => r.area === area && pass(r)) })).filter((g) => g.items.length)
})
const lineOf = (c: Criterion) => (c.lines.length ? criterionLine(c) : '선 없음')
const originRows = computed(() => Object.entries(v.value?.counts.by_origin ?? {}).sort((a, b) => b[1] - a[1]))
const statusRows = computed(() => Object.entries(v.value?.counts.by_status ?? {}).sort((a, b) => b[1] - a[1]))
const byCode = computed(() => new Map(props.entries.map((e) => [e.code, e])))

// ── 고치기 ──
const editing = ref<string | null>(null)
watch(openRule, (r) => { if (editing.value && editing.value !== r) editing.value = null })
function edit(r: CritRule) { if (openRule.value !== r.rule) nav(r.rule); editing.value = r.rule }

// ── 적용하지 않은 기준 ──
const refEdit = ref<number | 'new' | null>(null)
const draft = ref<CritRef>(blankRef())
const refErrors = ref<string[]>([])
const refConflict = ref(false)
const refSaving = ref(false)
const refRemove = ref<number | null>(null)
function blankRef(): CritRef { return { id: '', name: '', value: '', rule: '', source: '', origin: '받은 자료', status: '미검증', basis: '', why: '' } }
function startRef(i: number | 'new') { refErrors.value = []; refConflict.value = false; draft.value = i === 'new' ? blankRef() : { ...(v.value?.refs[i] ?? blankRef()) }; refEdit.value = i }
const ruleOpts = computed(() => (v.value?.rules ?? []).map((r) => ({ value: r.rule, label: r.name })))
const ruleName = (rule: string) => v.value?.rules.find((r) => r.rule === rule)?.name ?? rule
/** 마지막으로 보낸 것 — 연 뒤에 파일이 바뀌어(409) 「내 것으로」 다시 보낼 때 같은 것을 보낸다 */
const lastWrite = ref<{ refs: CritRef[]; remove: boolean } | null>(null)
async function writeRefs(next: CritRef[], remove: boolean, force = false) {
  refSaving.value = true; refErrors.value = []; lastWrite.value = { refs: next, remove }
  try {
    const r = await saveCriteriaRefs(next, v.value?.rev ?? '', force)
    system.toast(!r.changed ? '고친 것이 없습니다' : remove ? '적용하지 않은 기준을 지웠습니다' : '적용하지 않은 기준을 저장했습니다', r.changed ? 'success' : 'info')
    refEdit.value = null; refConflict.value = false; lastWrite.value = null
    await crit.load()
  } catch (e) {
    if (isConflict(e)) refConflict.value = true
    else refErrors.value = fieldErrors(e).length ? fieldErrors(e) : [errorMessage(e, remove ? '지우지 못했습니다.' : '저장하지 못했습니다.')]
  } finally { refSaving.value = false; refRemove.value = null }
}
function saveRef() {
  const refs = [...(v.value?.refs ?? [])]
  if (refEdit.value === 'new') refs.push(draft.value)
  else if (typeof refEdit.value === 'number') refs.splice(refEdit.value, 1, draft.value)
  void writeRefs(refs, false)
}
function removeRef() {
  if (refRemove.value === null) return
  const at = refRemove.value
  void writeRefs((v.value?.refs ?? []).filter((_, i) => i !== at), true)
}
function forceRefs() { if (lastWrite.value) void writeRefs(lastWrite.value.refs, lastWrite.value.remove, true) }
function dropConflict() { void crit.load(); refEdit.value = null; refConflict.value = false; refErrors.value = []; lastWrite.value = null }
</script>

<template>
  <div class="flex flex-col gap-4">
    <LoadingBlock v-if="crit.loading && !v" label="판정 기준을 읽는 중…" compact />
    <div v-else-if="crit.error && !v" class="note neg">{{ crit.error }}</div>

    <template v-else-if="v">
      <Card title="판정 기준" :icon="Scale" compact>
        <p class="m-0 text-sm" style="color: var(--text-secondary); line-height: 1.6;">
          2.진단결과의 규칙이 쓰는 선입니다. 코드에 있는 기본(Oracle 문서 · 일반 지식 · 도구의 판정)에 이 라이브러리의 <span class="font-mono">{{ v.file }}</span> 을 덮어써
          판정합니다 — 받은 자료에서 온 선과 그 근거는 그 파일에만 둡니다. 이 Mac 에서 연 화면의 판정에만 쓰이고, 고친 뒤 열려 있던 진단결과에는 「다시 판정」 이 뜹니다.
        </p>
        <div v-if="!v.connected" class="note warm mt-3">{{ v.reason }}</div>
        <div class="flex flex-wrap items-center gap-x-4 gap-y-2 mt-3 text-xs" style="color: var(--text-muted);">
          <span>규칙 <b class="tn">{{ v.counts.rules }}</b></span>
          <span>바꾼 것 <b class="tn">{{ v.counts.changed }}</b></span>
          <span>선이 없는 것 <b class="tn">{{ v.counts.no_lines }}</b></span>
          <span>적용하지 않은 기준 <b class="tn">{{ v.counts.refs }}</b></span>
          <span v-if="v.connected">{{ v.exists ? `파일 판 ${v.rev}${v.updated ? ` · 마지막으로 고친 날 ${v.updated}` : ''}` : '파일 없음 — 처음 저장할 때 만든다' }}</span>
        </div>
        <div class="flex flex-wrap items-center gap-1.5 mt-2">
          <span class="text-xs mr-1" style="color: var(--text-muted);">지금 쓰는 선 — 어디서 온 기준</span>
          <Badge v-for="[o, n] in originRows" :key="o" :tone="ORIGIN_TONE[o] ?? 'default'" :title="ORIGIN_HINT[o]">{{ o }} {{ n }}</Badge>
          <span class="text-xs mx-1" style="color: var(--text-muted);">· 검증 상태</span>
          <Badge v-for="[s, n] in statusRows" :key="s" :tone="STATUS_TONE[s] ?? 'default'" :title="STATUS_HINT[s]">{{ s }} {{ n }}</Badge>
        </div>
      </Card>

      <details v-if="v.problems.length" class="note warm" open>
        <summary class="cursor-pointer">판정 기준 파일에 어긋난 것이 {{ v.problems.length }}건 있습니다 — 그 규칙은 코드의 기본으로 판정합니다</summary>
        <ul class="m-0 mt-1 pl-5"><li v-for="p in v.problems" :key="p">{{ p }}</li></ul>
      </details>

      <div class="flex items-center gap-2 flex-wrap">
        <Segmented size="sm" :options="SHOW" :model-value="show" @update:model-value="(x: string) => (show = x as Show)" />
        <span v-if="q?.trim()" class="text-xs" style="color: var(--text-muted);">찾는 말 「{{ q.trim() }}」 — 규칙 이름 · 잰 것 · 이벤트 이름에 든 것만</span>
      </div>

      <Card v-for="g in groups" :key="g.area" :title="g.area" compact>
        <div v-for="r in g.items" :key="r.rule" :ref="setRow(r.rule)" class="rule" :class="{ open: openRule === r.rule }">
          <button type="button" class="head" :aria-expanded="openRule === r.rule" @click="toggle(r)">
            <ChevronRight :size="15" class="shrink-0 mt-0.5" :style="{ color: 'var(--text-muted)', transform: openRule === r.rule ? 'rotate(90deg)' : 'none', transition: 'transform 120ms' }" />
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-sm font-medium" style="color: var(--text-primary);">{{ r.name }}</span>
                <Badge v-if="r.changed" tone="info">바꾼 기준</Badge>
                <Badge v-else-if="r.override" tone="default" title="선은 코드의 기본 — 메모 · 같이 볼 항목 · 권고만 정했다">메모 · 권고</Badge>
                <Badge v-if="r.fixed" tone="default">EXAchk 의 판정</Badge>
                <Badge v-if="!r.effective.lines.length" tone="warm">선 없음 — 판정하지 않는다</Badge>
              </div>
              <div class="text-xs mt-0.5 truncate" style="color: var(--text-muted);">{{ r.measure }}</div>
            </div>
            <span class="text-xs shrink-0 crit-line">{{ lineOf(r.effective) }}</span>
          </button>

          <div v-if="openRule === r.rule" class="body">
            <KmsCriteriaEditor v-if="editing === r.rule && editable" :rule="r" :rev="v.rev" :origins="v.origins" :statuses="v.statuses" :entries="entries"
              @saved="editing = null" @cancel="editing = null" />
            <template v-else>
              <table class="lines">
                <thead><tr><th>단계</th><th>기준</th><th>출처</th><th>어디서 온 기준</th><th>검증 상태</th></tr></thead>
                <tbody>
                  <tr v-for="(l, i) in r.effective.lines" :key="i">
                    <td>{{ VERDICT_LABEL[l.level] }}</td>
                    <td class="tn nowrap">{{ l.label ? `${l.label} ` : '' }}{{ l.op }} {{ l.value }}{{ l.label ? '' : r.unit }}</td>
                    <td>{{ sourceOnly(l) }}</td>
                    <td><Badge :tone="ORIGIN_TONE[l.origin ?? ''] ?? 'default'" :title="ORIGIN_HINT[l.origin ?? '']">{{ l.origin }}</Badge></td>
                    <td><Badge :tone="STATUS_TONE[l.status] ?? 'default'" :title="STATUS_HINT[l.status]">{{ l.status }}</Badge></td>
                  </tr>
                  <tr v-if="!r.effective.lines.length"><td colspan="5" style="color: var(--text-muted);">선이 없습니다 — {{ r.kms_only ? '받은 자료에서만 온 기준이라 코드에 두지 않았다. 여기에 선을 두면 2.진단결과가 판정한다' : '' }}</td></tr>
                </tbody>
              </table>
              <p v-if="r.changed && r.code.lines.length" class="m-0 text-xs hint">코드의 기본: {{ lineOf(r.code) }} — {{ [...new Set(r.code.lines.map((l) => l.origin))].join(' · ') }}</p>
              <div class="kv">
                <span>기준 버전</span><span>{{ r.effective.basis }}<template v-if="r.effective.basis !== r.code.basis"> <em>(코드: {{ r.code.basis }})</em></template></span>
                <span>필요한 자료</span><span>{{ r.needs }}</span>
                <template v-if="r.note"><span>참고</span><span>{{ r.note }}</span></template>
                <template v-if="r.override?.memo"><span>메모</span><span class="pre">{{ r.override.memo }}</span></template>
                <span>앱 권고</span><span class="pre">{{ r.override?.advice || r.advice || '—' }}<template v-if="r.override?.advice"> <em>(바꾼 것)</em></template></span>
                <span>보고서 권고</span><span class="pre">{{ r.override?.report_advice || r.report_advice || '앱 권고에서 화면 낱말을 걷어 싣는다' }}<template v-if="r.override?.report_advice"> <em>(바꾼 것)</em></template></span>
                <span>같이 볼 항목</span>
                <span class="flex flex-wrap gap-1.5 items-center">
                  <button v-for="s in r.see" :key="s.code" type="button" class="kms" @click="emit('open', s.code)"><BookOpen :size="12" />{{ s.title }}</button>
                  <span v-if="!r.see.length" style="color: var(--text-muted);">고른 것 없음</span>
                  <span v-if="r.names.length" class="text-xs" style="color: var(--text-muted);">· 이름이 {{ r.names.join(' · ') }} 인 항목은 저절로 잇는다</span>
                </span>
              </div>
              <div v-if="editable" class="flex gap-2">
                <Button variant="secondary" size="sm" @click="edit(r)"><Pencil :size="13" />고치기</Button>
              </div>
            </template>
          </div>
        </div>
      </Card>
      <p v-if="!groups.length" class="m-0 text-sm" style="color: var(--text-muted);">맞는 규칙이 없습니다{{ q?.trim() ? ' — 위 찾기 칸의 말을 줄여 보세요' : '' }}.</p>

      <!-- 적용하지 않은 기준 -->
      <Card title="적용하지 않은 기준" subtitle="받은 자료에 있지만 판정에 쓰지 않는 선 — 규칙이 없거나 잰 것이 다르다. 까닭을 같이 둔다" compact>
        <template v-if="editable" #actions>
          <Button variant="secondary" size="sm" :disabled="refEdit === 'new'" @click="startRef('new')"><Plus :size="13" />더하기</Button>
        </template>
        <div v-if="refConflict" class="note warm flex flex-col gap-2 mb-3">
          <div v-if="lastWrite?.remove">판정 기준을 연 뒤에 파일이 바뀌었습니다. 그래도 지우면 적용하지 않은 기준 목록을 이 화면의 것으로 덮어씁니다(규칙의 기준은 그대로).</div>
          <div v-else>판정 기준을 연 뒤에 파일이 바뀌었습니다. 지금 기준을 불러오면 여기서 고친 것은 버려지고, 내 것으로 저장하면 적용하지 않은 기준 목록을 이 화면의 것으로 덮어씁니다(규칙의 기준은 그대로).</div>
          <div class="flex gap-2"><Button variant="secondary" size="sm" @click="dropConflict">지금 기준 불러오기</Button>
            <Button variant="danger" size="sm" :busy="refSaving" @click="forceRefs">{{ lastWrite?.remove ? '그래도 지우기' : '내 것으로 저장' }}</Button></div>
        </div>
        <div v-if="refErrors.length && refEdit === null" class="note neg mb-3"><div v-for="e in refErrors" :key="e">{{ e }}</div></div>
        <div v-if="refEdit !== null" class="refed flex flex-col gap-2 mb-3">
          <div v-if="refErrors.length" class="note neg"><div v-for="e in refErrors" :key="e">{{ e }}</div></div>
          <div class="grid gap-2 md:grid-cols-3">
            <input v-model="draft.name" class="inp" maxlength="200" placeholder="이름 — 무엇을 재는 선인가" />
            <input v-model="draft.value" class="inp" maxlength="200" placeholder="값 — 예: 주의 3 · 문제 5" />
            <select v-model="draft.rule" class="inp"><option value="">관련 규칙 없음</option><option v-for="o in ruleOpts" :key="o.value" :value="o.value">{{ o.label }}</option></select>
          </div>
          <div class="grid gap-2 md:grid-cols-[1fr_auto_auto_12rem]">
            <input v-model="draft.source" class="inp" maxlength="400" placeholder="출처 — 어느 문서 · 자료의 무엇인지(고객 이름은 쓰지 않는다)" />
            <select v-model="draft.origin" class="inp" :title="ORIGIN_HINT[draft.origin]"><option v-for="o in v.origins" :key="o" :value="o">{{ o }}</option></select>
            <select v-model="draft.status" class="inp" :title="STATUS_HINT[draft.status]"><option v-for="s in v.statuses" :key="s" :value="s">{{ s }}</option></select>
            <input v-model="draft.basis" class="inp" maxlength="200" placeholder="기준 버전" />
          </div>
          <textarea v-model="draft.why" rows="2" class="inp" maxlength="2000" placeholder="까닭 — 왜 판정에 쓰지 않나(잰 것이 다르다 · 받는 자료에 없다 · 다른 도구가 판정한다 …)" />
          <div class="flex gap-2 justify-end">
            <Button variant="ghost" size="sm" @click="refEdit = null; refErrors = []; refConflict = false"><X :size="13" />취소</Button>
            <Button size="sm" :busy="refSaving" @click="saveRef()"><Save :size="13" />저장</Button>
          </div>
        </div>
        <table v-if="v.refs.length" class="lines">
          <thead><tr><th>이름</th><th>값</th><th>관련 규칙</th><th>출처</th><th>어디서 · 검증</th><th>까닭</th><th v-if="editable" /></tr></thead>
          <tbody>
            <tr v-for="(x, i) in v.refs" :key="x.id">
              <td>{{ x.name }}</td><td class="nowrap">{{ x.value }}</td><td>{{ x.rule ? ruleName(x.rule) : '—' }}</td>
              <td>{{ x.source }}<template v-if="x.basis"> <em class="hint">({{ x.basis }})</em></template></td>
              <td class="nowrap"><Badge :tone="ORIGIN_TONE[x.origin] ?? 'default'">{{ x.origin }}</Badge> <Badge :tone="STATUS_TONE[x.status] ?? 'default'">{{ x.status }}</Badge></td>
              <td class="pre">{{ x.why }}</td>
              <td v-if="editable" class="nowrap">
                <button type="button" class="ic" title="고치기" @click="startRef(i)"><Pencil :size="13" /></button>
                <button type="button" class="ic neg" title="지우기" @click="refRemove = i"><Trash2 :size="13" /></button>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-else-if="refEdit === null" class="m-0 text-sm" style="color: var(--text-muted);">없습니다.</p>
      </Card>

      <p v-if="editable" class="m-0 text-xs" style="color: var(--text-muted);">고치기 전의 파일은 라이브러리 폴더의 <span class="font-mono">_지난판/_판정기준</span> 에 남습니다. 같이 볼 항목에 쓴 코드는 {{ byCode.size }}개 항목 중에서 고릅니다.</p>
    </template>

    <ConfirmModal :open="refRemove !== null" danger title="이 기준을 지울까요?" confirm-label="지우기" :busy="refSaving" @confirm="removeRef" @cancel="refRemove = null">
      「{{ refRemove !== null ? v?.refs[refRemove]?.name : '' }}」 — 지우기 전 파일은 <span class="font-mono">_지난판/_판정기준</span> 에 남습니다.
    </ConfirmModal>
  </div>
</template>

<style scoped>
.note { padding: 10px 12px; border-radius: 6px; font-size: 13px; color: var(--text-primary); line-height: 1.55; }
.note.neg { background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); }
.note.warm { background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); }
.tn { font-variant-numeric: tabular-nums; color: var(--text-primary); }
.nowrap { white-space: nowrap; }
.pre { white-space: pre-wrap; }
.hint { color: var(--text-muted); line-height: 1.5; font-style: normal; }
.rule { border-top: 1px solid var(--border-default); }
.rule:first-child { border-top: none; }
.head { display: flex; align-items: flex-start; gap: 8px; width: 100%; padding: 9px 4px; text-align: left; }
.head:hover { background: var(--bg-surface); }
.crit-line { color: var(--text-secondary); font-variant-numeric: tabular-nums; max-width: 46%; text-align: right; }
.rule.open .crit-line { color: var(--text-primary); font-weight: 500; }
.body { display: flex; flex-direction: column; gap: 10px; margin: 2px 0 12px 27px; }
.lines { width: 100%; border-collapse: collapse; font-size: 12.5px; color: var(--text-secondary); }
.lines th { text-align: left; font-weight: 600; font-size: 11.5px; color: var(--text-muted); padding: 4px 8px; border-bottom: 1px solid var(--border-strong); }
.lines td { padding: 6px 8px; border-bottom: 1px solid var(--border-default); vertical-align: top; line-height: 1.5; }
.kv { display: grid; grid-template-columns: 7rem minmax(0, 1fr); gap: 6px 12px; font-size: 12.5px; color: var(--text-primary); line-height: 1.55; }
.kv > span:nth-child(odd) { color: var(--text-muted); font-weight: 600; font-size: 12px; }
.kv em { font-style: normal; color: var(--text-muted); }
.kms { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; padding: 2px 8px; border-radius: 999px; color: var(--accent-primary); background: var(--accent-primary-soft); }
.kms:hover { text-decoration: underline; }
.refed { padding: 10px 12px; border-radius: 8px; background: var(--bg-surface); border: 1px solid var(--accent-primary); }
.inp { width: 100%; padding: 6px 9px; border-radius: var(--radius-control, 6px); font-size: 13px; color: var(--text-primary); background: var(--bg-elevated); border: 1px solid var(--border-default); outline: none; line-height: 1.5; }
.inp:focus { border-color: var(--accent-primary); }
textarea.inp { resize: vertical; }
.ic { display: inline-flex; padding: 4px; border-radius: 4px; color: var(--text-muted); }
.ic:hover { color: var(--accent-primary); background: var(--bg-surface); }
.ic.neg:hover { color: var(--accent-negative); background: var(--accent-negative-soft); }
</style>
