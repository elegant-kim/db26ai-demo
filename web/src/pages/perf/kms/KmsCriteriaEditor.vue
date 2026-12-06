<script setup lang="ts">
/**
 * 참고-KMS › 판정 기준 — 규칙 하나 고치기(2026-12-06, 5단계). 저장하면 지식 라이브러리 폴더의 `판정기준.json` 의 그 규칙이 바뀌고(서버 app/perf_criteria.py),
 * 고치기 전 파일은 `_지난판/_판정기준` 에 남는다. 이 Mac 에서 연 화면의 판정에만 쓰인다.
 * 고치는 것: 선(코드의 기본을 그대로 쓰거나 바꾼다 — 선마다 출처 · 어디서 온 기준 · 검증 상태) · 기준 버전 · 메모(엔지니어끼리, 보고서에 싣지 않는다) ·
 * 같이 볼 항목 · 앱 권고 · 보고서 권고. 「코드의 기본으로」 는 이 규칙의 덮어쓰기를 걷는다. 저장 ⌘S, 고친 채 떠나면 묻는다.
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { Plus, RotateCcw, Save, Trash2, X } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import Toggle from '@/components/ui/Toggle.vue'
import { errorMessage } from '@/lib/api'
import { fieldErrors, isConflict, type KmsEntryMeta } from '@/lib/perfKms'
import { ORIGIN_HINT, STATUS_HINT, saveCriteriaRule, type CritLineInput, type CritOverride, type CritRule } from '@/lib/perfCriteria'
import { usePerfCriteriaStore } from '@/stores/perfCriteria'
import { useSystemStore } from '@/stores/system'

const props = defineProps<{ rule: CritRule; rev: string; origins: string[]; statuses: string[]; entries: KmsEntryMeta[] }>()
const emit = defineEmits<{ saved: []; cancel: [] }>()
const crit = usePerfCriteriaStore()
const system = useSystemStore()

interface Row { level: 'warn' | 'bad'; key: string; op: '>=' | '>'; value: string; source: string; origin: string; status: string }
const f = reactive({ own: false, lines: [] as Row[], basis: '', memo: '', see: [] as string[], advice: '', report_advice: '' })
const snapshot = ref('')
const dirty = computed(() => snapshot.value !== '' && JSON.stringify(f) !== snapshot.value)
const errors = ref<string[]>([])
const conflict = ref(false)

const keyLabel = (k: string) => props.rule.keys.find((x) => x.key === k)?.label ?? ''
const multi = computed(() => props.rule.keys.length > 1 || (props.rule.keys[0]?.key ?? 'v') !== 'v')
const codeRows = (): Row[] => props.rule.code.lines.map((l) => ({
  level: l.level, key: l.key ?? 'v', op: l.op === '>' ? '>' : '>=', value: String(l.value), source: l.source, origin: l.origin ?? '', status: l.status,
}))
function init() {
  const o = props.rule.override
  errors.value = []; conflict.value = false
  Object.assign(f, {
    own: !!o?.lines?.length || props.rule.kms_only,
    lines: o?.lines?.length ? o.lines.map((l) => ({ level: l.level, key: l.key, op: l.op === '>' ? '>' : '>=', value: String(l.value), source: l.source, origin: l.origin, status: l.status }))
      : props.rule.kms_only ? [] : codeRows(),
    basis: o?.basis ?? '', memo: o?.memo ?? '', see: [...(o?.see ?? [])], advice: o?.advice ?? '', report_advice: o?.report_advice ?? '',
  })
  snapshot.value = JSON.stringify(f)
}
onMounted(init)
watch(() => [props.rule, props.rev], () => { if (!dirty.value) init() })      // 고치는 중에 다시 읽혔으면 그대로 둔다 — 저장할 때 판이 다르면 409 로 묻는다

// 선 — 코드의 기본에서 시작한다. 값을 바꾸면 출처도 바꾼다(코드의 출처는 코드의 값의 것이다)
watch(() => f.own, (on) => { if (on && !f.lines.length && !props.rule.kms_only) f.lines = codeRows() })
const codeOf = (r: Row) => props.rule.code.lines.find((l) => (l.key ?? 'v') === r.key && l.level === r.level)
const needSource = (r: Row) => { const c = codeOf(r); return !!c && Number(r.value) !== c.value && r.source.trim() === c.source }
function addLine() {
  const used = new Set(f.lines.map((l) => `${l.key}/${l.level}`))
  const key = props.rule.keys.find((k) => !used.has(`${k.key}/warn`) || !used.has(`${k.key}/bad`))?.key ?? props.rule.keys[0]?.key ?? 'v'
  f.lines.push({ level: used.has(`${key}/warn`) ? 'bad' : 'warn', key, op: '>=', value: '', source: '', origin: '받은 자료', status: '미검증' })
}
const dropLine = (i: number) => f.lines.splice(i, 1)

// 같이 볼 항목
const byCode = computed(() => new Map(props.entries.map((e) => [e.code, e])))
const seePick = ref('')
const seeOpts = computed(() => props.entries.filter((e) => !e.draft && !f.see.includes(e.code))
  .map((e) => ({ value: e.code, label: `${e.code}  ${e.title}`, sub: `${e.group_name} › ${e.topic_name}` })))
watch(seePick, (v) => { if (v) { f.see = [...f.see, v]; seePick.value = '' } })
const dropSee = (c: string) => { f.see = f.see.filter((x) => x !== c) }

// ── 저장 ──
function payload(): CritOverride {
  const o: CritOverride = {}
  const same = JSON.stringify(f.lines) === JSON.stringify(codeRows())      // 코드의 선을 그대로 옮긴 것은 바꾼 것이 아니다(보고서의 ＊ 가 거짓이 된다)
  if (f.own && !props.rule.fixed && !same) {
    o.lines = f.lines.map((l): CritLineInput => ({ level: l.level, key: l.key, op: l.op, value: l.value.trim(), source: l.source.trim(), origin: l.origin, status: l.status }))
  }
  for (const k of ['basis', 'memo', 'advice', 'report_advice'] as const) if (f[k].trim()) o[k] = f[k].trim()
  if (f.see.length) o.see = [...f.see]
  return o
}
const saving = ref(false)
const leaving = ref(false)
async function save(force = false) {
  if (saving.value) return
  errors.value = []
  const o = payload()
  if (!Object.keys(o).length) {
    if (props.rule.override) { askReset.value = true; return }
    system.toast('바꾼 것이 없습니다 — 코드의 기본 그대로입니다', 'info')
    return
  }
  if (f.own && !f.lines.length && !props.rule.fixed) { errors.value = ['선이 하나도 없습니다 — 선을 더하거나 「코드의 기본 선 그대로」 로 두세요.']; return }
  saving.value = true
  try {
    const r = await saveCriteriaRule(props.rule.rule, o, props.rev, force)
    conflict.value = false
    leaving.value = true
    system.toast(r.changed ? `판정 기준을 저장했습니다 — ${props.rule.name}` : '고친 것이 없습니다', r.changed ? 'success' : 'info')
    await crit.load()
    emit('saved')
  } catch (e) {
    if (isConflict(e)) conflict.value = true
    else errors.value = fieldErrors(e).length ? fieldErrors(e) : [errorMessage(e, '저장하지 못했습니다.')]
  } finally { saving.value = false }
}
const askReset = ref(false)
async function reset() {
  saving.value = true
  try {
    await saveCriteriaRule(props.rule.rule, null, props.rev)
    askReset.value = false
    leaving.value = true
    system.toast(`코드의 기본 기준으로 되돌렸습니다 — ${props.rule.name}`, 'success')
    await crit.load()
    emit('saved')
  } catch (e) {
    askReset.value = false
    if (isConflict(e)) conflict.value = true
    else errors.value = [errorMessage(e, '되돌리지 못했습니다.')]
  } finally { saving.value = false }
}
async function reload() { leaving.value = true; await crit.load(); leaving.value = false; init() }

// ── 떠날 때 묻기 · 단축키 ──
const leaveAsk = ref<((ok: boolean) => void) | null>(null)
function guard() {
  if (leaving.value || !dirty.value) return true
  return new Promise<boolean>((resolve) => { leaveAsk.value = resolve })
}
function answerLeave(ok: boolean) {
  const resolve = leaveAsk.value
  leaveAsk.value = null
  if (ok) leaving.value = true
  resolve?.(ok)
}
onBeforeRouteUpdate(guard)
onBeforeRouteLeave(guard)
function cancel() { if (!dirty.value) { emit('cancel'); return } leaveAsk.value = (ok) => { if (ok) emit('cancel') } }
function onUnload(e: BeforeUnloadEvent) { if (!leaving.value && dirty.value) { e.preventDefault(); e.returnValue = '' } }
function onKey(e: KeyboardEvent) { if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === 's') { e.preventDefault(); void save() } }
onMounted(() => { window.addEventListener('keydown', onKey); window.addEventListener('beforeunload', onUnload) })
onBeforeUnmount(() => { window.removeEventListener('keydown', onKey); window.removeEventListener('beforeunload', onUnload) })
const isMac = typeof navigator !== 'undefined' && /Mac/i.test(navigator.platform || navigator.userAgent)
</script>

<template>
  <div class="flex flex-col gap-4 ed">
    <header class="flex items-center gap-2 flex-wrap">
      <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ rule.name }} — 판정 기준 고치기</span>
      <Badge v-if="dirty" tone="warm">저장하지 않음</Badge>
      <span class="grow" />
      <Button v-if="rule.override" variant="ghost" size="sm" title="이 규칙의 덮어쓰기를 걷고 코드의 기본 기준으로" @click="askReset = true"><RotateCcw :size="13" />코드의 기본으로</Button>
      <Button variant="ghost" size="sm" @click="cancel">취소</Button>
      <Button size="sm" :busy="saving" @click="save()"><Save :size="13" />저장<kbd class="kbd">{{ isMac ? '⌘S' : 'Ctrl+S' }}</kbd></Button>
    </header>

    <div v-if="errors.length" class="note neg"><div v-for="e in errors" :key="e">{{ e }}</div></div>
    <div v-if="conflict" class="note warm flex flex-col gap-2">
      <div>판정 기준을 연 뒤에 파일이 바뀌었습니다(다른 창이나 손으로). 지금 기준을 불러오면 여기서 고친 것은 버려집니다.</div>
      <div class="flex gap-2 flex-wrap">
        <Button variant="secondary" size="sm" @click="reload">지금 기준 불러오기</Button>
        <Button variant="danger" size="sm" :busy="saving" @click="save(true)">내 것으로 저장(바뀐 파일은 지난판에 남는다)</Button>
      </div>
    </div>

    <!-- 선 -->
    <div class="fld">
      <div class="flex items-center gap-3 flex-wrap">
        <span class="lab m-0">선 <em>{{ rule.measure }}{{ rule.unit ? ` (${rule.unit})` : '' }}</em></span>
        <span class="grow" />
        <Toggle v-if="!rule.fixed && !rule.kms_only" v-model="f.own" label="이 규칙의 선을 바꾼다" />
      </div>
      <p v-if="rule.fixed" class="m-0 text-xs hint">EXAchk 의 판정 그대로입니다 — 선은 바꾸지 못합니다. 메모 · 같이 볼 항목 · 권고는 고칠 수 있습니다.</p>
      <p v-else-if="rule.kms_only" class="m-0 text-xs hint">이 규칙은 선이 코드에 없습니다(받은 자료에서만 온 기준). 여기에 선을 두면 2.진단결과가 판정합니다 — 선이 없으면 이 규칙은 나오지 않습니다.</p>
      <p v-else-if="!f.own" class="m-0 text-xs hint">코드의 기본 선을 그대로 씁니다. 바꾸려면 위 스위치를 켜세요 — 코드의 선에서 시작합니다.</p>

      <div v-if="f.own && !rule.fixed" class="flex flex-col gap-2">
        <div v-for="(l, i) in f.lines" :key="i" class="line">
          <div class="flex items-center gap-1.5 flex-wrap">
            <select v-model="l.level" class="inp sm" title="단계"><option value="warn">주의</option><option value="bad">문제</option></select>
            <select v-if="multi" v-model="l.key" class="inp sm" title="무엇을 보는 선인가">
              <option v-for="k in rule.keys" :key="k.key" :value="k.key">{{ k.label || k.key }}</option>
            </select>
            <select v-model="l.op" class="inp sm" title="견주는 법"><option value=">=">≥</option><option value=">">&gt;</option></select>
            <input v-model="l.value" type="text" inputmode="decimal" class="inp sm num" placeholder="값" />
            <span class="text-xs" style="color: var(--text-muted);">{{ multi ? keyLabel(l.key) : rule.unit }}</span>
            <span class="grow" />
            <button type="button" class="x" title="이 선 빼기" @click="dropLine(i)"><Trash2 :size="14" /></button>
          </div>
          <div class="flex items-center gap-1.5 flex-wrap mt-1.5">
            <input v-model="l.source" type="text" class="inp sm grow" maxlength="400" placeholder="출처 — 어느 문서 · 자료의 무엇인지(고객 이름은 쓰지 않는다)" />
            <select v-model="l.origin" class="inp sm" :title="ORIGIN_HINT[l.origin] || '어디서 온 기준인가'">
              <option v-for="o in origins" :key="o" :value="o">{{ o }}</option>
            </select>
            <select v-model="l.status" class="inp sm" :title="STATUS_HINT[l.status] || '검증 상태'">
              <option v-for="s in statuses" :key="s" :value="s">{{ s }}</option>
            </select>
          </div>
          <p v-if="needSource(l)" class="m-0 mt-1 text-xs" style="color: var(--accent-warm);">값을 바꿨으면 출처도 바꿔 주세요 — 이 출처는 코드의 값({{ codeOf(l)?.value }})의 것입니다.</p>
        </div>
        <div><Button variant="secondary" size="sm" @click="addLine"><Plus :size="13" />선 더하기</Button></div>
      </div>
    </div>

    <div class="grid gap-4 md:grid-cols-2">
      <label class="fld">
        <span class="lab">기준 버전 <em>비우면 코드의 것 — {{ rule.code.basis }}</em></span>
        <input v-model="f.basis" type="text" class="inp" maxlength="200" :placeholder="rule.code.basis" />
      </label>
      <div class="fld">
        <span class="lab">같이 볼 항목 <em>진단결과에 먼저 잇는다</em></span>
        <div class="flex flex-wrap gap-1.5 items-center">
          <span v-for="c in f.see" :key="c" class="rel">
            <span class="kcode">{{ c }}</span>{{ byCode.get(c)?.title ?? '(없는 항목)' }}
            <button type="button" title="빼기" @click="dropSee(c)"><X :size="13" /></button>
          </span>
          <div class="w-72"><SearchableSelect v-model="seePick" :options="seeOpts" placeholder="+ 항목 더하기" /></div>
        </div>
        <p v-if="rule.names.length" class="m-0 text-xs hint">이름이 {{ rule.names.join(' · ') }} 인 항목은 고르지 않아도 저절로 잇습니다.</p>
      </div>
    </div>

    <label class="fld">
      <span class="lab">메모 <em>엔지니어끼리 보는 글 — 왜 이 선인지 · 언제 다시 볼지. 보고서에는 싣지 않는다</em></span>
      <textarea v-model="f.memo" rows="2" class="inp" maxlength="2000" />
    </label>
    <div class="grid gap-4 md:grid-cols-2">
      <label class="fld">
        <span class="lab">앱 권고 <em>비우면 코드의 것 — 2.진단결과에 붙는다(문제 · 주의)</em></span>
        <textarea v-model="f.advice" rows="4" class="inp" maxlength="2000" :placeholder="rule.advice" />
      </label>
      <label class="fld">
        <span class="lab">보고서 권고 <em>비우면 코드의 것 — 고객에게 하는 말로</em></span>
        <textarea v-model="f.report_advice" rows="4" class="inp" maxlength="2000" :placeholder="rule.report_advice || '코드에 따로 없다 — 앱 권고에서 화면 낱말을 걷어 싣는다'" />
      </label>
    </div>

    <ConfirmModal :open="askReset" danger title="코드의 기본으로 되돌릴까요?" confirm-label="되돌리기" :busy="saving" @confirm="reset" @cancel="askReset = false">
      규칙 「{{ rule.name }}」 — 여기에 정한 선 · 기준 버전 · 메모 · 같이 볼 항목 · 권고를 걷습니다. 지금 파일은 라이브러리 폴더의 <span class="font-mono">_지난판/_판정기준</span> 에 남습니다.
    </ConfirmModal>
    <ConfirmModal :open="!!leaveAsk" danger title="고친 것을 버리고 나갈까요?" confirm-label="버리고 나가기" @confirm="answerLeave(true)" @cancel="answerLeave(false)">
      저장하지 않은 판정 기준은 남지 않습니다.
    </ConfirmModal>
  </div>
</template>

<style scoped>
.ed { padding: 12px 14px; border-radius: 8px; background: var(--bg-card); border: 1px solid var(--accent-primary); }
.fld { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.lab { font-size: 12px; font-weight: 600; color: var(--text-secondary); }
.lab em { font-style: normal; font-weight: 400; color: var(--text-muted); margin-left: 6px; }
.hint { color: var(--text-muted); line-height: 1.5; }
.inp { width: 100%; padding: 8px 10px; border-radius: var(--radius-control, 6px); font-size: 14px; color: var(--text-primary); background: var(--bg-surface); border: 1px solid var(--border-default); outline: none; line-height: 1.55; }
.inp:focus { border-color: var(--accent-primary); }
.inp.sm { width: auto; padding: 5px 8px; font-size: 13px; }
.inp.num { width: 96px; font-variant-numeric: tabular-nums; }
.inp.grow { flex: 1 1 260px; }
textarea.inp { resize: vertical; }
.line { padding: 8px 10px; border-radius: 6px; background: var(--bg-surface); border: 1px solid var(--border-default); }
.line .inp { background: var(--bg-elevated); }
.x { display: inline-flex; padding: 4px; border-radius: 4px; color: var(--text-muted); }
.x:hover { color: var(--accent-negative); background: var(--accent-negative-soft); }
.kcode { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 11px; font-weight: 500; padding: 2px 6px; border-radius: 4px; background: var(--accent-primary-soft); color: var(--accent-primary); white-space: nowrap; }
.rel { display: inline-flex; align-items: center; gap: 6px; padding: 3px 4px; border-radius: 6px; font-size: 13px; color: var(--text-primary); background: var(--bg-surface); border: 1px solid var(--border-default); }
.rel button { color: var(--text-muted); display: inline-flex; padding: 1px; border-radius: 4px; }
.rel button:hover { color: var(--accent-negative); }
.note { padding: 10px 12px; border-radius: 6px; font-size: 13px; color: var(--text-primary); line-height: 1.55; }
.note.neg { background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); }
.note.warm { background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); }
.kbd { margin-left: 4px; font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 10px; opacity: 0.75; }
</style>
