<script setup lang="ts">
/**
 * 시연 카드 관리(2026-12-10) — 더하기 · 고치기 · 지우기. 새 카드는 입력줄의 질문과 지금 화면의 설정에서 시작한다.
 * 카드는 DB(VEC_DEMO_CARD)에 있다 — 문서 이름 패턴이 올라와 있는 문서와 맞을 때만 검색 화면에 나온다.
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { Plus, Trash2, X } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Toggle from '@/components/ui/Toggle.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import { SEARCH_MODES, type DemoCard, type DemoCardInput, type SearchMode } from '@/lib/vector'
import { useVectorStore } from '@/stores/vector'

const emit = defineEmits<{ close: [] }>()
const v = useVectorStore()

const blank = (): DemoCardInput => ({ title: '', question: '', note: '', mode: 'vector', rewrite: false, rerank: false, doc_pattern: '', pin_doc: false, sort_order: 100 })
const form = reactive<DemoCardInput>(blank())
/** 고치는 카드의 id — null 이면 새 카드 */
const editId = ref<number | null>(null)
const errors = ref<string[]>([])
const confirmDelete = ref(false)

const modeOptions = SEARCH_MODES.map((m) => ({ value: m.value as string, label: m.label }))
const docOptions = computed(() => [{ value: '', label: '어느 문서든', sub: '문서를 가리지 않는 카드' }, ...v.docs.map((d) => ({ value: d.filename, label: d.filename, sub: `${d.chunks_count}청크` }))])
/** 문서 고르기 칸이 보이는 값 — 패턴이 올라와 있는 문서 이름 그대로일 때만 그 문서, 아니면(직접 쓴 패턴) 빈 칸 */
const docPick = computed(() => (v.docs.some((d) => d.filename === form.doc_pattern) ? form.doc_pattern : ''))
function pickDoc(name: string) { form.doc_pattern = name; if (!name) form.pin_doc = false }
const editing = computed(() => v.cards.find((c) => c.id === editId.value) ?? null)

/** 새 카드 — 입력줄의 질문 · 지금 고른 방식 · 스위치 · 문서에서 시작한다 */
function startNew() {
  const doc = v.docId === null ? null : v.docs.find((d) => d.doc_id === v.docId) ?? null
  Object.assign(form, blank(), { question: v.input.trim(), mode: v.mode, rewrite: v.rewrite, rerank: v.rerank && v.mode !== 'compare', doc_pattern: doc?.filename ?? '', pin_doc: !!doc,
    sort_order: Math.max(0, ...v.cards.map((c) => c.sort_order)) + 10 })
  editId.value = null; errors.value = []
}
function startEdit(c: DemoCard) {
  Object.assign(form, { title: c.title, question: c.question, note: c.note ?? '', mode: c.mode, rewrite: c.rewrite, rerank: c.rerank, doc_pattern: c.doc_pattern ?? '', pin_doc: c.pin_doc, sort_order: c.sort_order })
  editId.value = c.id; errors.value = []
}
async function save() {
  const body = { ...form, rerank: form.rerank && form.mode !== 'compare', sort_order: Number(form.sort_order) || 100 }
  errors.value = await v.saveCard(body, editId.value ?? undefined)
  if (!errors.value.length && editId.value === null) startNew()
}
async function drop() {
  if (editId.value !== null && await v.removeCard(editId.value)) startNew()
  confirmDelete.value = false
}
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && !confirmDelete.value) emit('close') }
onMounted(() => { startNew(); window.addEventListener('keydown', onKey) })
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
const field = 'w-full rounded-md px-2.5 py-1.5 text-sm'
const fieldStyle = 'background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);'
</script>

