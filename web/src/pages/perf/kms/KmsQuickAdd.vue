<script setup lang="ts">
/**
 * 지식 라이브러리 — 빠른 추가(2026-12-04, investhub Quick Add 를 본뜸). 글을 붙여 넣고 바로 초안으로 저장한다 — 정리는 나중에.
 * 제목을 비우면 본문 첫 줄, 종류는 글을 보고 어림한다(바꿀 수 있다), 주제는 지금 보던 주제 · 마지막에 쓴 주제.
 * 저장 ⌘Enter. 붙여 넣은 글이 있으면 닫을 때 한 번 묻는다.
 */
import { computed, nextTick, onActivated, onBeforeUnmount, onDeactivated, onMounted, reactive, ref, watch } from 'vue'
import { Zap, X } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { useDialogFocus } from '@/composables/useDialogFocus'
import { errorMessage } from '@/lib/api'
import {
  createKmsEntry, fieldErrors, firstLine, guessKind, KIND_HINT, KIND_TONE, KINDS, lastTopic, leafOptions, rememberTopic, splitList,
  type KmsIndex, type KmsKind,
} from '@/lib/perfKms'
import { useSystemStore } from '@/stores/system'

const props = defineProps<{ open: boolean; ix: KmsIndex; topic?: string }>()
const emit = defineEmits<{ close: []; saved: [code: string] }>()
const system = useSystemStore()

const f = reactive({ title: '', body: '', kind: '개념' as KmsKind, topic: '', tags: '' })
const kindTouched = ref(false)       // 사람이 종류를 고르면 더는 어림하지 않는다
const busy = ref(false)
const errors = ref<string[]>([])
const askClose = ref(false)
const bodyEl = ref<HTMLTextAreaElement | null>(null)
const leafOpts = computed(() => leafOptions(props.ix.topics ?? []))
const leafs = computed(() => new Set(leafOpts.value.map((o) => o.value)))
const titleHint = computed(() => firstLine(f.body))
// body 에 띄운 창이라 페이지를 떠나도 남는다 — 떠난 동안은 그리지 않는다(쓰던 글은 남긴다)
const away = ref(false)
onDeactivated(() => { away.value = true })
onActivated(() => { away.value = false })
const panel = ref<HTMLElement | null>(null)
useDialogFocus(() => props.open && !away.value, panel)

watch(() => props.open, async (o) => {
  if (!o) return
  Object.assign(f, { title: '', body: '', kind: '개념', tags: '', topic: [props.topic, lastTopic()].find((t) => t && leafs.value.has(t)) ?? '' })
  kindTouched.value = false; errors.value = []; askClose.value = false
  await nextTick()
  bodyEl.value?.focus()
}, { immediate: true })
watch(() => f.body, (b) => { if (!kindTouched.value) f.kind = guessKind(b) })
function pickKind(k: KmsKind) { f.kind = k; kindTouched.value = true }

async function save() {
  if (busy.value) return
  const title = f.title.trim() || titleHint.value
  errors.value = []
  if (!title) { errors.value = ['글을 붙여 넣거나 제목을 적어 주세요.']; return }
  if (!f.topic) { errors.value = ['주제를 고르세요 — 나중에 옮길 수 있습니다.']; return }
  busy.value = true
  try {
    const r = await createKmsEntry({ title, kind: f.kind, topic: f.topic, summary: '', tags: splitList(f.tags), basis: '', needs: '', related: [], body: f.body, draft: true })
    rememberTopic(f.topic)
    system.toast(`초안으로 저장했습니다 — ${r.code}`, 'success')
    emit('saved', r.code)
  } catch (e) {
    errors.value = fieldErrors(e).length ? fieldErrors(e) : [errorMessage(e, '저장하지 못했습니다.')]
  } finally { busy.value = false }
}
function close() {
  if ((f.body.trim() || f.title.trim()) && !askClose.value) { askClose.value = true; return }
  emit('close')
}
function onKey(e: KeyboardEvent) {
  if (!props.open || away.value) return
  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); void save() } else if (e.key === 'Escape') { e.preventDefault(); close() }
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
const isMac = typeof navigator !== 'undefined' && /Mac/i.test(navigator.platform || navigator.userAgent)
</script>

