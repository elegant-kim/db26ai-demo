<script setup lang="ts">
/**
 * 지식 라이브러리 — 용어 하나 더하기 · 고치기 · 지우기(용어집 안에서, 2026-12-04).
 * term 이 없으면 새 용어 — 서버가 같은 주제의 용어 파일 끝에 붙인다. 고치거나 지우기 전의 파일은 서버가 `_지난판/_용어` 에 남긴다.
 */
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { Trash2, X } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import { errorMessage } from '@/lib/api'
import { createKmsTerm, deleteKmsTerm, fieldErrors, isConflict, splitList, updateKmsTerm, type KmsIndex, type KmsTerm } from '@/lib/perfKms'
import { useSystemStore } from '@/stores/system'

const props = defineProps<{ term: KmsTerm | null; ix: KmsIndex }>()
const emit = defineEmits<{ saved: [term: string]; deleted: []; cancel: []; stale: [] }>()
const system = useSystemStore()

const f = reactive({ term: '', aliases: '', def: '', topic: '', see: [] as string[] })
const termEl = ref<HTMLInputElement | null>(null)
// 나중에 그려지는 칸이라 autofocus 가 듣지 않는다 — 직접 옮긴다
onMounted(() => {
  const t = props.term
  if (t) Object.assign(f, { term: t.term, aliases: t.aliases.join(', '), def: t.def, topic: t.topic, see: [...t.see] })
  void nextTick(() => termEl.value?.focus())
})
// 주제는 위 단계도 된다(용어 파일 규칙)
const topicOpts = computed(() => [{ value: '', label: '(주제 없음)' },
  ...(props.ix.topics ?? []).flatMap((t) => [{ value: t.code, label: t.name, sub: t.desc }, ...t.children.map((c) => ({ value: c.code, label: `${t.name} › ${c.name}`, sub: c.desc }))])])
const byCode = computed(() => new Map((props.ix.entries ?? []).map((e) => [e.code, e])))
const seePick = ref('')
const seeOpts = computed(() => (props.ix.entries ?? []).filter((e) => !f.see.includes(e.code)).map((e) => ({ value: e.code, label: `${e.code}  ${e.title}`, sub: `${e.group_name} › ${e.topic_name}` })))
function onSee(v: string) { if (v) f.see = [...f.see, v]; seePick.value = '' }

const busy = ref(false)
const errors = ref<string[]>([])
const input = () => ({ term: f.term, aliases: splitList(f.aliases), def: f.def, topic: f.topic, see: f.see })
async function save() {
  busy.value = true; errors.value = []
  try {
    const r = props.term ? await updateKmsTerm(props.term.term, input(), props.term.rev) : await createKmsTerm(input())
    system.toast(props.term ? `용어를 저장했습니다 — ${r.term}` : `용어를 더했습니다 — ${r.term}`, 'success')
    emit('saved', r.term)
  } catch (e) {
    if (isConflict(e)) { system.toast('이 용어를 연 뒤에 바뀌었습니다 — 용어집을 다시 불러왔습니다. 다시 고쳐 주세요.', 'error'); emit('stale') } else errors.value = fieldErrors(e).length ? fieldErrors(e) : [errorMessage(e, '저장하지 못했습니다.')]
  } finally { busy.value = false }
}
const askDelete = ref(false)
async function remove() {
  if (!props.term) return
  busy.value = true
  try {
    await deleteKmsTerm(props.term.term, props.term.rev)
    askDelete.value = false
    system.toast(`용어를 지웠습니다 — ${props.term.term}`, 'success')
    emit('deleted')
  } catch (e) {
    askDelete.value = false
    if (isConflict(e)) { system.toast('이 용어를 연 뒤에 바뀌었습니다 — 용어집을 다시 불러왔습니다.', 'error'); emit('stale') } else errors.value = [errorMessage(e, '지우지 못했습니다.')]
  } finally { busy.value = false }
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); void save() } else if (e.key === 'Escape') emit('cancel')
}
</script>

<template>
  <div class="box flex flex-col gap-2.5" @keydown="onKey">
    <div class="grid gap-2 sm:grid-cols-2">
      <input ref="termEl" v-model="f.term" type="text" class="inp" maxlength="100" placeholder="용어 — 예: ITL" />
      <input v-model="f.aliases" type="text" class="inp" placeholder="다른 이름 — 쉼표로 나눈다(예: interested transaction list)" />
    </div>
    <textarea v-model="f.def" rows="2" class="inp" placeholder="뜻 — 한두 문장" />
    <div class="grid gap-2 sm:grid-cols-2">
      <SearchableSelect v-model="f.topic" :options="topicOpts" placeholder="주제(없어도 된다)" />
      <SearchableSelect :model-value="seePick" :options="seeOpts" placeholder="+ 자세히 볼 항목" @update:model-value="onSee" />
    </div>
    <div v-if="f.see.length" class="flex flex-wrap gap-1.5">
      <span v-for="c in f.see" :key="c" class="rel">
        <span class="kcode">{{ c }}</span>{{ byCode.get(c)?.title ?? '(없는 항목)' }}
        <button type="button" title="빼기" @click="f.see = f.see.filter((x) => x !== c)"><X :size="13" /></button>
      </span>
    </div>
    <div v-if="errors.length" class="note"><div v-for="e in errors" :key="e">{{ e }}</div></div>
    <div class="flex items-center gap-2">
      <Button v-if="term" variant="ghost" size="sm" @click="askDelete = true"><Trash2 :size="13" style="color: var(--accent-negative);" />지우기</Button>
      <span class="grow" />
      <Button variant="ghost" size="sm" @click="emit('cancel')">취소</Button>
      <Button size="sm" :busy="busy" @click="save">{{ term ? '저장' : '더하기' }}</Button>
    </div>
    <ConfirmModal :open="askDelete" danger :title="`이 용어를 지울까요? — ${term?.term}`" confirm-label="지우기" :busy="busy" @confirm="remove" @cancel="askDelete = false">
      그 용어 파일의 지우기 전 모습은 라이브러리 폴더의 <span class="font-mono">_지난판/_용어</span> 에 남습니다.
    </ConfirmModal>
  </div>
</template>

<style scoped>
.box { padding: 12px; border-radius: 8px; background: var(--bg-surface); border: 1px solid var(--accent-primary); }
.inp { width: 100%; padding: 7px 10px; border-radius: var(--radius-control, 6px); font-size: 13.5px; color: var(--text-primary); background: var(--bg-elevated); border: 1px solid var(--border-default); outline: none; line-height: 1.55; }
.inp:focus { border-color: var(--accent-primary); }
textarea.inp { resize: vertical; }
.kcode { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 11px; font-weight: 500; padding: 2px 6px; border-radius: 4px; background: var(--accent-primary-soft); color: var(--accent-primary); white-space: nowrap; }
.rel { display: inline-flex; align-items: center; gap: 6px; padding: 3px 4px; border-radius: 6px; font-size: 13px; color: var(--text-primary); background: var(--bg-elevated); border: 1px solid var(--border-default); }
.rel button { color: var(--text-muted); display: inline-flex; padding: 1px; border-radius: 4px; }
.rel button:hover { color: var(--accent-negative); }
.note { padding: 8px 12px; border-radius: 6px; font-size: 13px; color: var(--text-primary); background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); }
</style>
