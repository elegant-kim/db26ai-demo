<script setup lang="ts">
/**
 * 진단결과 직접 추가 · 고치기 — 규칙이 못 본 것(현장에서 들은 것 · 다른 자료에서 본 것)을 사람이 쓴다.
 * 영역 · 판정(문제 · 주의 · 양호) · 제목(필수) · 근거 · 권고. 쓴 것은 이 브라우저에만 남는다(stores/perfFindings).
 */
import { nextTick, onMounted, reactive, ref } from 'vue'
import Button from '@/components/ui/Button.vue'
import Segmented from '@/components/demo/Segmented.vue'
import { AREAS, VERDICT_LABEL, type ManualFinding } from '@/lib/perfFindings'

const props = defineProps<{ initial?: ManualFinding; area?: string }>()
const emit = defineEmits<{ save: [Omit<ManualFinding, 'id'>]; cancel: [] }>()

type V = ManualFinding['verdict']
const VERDICTS: { value: V; label: string }[] = (['bad', 'warn', 'ok'] as V[]).map((v) => ({ value: v, label: VERDICT_LABEL[v] }))
const f = reactive({
  area: props.initial?.area ?? props.area ?? AREAS[0],
  verdict: (props.initial?.verdict ?? 'warn') as V,
  title: props.initial?.title ?? '',
  body: props.initial?.body ?? '',
  advice: props.initial?.advice ?? '',
})
const err = ref('')
const titleEl = ref<HTMLInputElement | null>(null)
onMounted(() => nextTick(() => titleEl.value?.focus()))

function save() {
  const title = f.title.trim()
  if (!title) { err.value = '제목을 적어 주세요 — 무엇이 어떤지 한 줄로.'; titleEl.value?.focus(); return }
  emit('save', { area: f.area, verdict: f.verdict, title, body: f.body.trim(), advice: f.advice.trim() })
}
function onKey(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { e.preventDefault(); save() }
  else if (e.key === 'Escape') { e.preventDefault(); emit('cancel') }
}
</script>

<template>
  <div class="box flex flex-col gap-2.5" @keydown="onKey">
    <div class="flex items-center gap-3 flex-wrap">
      <label class="flex items-center gap-2 text-xs" style="color: var(--text-muted);">
        영역
        <select v-model="f.area" class="inp sel" aria-label="영역">
          <option v-for="a in AREAS" :key="a" :value="a">{{ a }}</option>
        </select>
      </label>
      <div class="flex items-center gap-2 text-xs" style="color: var(--text-muted);">
        판정
        <Segmented size="sm" :options="VERDICTS" :model-value="f.verdict" @update:model-value="(v: string) => (f.verdict = v as V)" />
      </div>
    </div>
    <input ref="titleEl" v-model="f.title" type="text" class="inp" maxlength="200" placeholder="제목 — 무엇이 어떤지 한 줄로(예: 야간 배치 시간에 아카이브 로그 영역이 90% 를 넘는다)" />
    <textarea v-model="f.body" rows="3" class="inp" placeholder="근거 — 어디서 무엇을 보았나(숫자 · 시간 · 들은 말)" />
    <textarea v-model="f.advice" rows="2" class="inp" placeholder="권고 — 무엇을 하면 되나(비워 두어도 된다)" />
    <div v-if="err" class="note">{{ err }}</div>
    <div class="flex items-center gap-2">
      <Button size="sm" @click="save">{{ initial ? '고친 것 저장' : '더하기' }}</Button>
      <Button size="sm" variant="ghost" @click="emit('cancel')">취소</Button>
      <span class="text-xs ml-auto" style="color: var(--text-muted);">⌘Enter 저장 · Esc 취소 · 이 브라우저에만 남는다</span>
    </div>
  </div>
</template>

<style scoped>
.box { padding: 12px; border-radius: 8px; background: var(--bg-surface); border: 1px solid var(--accent-primary); }
.inp { width: 100%; padding: 7px 10px; border-radius: var(--radius-control, 6px); font-size: 13.5px; color: var(--text-primary); background: var(--bg-elevated); border: 1px solid var(--border-default); outline: none; line-height: 1.55; }
.inp:focus { border-color: var(--accent-primary); }
.sel { width: auto; padding: 4px 8px; font-size: 13px; }
textarea.inp { resize: vertical; }
.note { padding: 8px 12px; border-radius: 6px; font-size: 13px; color: var(--text-primary); background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); }
</style>