<template>
  <Teleport to="body">
    <div v-if="open && !away" class="fixed inset-0 z-[60] flex items-center justify-center p-4" style="background: rgba(0, 0, 0, 0.5);" @click.self="close">
      <div ref="panel" tabindex="-1" class="w-full max-w-2xl rounded-md p-5 flex flex-col gap-3 outline-none" style="background: var(--bg-elevated); box-shadow: var(--shadow-elevated);" role="dialog" aria-modal="true" aria-label="빠른 추가">
        <div class="flex items-center gap-2">
          <Zap :size="17" style="color: var(--accent-primary);" />
          <h3 class="m-0 text-base font-semibold" style="color: var(--text-primary);">빠른 추가</h3>
          <span class="text-xs" style="color: var(--text-muted);">초안으로 저장</span>
          <span class="grow" />
          <button type="button" title="닫기 (Esc)" aria-label="닫기" style="color: var(--text-muted);" @click="close"><X :size="17" /></button>
        </div>

        <textarea ref="bodyEl" v-model="f.body" rows="12" class="inp mono" spellcheck="false" placeholder="본문 — SQL · 명령 · 메모 (Markdown)" />
        <input v-model="f.title" type="text" class="inp" maxlength="200" :placeholder="titleHint ? `제목 — 비우면 「${titleHint}」` : '제목 — 비우면 본문 첫 줄'" />

        <div class="flex items-center gap-1 flex-wrap">
          <span class="text-xs mr-1" style="color: var(--text-muted);">종류{{ kindTouched ? '' : '(글을 보고 고름)' }}</span>
          <button v-for="k in KINDS" :key="k" type="button" class="chip" :class="{ on: f.kind === k }" :title="KIND_HINT[k]" @click="pickKind(k)">
            <span class="dot" :data-tone="KIND_TONE[k]" />{{ k }}
          </button>
        </div>
        <div class="grid gap-2 sm:grid-cols-2">
          <SearchableSelect v-model="f.topic" :options="leafOpts" placeholder="주제를 고르세요" />
          <input v-model="f.tags" type="text" class="inp" placeholder="꼬리표 — 쉼표로 구분(선택)" />
        </div>

        <ErrorBox :message="errors.join('\n')" />
        <div v-if="askClose" class="note warm flex items-center gap-2 flex-wrap">
          <span class="grow">붙여 넣은 글을 버리고 닫을까요?</span>
          <Button variant="secondary" size="sm" @click="askClose = false">계속 쓰기</Button>
          <Button variant="danger" size="sm" @click="emit('close')">버리고 닫기</Button>
        </div>

        <div class="flex items-center justify-end gap-2">
          <Button variant="ghost" size="sm" @click="close">취소</Button>
          <Button size="sm" :busy="busy" @click="save">초안으로 저장<kbd class="kbd">{{ isMac ? '⌘↵' : 'Ctrl+Enter' }}</kbd></Button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.inp { width: 100%; padding: 8px 10px; border-radius: var(--radius-control, 6px); font-size: 14px; color: var(--text-primary); background: var(--bg-surface); border: 1px solid var(--border-default); outline: none; line-height: 1.55; }
.inp:focus { border-color: var(--accent-primary); }
textarea.inp { resize: vertical; }
.mono { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 13px; }
.chip { display: inline-flex; align-items: center; gap: 4px; padding: 3px 9px; border-radius: 999px; font-size: 12px; color: var(--text-secondary); background: var(--bg-surface); border: 1px solid var(--border-default); }
.chip:hover { color: var(--text-primary); }
.chip.on { background: var(--accent-primary-soft); color: var(--accent-primary); border-color: var(--accent-primary); font-weight: 600; }
.dot { width: 7px; height: 7px; border-radius: 999px; background: var(--text-muted); }
.dot[data-tone='primary'] { background: var(--accent-primary); }
.dot[data-tone='info'] { background: var(--accent-info); }
.dot[data-tone='positive'] { background: var(--accent-positive); }
.dot[data-tone='warm'] { background: var(--accent-warm); }
.dot[data-tone='code'] { background: var(--text-secondary); }
.note { padding: 9px 12px; border-radius: 6px; font-size: 13px; color: var(--text-primary); line-height: 1.55; }
.note.warm { background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); }
.kbd { margin-left: 4px; font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 10px; opacity: 0.75; }
</style>
