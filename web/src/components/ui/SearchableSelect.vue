<script setup lang="ts">
/** 검색 가능한 셀렉트 (investhub 이식). 쿼리·프로필·모델 선택. */
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ChevronDown, Search } from 'lucide-vue-next'

interface Opt { value: string; label: string; sub?: string }
// 기본값을 꼭 준다 — 안 주면 Vue 가 빠진 boolean prop 을 false 로 바꿔(Boolean casting) 찾기 칸이 한 번도 안 그려졌다(2026-09-05~12-04)
const props = withDefaults(defineProps<{ modelValue: string; options: Opt[]; placeholder?: string; searchable?: boolean }>(), { searchable: true })
const emit = defineEmits<{ 'update:modelValue': [string] }>()

const open = ref(false)
const q = ref('')
const root = ref<HTMLElement | null>(null)
const searchEl = ref<HTMLInputElement | null>(null)
const btnEl = ref<HTMLButtonElement | null>(null)
const selected = computed(() => props.options.find((o) => o.value === props.modelValue))
const filtered = computed(() => {
  const s = q.value.trim().toLowerCase()
  if (!s) return props.options
  const inLabel = (o: Opt) => o.label.toLowerCase().includes(s)
  const hit = props.options.filter((o) => inLabel(o) || (o.sub || '').toLowerCase().includes(s) || o.value.toLowerCase().includes(s))
  // 이름에 든 것을 먼저 — Enter 가 맨 위를 고르는데, 설명에만 든 것이 앞서면 엉뚱한 것을 고른다
  return [...hit.filter(inLabel), ...hit.filter((o) => !inLabel(o))]
})
// 열면 찾기 칸으로 포커스를 옮긴다 — 안 옮기면 친 글자가 직전에 쓰던 입력 칸으로 간다(2026-12-04). Enter = 맨 위 결과, Esc = 닫기.
// 고르거나 닫으면 단추로 돌려준다 — 찾기 칸이 사라지며 포커스가 페이지로 빠지면 Tab · 단축키가 끊긴다
function toggle() { open.value = !open.value; if (open.value) { q.value = ''; void nextTick(() => searchEl.value?.focus()) } }
function close() { const had = !!root.value?.contains(document.activeElement); open.value = false; if (had) btnEl.value?.focus() }
function pick(v: string) { emit('update:modelValue', v); close() }
function pickFirst() { const o = filtered.value[0]; if (o) pick(o.value) }
function onDocClick(e: MouseEvent) { if (root.value && !root.value.contains(e.target as Node)) open.value = false }
onMounted(() => document.addEventListener('mousedown', onDocClick))
onBeforeUnmount(() => document.removeEventListener('mousedown', onDocClick))
</script>

<template>
  <div ref="root" class="relative w-full">
    <button ref="btnEl" type="button" class="w-full px-2.5 py-2 rounded-md text-sm flex items-center justify-between gap-2 text-left"
      style="background: var(--bg-surface); color: var(--text-primary); border: 1px solid var(--border-default);" @click="toggle">
      <span class="truncate">{{ selected ? selected.label : (placeholder || '선택') }}</span>
      <ChevronDown :size="15" class="shrink-0" style="color: var(--text-muted);" />
    </button>
    <div v-if="open" class="absolute z-50 mt-1 rounded-md overflow-hidden shadow-lg"
      style="background: var(--bg-elevated); border: 1px solid var(--border-strong); min-width: 100%; width: max(100%, 20rem); max-width: 30rem;">
      <div v-if="searchable !== false && options.length > 6" class="flex items-center gap-1.5 px-2 py-1.5 border-b" style="border-color: var(--border-default);">
        <Search :size="13" style="color: var(--text-muted);" />
        <input ref="searchEl" v-model="q" :placeholder="`검색 (${options.length}개)`" class="w-full bg-transparent text-sm outline-none" style="color: var(--text-primary);"
          @keydown.enter.prevent="pickFirst" @keydown.esc.stop.prevent="close" />
      </div>
      <div class="max-h-80 overflow-auto">
        <button v-for="o in filtered" :key="o.value" type="button" class="w-full text-left px-2.5 py-1.5 block"
          :style="{ background: o.value === modelValue ? 'var(--accent-primary-soft)' : 'transparent' }" @click="pick(o.value)">
          <div class="text-[13px] font-medium truncate" :style="{ color: o.value === modelValue ? 'var(--accent-primary)' : 'var(--text-primary)' }">{{ o.label }}</div>
          <div v-if="o.sub" class="text-[11px] mt-0.5" style="color: var(--text-muted); line-height: 1.45;">{{ o.sub }}</div>
        </button>
        <div v-if="!filtered.length" class="px-2.5 py-3 text-[13px] text-center" style="color: var(--text-muted);">결과 없음</div>
      </div>
    </div>
  </div>
</template>