<template>
  <div class="fixed inset-0 z-[55] flex items-center justify-center p-4" style="background: rgba(0, 0, 0, 0.5);" @click.self="emit('close')">
    <div class="card-editor w-full max-w-4xl rounded-md flex flex-col" style="background: var(--bg-elevated); box-shadow: var(--shadow-elevated); max-height: calc(100vh - 48px);" role="dialog" aria-label="시연 카드 관리">
      <header class="flex items-center gap-2 px-5 py-3" style="border-bottom: 1px solid var(--border-default);">
        <h3 class="font-semibold m-0 text-base" style="color: var(--text-primary);">시연 카드 관리</h3>
        <span class="text-xs" style="color: var(--text-muted);">카드 {{ v.cards.length }}개 · DB 의 VEC_DEMO_CARD</span>
        <span class="flex-1" />
        <Button variant="ghost" size="sm" title="닫기 (Esc)" @click="emit('close')"><X :size="15" :stroke-width="1.75" /></Button>
      </header>

      <div class="flex-1 min-h-0 grid" style="grid-template-columns: minmax(220px, 300px) 1fr;">
        <!-- 왼쪽: 카드 목록 -->
        <div class="overflow-y-auto p-3 flex flex-col gap-1.5" style="border-right: 1px solid var(--border-default);">
          <Button variant="secondary" size="sm" title="입력줄의 질문과 지금 설정으로 새 카드를 시작한다" @click="startNew"><Plus :size="13" :stroke-width="1.75" /> 새 카드</Button>
          <button v-for="c in v.cards" :key="c.id" type="button" class="card-row text-left rounded-md px-2.5 py-2" :class="{ 'is-on': c.id === editId }" @click="startEdit(c)">
            <div class="text-xs font-semibold truncate" style="color: var(--text-primary);">{{ c.title }}</div>
            <div class="text-[11px] truncate" style="color: var(--text-secondary);">{{ c.question }}</div>
            <div class="text-[11px] truncate flex items-center gap-1" style="color: var(--text-muted);">
              <Badge v-if="!c.available" tone="warm" title="이 패턴에 맞는 문서가 올라와 있지 않아 검색 화면에 나오지 않는다">문서 없음</Badge>
              <span class="truncate">{{ c.doc_name ?? c.doc_pattern ?? '어느 문서든' }}</span>
            </div>
          </button>
          <p v-if="!v.cards.length" class="text-xs m-0 mt-1" style="color: var(--text-muted);">아직 카드가 없습니다.</p>
        </div>

        <!-- 오른쪽: 카드 하나 -->
        <div class="overflow-y-auto p-4 flex flex-col gap-3">
          <div class="text-xs font-semibold" style="color: var(--text-secondary);">{{ editing ? `카드 고치기 — #${editing.id}` : '새 카드 — 입력줄의 질문과 지금 설정에서 시작한다' }}</div>
          <label class="flex flex-col gap-1 text-xs" style="color: var(--text-secondary);">보여 줄 것
            <input v-model="form.title" :class="field" :style="fieldStyle" maxlength="100" placeholder="예: 낱말이 달라도 뜻으로 찾는다" />
          </label>
          <label class="flex flex-col gap-1 text-xs" style="color: var(--text-secondary);">질문
            <textarea v-model="form.question" :class="field" :style="fieldStyle" rows="2" maxlength="1000" placeholder="문서에 물을 질문" />
          </label>
          <label class="flex flex-col gap-1 text-xs" style="color: var(--text-secondary);">볼 곳 <span style="color: var(--text-muted);">(선택 — 답 위에 같이 보인다)</span>
            <input v-model="form.note" :class="field" :style="fieldStyle" maxlength="400" placeholder="예: 질문의 낱말이 조각에 없는데도 1위로 찾는다" />
          </label>
          <div class="grid gap-3" style="grid-template-columns: 1fr 1fr;">
            <div class="flex flex-col gap-1 text-xs" style="color: var(--text-secondary);">검색 방식
              <SearchableSelect :model-value="form.mode" :options="modeOptions" :searchable="false" @update:model-value="(m: string) => (form.mode = m as SearchMode)" />
            </div>
            <div class="flex flex-col gap-1 text-xs" style="color: var(--text-secondary);">문서
              <SearchableSelect :model-value="docPick" :options="docOptions" placeholder="직접 쓴 패턴" @update:model-value="pickDoc" />
            </div>
          </div>
          <label class="flex flex-col gap-1 text-xs" style="color: var(--text-secondary);">문서 이름 패턴 <span style="color: var(--text-muted);">(비우면 어느 문서든 · LIKE 패턴 — 「%약관%」 처럼 쓰면 같은 문서를 다시 올려도 듣는다)</span>
            <input v-model="form.doc_pattern" :class="field" :style="fieldStyle" class="font-mono" maxlength="200" placeholder="%파일 이름의 일부%" />
          </label>
          <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
            <Toggle v-model="form.rewrite" label="질문 다듬기" />
            <Toggle v-model="form.rerank" :disabled="form.mode === 'compare'" label="재정렬" hint="비교 방식에는 쓰지 않는다" />
            <Toggle v-model="form.pin_doc" :disabled="!form.doc_pattern.trim()" label="이 문서만 찾기" hint="켜면 패턴에 맞는 문서 하나로 좁혀 찾는다(문서 고르기). 끄면 전체 문서에서 찾는다" />
            <label class="flex items-center gap-1.5 text-xs" style="color: var(--text-secondary);">순서
              <input v-model.number="form.sort_order" type="number" min="0" class="w-16 rounded-md px-2 py-1 text-xs" :style="fieldStyle" />
            </label>
          </div>
          <ul v-if="errors.length" class="m-0 pl-4 text-xs flex flex-col gap-0.5" style="color: var(--accent-negative);"><li v-for="e in errors" :key="e">{{ e }}</li></ul>
          <div class="flex items-center gap-2 mt-1">
            <Button :busy="v.cardBusy" :disabled="!form.title.trim() || !form.question.trim()" @click="save">{{ editing ? '고친 것 저장' : '카드 더하기' }}</Button>
            <Button v-if="editing" variant="ghost" :disabled="v.cardBusy" @click="confirmDelete = true"><Trash2 :size="14" :stroke-width="1.75" /> 지우기</Button>
          </div>
        </div>
      </div>
    </div>
    <ConfirmModal :open="confirmDelete" title="카드 지우기" confirm-label="지우기" danger :busy="v.cardBusy" @confirm="drop" @cancel="confirmDelete = false">
      이 카드를 지웁니다. 되돌릴 수 없습니다 — <b>{{ editing?.title }}</b>
    </ConfirmModal>
  </div>
</template>

<style scoped>
.card-row { border: 1px solid transparent; }
.card-row:hover { background: var(--bg-surface); }
.card-row.is-on { background: var(--accent-primary-soft); border-color: var(--accent-primary); }
</style>
