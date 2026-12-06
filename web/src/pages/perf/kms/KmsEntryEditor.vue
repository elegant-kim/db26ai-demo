<script setup lang="ts">
/**
 * 지식 라이브러리 — 항목 쓰기 · 고치기(2026-12-04). 손으로 쓰는 파일과 같은 형식으로 저장된다(app/perf_kms.py 「쓰기」).
 * code 가 비었으면 새 항목 — 코드는 저장할 때 서버가 주제로 정한다. 고치기 전의 글은 서버가 `_지난판` 에 남긴다.
 * 저장 ⌘S · 미리보기 · 종류별 틀 · SQL 구문 검사(DB 에 닿을 때만). 저장하지 않고 떠나려 하면 묻는다.
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { CircleCheck, CircleMinus, CircleX, DatabaseZap, Eye, FileCode2, Pencil, Save, Trash2, X } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import Toggle from '@/components/ui/Toggle.vue'
import { errorMessage } from '@/lib/api'
import {
  BODY_TEMPLATE, checkKmsSql, commonValues, createKmsEntry, deleteKmsEntry, fieldErrors, getKmsEntry, isConflict,
  KIND_HINT, KIND_TONE, KINDS, lastTopic, leafOptions, rememberTopic, splitList, updateKmsEntry,
  type KmsEntry, type KmsEntryInput, type KmsIndex, type KmsKind, type KmsSqlCheck,
} from '@/lib/perfKms'
import { useSystemStore } from '@/stores/system'
import KmsEntryView from './KmsEntryView.vue'

const props = defineProps<{ code: string; ix: KmsIndex; presetTopic?: string; presetKind?: string }>()
const emit = defineEmits<{ saved: [code: string]; deleted: [topic: string]; cancel: [] }>()
const system = useSystemStore()

const isNew = computed(() => !props.code)
const f = reactive({ title: '', kind: '개념' as KmsKind, topic: '', summary: '', tags: '', basis: '', needs: '', related: [] as string[], body: '', draft: false })
const orig = ref<KmsEntry | null>(null)       // 연 판 — 저장할 때 rev 를 돌려보낸다
const snapshot = ref('')
const dirty = computed(() => snapshot.value !== '' && JSON.stringify(f) !== snapshot.value)
const loading = ref(false)
const loadError = ref<string | null>(null)
const errors = ref<string[]>([])
const conflict = ref<'' | 'save' | 'delete'>('')
const sqlCheck = ref<KmsSqlCheck | null>(null)
const mode = ref<'edit' | 'preview'>('edit')

const leafOpts = computed(() => leafOptions(props.ix.topics ?? []))
const leafInfo = computed(() => {
  const m = new Map<string, { name: string; group: string; group_name: string }>()
  for (const t of props.ix.topics ?? []) {
    if (!t.children.length) m.set(t.code, { name: t.name, group: t.code, group_name: t.name })
    for (const c of t.children) m.set(c.code, { name: c.name, group: t.code, group_name: t.name })
  }
  return m
})
const entries = computed(() => props.ix.entries ?? [])
const byCode = computed(() => new Map(entries.value.map((e) => [e.code, e])))
const basisHints = computed(() => commonValues(entries.value.map((e) => e.basis)))
const needsHints = computed(() => commonValues(entries.value.map((e) => e.needs)))

async function init() {
  loadError.value = null; errors.value = []; conflict.value = ''; sqlCheck.value = null; mode.value = 'edit'
  if (isNew.value) {
    const pick = [props.presetTopic, lastTopic()].find((t) => t && leafInfo.value.has(t)) ?? ''
    Object.assign(f, { title: '', kind: KINDS.includes(props.presetKind as KmsKind) ? props.presetKind : '개념', topic: pick, summary: '', tags: '', basis: '', needs: '', related: [], body: '', draft: false })
    orig.value = null
    snapshot.value = JSON.stringify(f)
    return
  }
  loading.value = true
  try {
    const d = await getKmsEntry(props.code, false)
    orig.value = d
    Object.assign(f, { title: d.title, kind: d.kind, topic: d.topic, summary: d.summary, tags: d.tags.join(', '), basis: d.basis, needs: d.needs, related: [...d.own_related], body: d.body, draft: d.draft })
    snapshot.value = JSON.stringify(f)
  } catch (e) { loadError.value = errorMessage(e, '항목을 읽지 못했습니다.') } finally { loading.value = false }
}
onMounted(init)
watch(() => props.code, init)
watch(() => f.body, () => { sqlCheck.value = null })

// ── 같이 볼 항목 ───────────────────────────────────────────────────────────────────────────────────────
const relPick = ref('')
const relOpts = computed(() => entries.value.filter((e) => e.code !== props.code && !f.related.includes(e.code))
  .map((e) => ({ value: e.code, label: `${e.code}  ${e.title}`, sub: `${e.group_name} › ${e.topic_name}` })))
watch(relPick, (v) => { if (v) { f.related = [...f.related, v]; relPick.value = '' } })
const dropRelated = (c: string) => { f.related = f.related.filter((x) => x !== c) }

// ── 본문 도구 ──────────────────────────────────────────────────────────────────────────────────────────
const bodyEl = ref<HTMLTextAreaElement | null>(null)
function insertTemplate() {
  const t = BODY_TEMPLATE[f.kind]
  f.body = f.body.trim() ? `${f.body.replace(/\s+$/, '')}\n\n${t}` : t
  bodyEl.value?.focus()
}
const hasSql = computed(() => /```sql\b/i.test(f.body))
const checking = ref(false)
async function runCheck() {
  checking.value = true
  try { sqlCheck.value = await checkKmsSql(f.body) } catch (e) { system.toast(errorMessage(e, 'SQL 을 검사하지 못했습니다.'), 'error') } finally { checking.value = false }
}

// ── 미리보기 — 항목 화면 그대로 ─────────────────────────────────────────────────────────────────────────────
const preview = computed<KmsEntry>(() => {
  const leaf = leafInfo.value.get(f.topic)
  return {
    success: true, code: props.code || '새 항목', title: f.title.trim() || '(제목 없음)', kind: f.kind,
    topic: f.topic, topic_name: leaf?.name ?? '주제 없음', group: leaf?.group ?? '', group_name: leaf?.group_name ?? '주제 없음',
    summary: f.summary, tags: splitList(f.tags), basis: f.basis, needs: f.needs, updated: '', draft: f.draft, body: f.body,
    related: f.related.map((c) => ({ code: c, title: byCode.value.get(c)?.title ?? c, kind: byCode.value.get(c)?.kind ?? '개념' })),
    terms: [], rev: '', own_related: [], linked_from: [], term_refs: 0,
  }
})

// ── 저장 · 지우기 ──────────────────────────────────────────────────────────────────────────────────────
const saving = ref(false)
const leaving = ref(false)          // 저장 · 지우기가 끝나 떠나는 중 — 묻지 않는다
const payload = (): KmsEntryInput => ({ title: f.title, kind: f.kind, topic: f.topic, summary: f.summary, tags: splitList(f.tags), basis: f.basis, needs: f.needs, related: f.related, body: f.body, draft: f.draft })
async function save(force = false) {
  if (saving.value || loading.value || loadError.value) return
  errors.value = []
  saving.value = true
  try {
    const r = isNew.value ? await createKmsEntry(payload()) : await updateKmsEntry(props.code, payload(), orig.value?.rev ?? '', force)
    if (f.topic) rememberTopic(f.topic)
    conflict.value = ''
    leaving.value = true
    system.toast(isNew.value ? `항목을 만들었습니다 — ${r.code}` : 'changed' in r && !r.changed ? '고친 것이 없습니다' : `항목을 저장했습니다 — ${r.code}`, 'success')
    emit('saved', r.code)
  } catch (e) {
    if (isConflict(e)) conflict.value = 'save'
    else errors.value = fieldErrors(e).length ? fieldErrors(e) : [errorMessage(e, '저장하지 못했습니다.')]
  } finally { saving.value = false }
}
const askDelete = ref(false)
const deleting = ref(false)
async function remove() {
  deleting.value = true
  try {
    const r = await deleteKmsEntry(props.code, orig.value?.rev ?? '')
    askDelete.value = false
    leaving.value = true
    const n = r.unlinked.length + r.terms_unlinked.length
    system.toast(`항목을 지웠습니다 — ${props.code}${n ? ` (이 항목을 가리키던 연결 ${n}곳도 걷었습니다)` : ''}`, 'success')
    emit('deleted', orig.value?.topic ?? '')
  } catch (e) {
    askDelete.value = false
    if (isConflict(e)) conflict.value = 'delete'
    else errors.value = [errorMessage(e, '지우지 못했습니다.')]
  } finally { deleting.value = false }
}

// ── 떠날 때 묻기 · 단축키 ───────────────────────────────────────────────────────────────────────────────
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
function onUnload(e: BeforeUnloadEvent) { if (!leaving.value && dirty.value) { e.preventDefault(); e.returnValue = '' } }
function onKey(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === 's') { e.preventDefault(); void save() }
}
onMounted(() => { window.addEventListener('keydown', onKey); window.addEventListener('beforeunload', onUnload) })
onBeforeUnmount(() => { window.removeEventListener('keydown', onKey); window.removeEventListener('beforeunload', onUnload) })

const STATUS = { ok: { icon: CircleCheck, color: 'var(--accent-positive)', text: '통과' }, fail: { icon: CircleX, color: 'var(--accent-negative)', text: '오류' },
  skip: { icon: CircleMinus, color: 'var(--text-muted)', text: '검사 안 함(SELECT · WITH 가 아님)' }, unchecked: { icon: CircleMinus, color: 'var(--text-muted)', text: '검사하지 못함' } } as const
const isMac = typeof navigator !== 'undefined' && /Mac/i.test(navigator.platform || navigator.userAgent)
</script>

<template>
  <div class="flex flex-col gap-4">
    <LoadingBlock v-if="loading" label="항목을 읽는 중…" compact />
    <div v-else-if="loadError" class="flex flex-col gap-2 items-start">
      <div class="note neg">{{ loadError }}</div>
      <Button variant="secondary" size="sm" @click="emit('cancel')">돌아가기</Button>
    </div>

    <template v-else>
      <header class="flex items-center gap-2 flex-wrap">
        <h2 class="m-0 text-base font-semibold" style="color: var(--text-primary);">{{ isNew ? '새 항목' : '항목 고치기' }}</h2>
        <span v-if="!isNew" class="kcode">{{ code }}</span>
        <span v-else class="text-xs" style="color: var(--text-muted);">코드는 저장할 때 주제로 정해집니다</span>
        <Badge v-if="dirty" tone="warm">저장하지 않음</Badge>
        <span class="grow" />
        <div class="seg">
          <button type="button" :class="{ on: mode === 'edit' }" @click="mode = 'edit'"><Pencil :size="13" />쓰기</button>
          <button type="button" :class="{ on: mode === 'preview' }" @click="mode = 'preview'"><Eye :size="13" />미리보기</button>
        </div>
        <Button variant="ghost" size="sm" @click="emit('cancel')">취소</Button>
        <Button size="sm" :busy="saving" @click="save()"><Save :size="13" />저장<kbd class="kbd">{{ isMac ? '⌘S' : 'Ctrl+S' }}</kbd></Button>
      </header>

      <div v-if="errors.length" class="note neg">
        <div v-for="e in errors" :key="e">{{ e }}</div>
      </div>
      <div v-if="conflict" class="note warm flex flex-col gap-2">
        <div>이 항목을 연 뒤에 글이 바뀌었습니다(다른 창이나 파일에서). {{ conflict === 'save' ? '지금 글을 불러오면 여기서 고친 것은 버려집니다.' : '지금 글을 다시 불러온 뒤 지우세요.' }}</div>
        <div class="flex gap-2 flex-wrap">
          <Button variant="secondary" size="sm" @click="init">지금 글 불러오기</Button>
          <Button v-if="conflict === 'save'" variant="danger" size="sm" :busy="saving" @click="save(true)">내 글로 저장(바뀐 글은 지난판에 남는다)</Button>
        </div>
      </div>

      <div v-show="mode === 'edit'" class="flex flex-col gap-4">
        <label class="fld">
          <span class="lab">제목 <em>대기 이벤트 · 뷰 · 파라미터는 Oracle 이 쓰는 이름 그대로</em></span>
          <input v-model="f.title" type="text" class="inp" maxlength="200" placeholder="예: db file sequential read" />
        </label>

        <div class="grid gap-4 md:grid-cols-2">
          <div class="fld">
            <span class="lab">종류</span>
            <div class="flex flex-wrap gap-1">
              <button v-for="k in KINDS" :key="k" type="button" class="chip" :class="{ on: f.kind === k }" :title="KIND_HINT[k]" @click="f.kind = k">
                <span class="dot" :data-tone="KIND_TONE[k]" />{{ k }}
              </button>
            </div>
          </div>
          <div class="fld">
            <span class="lab">주제 <em>맨 아래 단계</em></span>
            <SearchableSelect v-model="f.topic" :options="leafOpts" placeholder="주제를 고르세요" />
          </div>
        </div>

        <div class="flex items-center gap-3 flex-wrap">
          <Toggle v-model="f.draft" label="초안" />
          <span class="text-xs" style="color: var(--text-muted);">정리 전이면 초안으로 — 요약 · 기준 버전 · 본문이 비어도 저장되고 「초안」 목록에 모입니다.</span>
        </div>

        <label class="fld">
          <span class="lab">요약 <em>목록에 보이는 한두 문장 — 이것만 읽어도 쓸모 있게(뜻 + 무엇을 보면 되는지)</em></span>
          <textarea v-model="f.summary" rows="2" class="inp" maxlength="1000" />
        </label>

        <div class="grid gap-4 md:grid-cols-3">
          <label class="fld">
            <span class="lab">기준 버전</span>
            <input v-model="f.basis" type="text" class="inp" list="kms-basis" placeholder="예: 11g~19c 공통" />
            <datalist id="kms-basis"><option v-for="v in basisHints" :key="v" :value="v" /></datalist>
          </label>
          <label class="fld">
            <span class="lab">필요한 권한 · 라이선스 <em>없으면 비운다</em></span>
            <input v-model="f.needs" type="text" class="inp" list="kms-needs" placeholder="예: Diagnostics Pack" />
            <datalist id="kms-needs"><option v-for="v in needsHints" :key="v" :value="v" /></datalist>
          </label>
          <label class="fld">
            <span class="lab">꼬리표 <em>쉼표로 나눈다 — 찾기에 걸리는 낱말</em></span>
            <input v-model="f.tags" type="text" class="inp" placeholder="예: single block read, 인덱스, User I/O" />
          </label>
        </div>

        <div class="fld">
          <span class="lab">같이 볼 항목</span>
          <div class="flex flex-wrap gap-1.5 items-center">
            <span v-for="c in f.related" :key="c" class="rel">
              <span class="kcode">{{ c }}</span>{{ byCode.get(c)?.title ?? '(없는 항목)' }}
              <button type="button" title="빼기" @click="dropRelated(c)"><X :size="13" /></button>
            </span>
            <div class="w-72"><SearchableSelect v-model="relPick" :options="relOpts" placeholder="+ 항목 더하기" /></div>
          </div>
        </div>

        <div class="fld">
          <div class="flex items-center gap-2 flex-wrap">
            <span class="lab m-0">본문 <em>Markdown — `## 주의` 아래는 강조 상자, ```sql 블록 하나에 문장 하나</em></span>
            <span class="grow" />
            <Button variant="ghost" size="sm" :title="`${f.kind} 의 틀을 넣는다`" @click="insertTemplate"><FileCode2 :size="13" />{{ f.kind }} 틀 넣기</Button>
            <Button v-if="hasSql" variant="secondary" size="sm" :busy="checking" title="```sql 블록을 DB 에서 구문 검사한다(SELECT · WITH 만, 실행하지 않는다)" @click="runCheck"><DatabaseZap :size="13" />SQL 구문 검사</Button>
          </div>
          <textarea ref="bodyEl" v-model="f.body" rows="22" class="inp mono" spellcheck="false" :placeholder="BODY_TEMPLATE[f.kind]" />
          <div v-if="sqlCheck" class="check">
            <div class="text-xs font-semibold" style="color: var(--text-secondary);">
              SQL 구문 검사 — 통과 {{ sqlCheck.ok }} · 오류 {{ sqlCheck.fail }} · 검사 안 함 {{ sqlCheck.skip + sqlCheck.unchecked }}
            </div>
            <p v-if="sqlCheck.reason" class="m-0 text-xs" style="color: var(--text-muted);">{{ sqlCheck.reason }}</p>
            <div v-for="b in sqlCheck.blocks" :key="b.no" class="flex items-start gap-2 text-xs" style="line-height: 1.5;">
              <component :is="STATUS[b.status].icon" :size="14" :style="{ color: STATUS[b.status].color, flex: 'none', marginTop: '1px' }" />
              <span style="color: var(--text-muted);">#{{ b.no }}</span>
              <span class="mono grow" style="color: var(--text-secondary); word-break: break-all;">{{ b.head }}</span>
              <span :style="{ color: STATUS[b.status].color }">{{ b.error || STATUS[b.status].text }}</span>
            </div>
          </div>
        </div>
      </div>

      <KmsEntryView v-if="mode === 'preview'" :entry="preview" preview />

      <footer class="flex items-center gap-2 flex-wrap pt-3" style="border-top: 1px solid var(--border-default);">
        <Button v-if="!isNew" variant="ghost" size="sm" @click="askDelete = true"><Trash2 :size="13" style="color: var(--accent-negative);" />지우기</Button>
        <span class="text-xs" style="color: var(--text-muted);">{{ isNew ? '' : '고치기 전의 글은 라이브러리 폴더의 _지난판 에 남습니다.' }}</span>
        <span class="grow" />
        <Button variant="ghost" size="sm" @click="emit('cancel')">취소</Button>
        <Button size="sm" :busy="saving" @click="save()"><Save :size="13" />저장</Button>
      </footer>
    </template>

    <ConfirmModal :open="askDelete" danger :title="`이 항목을 지울까요? — ${code}`" confirm-label="지우기" :busy="deleting" @confirm="remove" @cancel="askDelete = false">
      글은 라이브러리 폴더의 <span class="font-mono">_지난판</span> 에 남습니다.
      <template v-if="orig && (orig.linked_from.length || orig.term_refs)">
        이 항목을 가리키는 연결도 걷습니다 —
        <template v-if="orig.linked_from.length">항목 {{ orig.linked_from.length }}개({{ orig.linked_from.slice(0, 6).join(', ') }}{{ orig.linked_from.length > 6 ? ' …' : '' }})</template>
        <template v-if="orig.linked_from.length && orig.term_refs"> · </template>
        <template v-if="orig.term_refs">용어 {{ orig.term_refs }}개</template>.
      </template>
    </ConfirmModal>
    <ConfirmModal :open="!!leaveAsk" danger title="고친 것을 버리고 나갈까요?" confirm-label="버리고 나가기" @confirm="answerLeave(true)" @cancel="answerLeave(false)">
      저장하지 않은 글은 남지 않습니다.
    </ConfirmModal>
  </div>
</template>

<style scoped>
.kcode { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 11px; font-weight: 500; padding: 2px 6px; border-radius: 4px; background: var(--accent-primary-soft); color: var(--accent-primary); white-space: nowrap; }
.fld { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.lab { font-size: 12px; font-weight: 600; color: var(--text-secondary); }
.lab em { font-style: normal; font-weight: 400; color: var(--text-muted); margin-left: 6px; }
.inp { width: 100%; padding: 8px 10px; border-radius: var(--radius-control, 6px); font-size: 14px; color: var(--text-primary); background: var(--bg-surface); border: 1px solid var(--border-default); outline: none; line-height: 1.55; }
.inp:focus { border-color: var(--accent-primary); }
textarea.inp { resize: vertical; }
.mono { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 13px; }
.chip { display: inline-flex; align-items: center; gap: 4px; padding: 4px 10px; border-radius: 999px; font-size: 12.5px; color: var(--text-secondary); background: var(--bg-surface); border: 1px solid var(--border-default); }
.chip:hover { color: var(--text-primary); }
.chip.on { background: var(--accent-primary-soft); color: var(--accent-primary); border-color: var(--accent-primary); font-weight: 600; }
.dot { width: 7px; height: 7px; border-radius: 999px; background: var(--text-muted); }
.dot[data-tone='primary'] { background: var(--accent-primary); }
.dot[data-tone='info'] { background: var(--accent-info); }
.dot[data-tone='positive'] { background: var(--accent-positive); }
.dot[data-tone='warm'] { background: var(--accent-warm); }
.dot[data-tone='code'] { background: var(--text-secondary); }
.rel { display: inline-flex; align-items: center; gap: 6px; padding: 3px 4px 3px 4px; border-radius: 6px; font-size: 13px; color: var(--text-primary); background: var(--bg-surface); border: 1px solid var(--border-default); }
.rel button { color: var(--text-muted); display: inline-flex; padding: 1px; border-radius: 4px; }
.rel button:hover { color: var(--accent-negative); }
.note { padding: 10px 12px; border-radius: 6px; font-size: 13px; color: var(--text-primary); line-height: 1.55; }
.note.neg { background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); }
.note.warm { background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); }
.seg { display: inline-flex; padding: 2px; border-radius: 7px; background: var(--bg-surface); border: 1px solid var(--border-default); }
.seg button { display: inline-flex; align-items: center; gap: 4px; padding: 4px 10px; border-radius: 5px; font-size: 12px; color: var(--text-secondary); }
.seg button.on { background: var(--bg-elevated); color: var(--text-primary); font-weight: 600; box-shadow: var(--shadow-card); }
.kbd { margin-left: 4px; font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 10px; opacity: 0.75; }
.check { display: flex; flex-direction: column; gap: 4px; padding: 10px 12px; border-radius: 6px; background: var(--bg-surface); border: 1px solid var(--border-default); }
</style>
