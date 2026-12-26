<script setup lang="ts">
/** 등록된 대상 — 검색 공간의 대상 목록. 펼치면 설명 · SQL · 예시 질문 · 값 집합. */
import { ref } from 'vue'
import { ChevronDown, ChevronRight } from 'lucide-vue-next'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import type { TasMeta } from '@/lib/nl2sqlTas'

const props = defineProps<{ meta: TasMeta }>()
const open = ref(false)
const shown = ref<Record<string, boolean>>({})
const valueSet = (name: string) => props.meta.value_sets.find((v) => v.name === name)
</script>

<template>
  <section class="box">
    <button type="button" class="head" :aria-expanded="open" @click="open = !open">
      <component :is="open ? ChevronDown : ChevronRight" :size="16" :stroke-width="1.75" />
      <span class="font-semibold">등록된 대상</span>
      <span class="text-xs muted">{{ meta.space }} · 대상 {{ meta.targets.length }}개 · 값 집합 {{ meta.value_sets.length }}개</span>
    </button>
    <ul v-if="open" class="m-0 p-0 list-none">
      <li v-for="t in meta.targets" :key="t.title" class="item">
        <button type="button" class="row" :aria-expanded="!!shown[t.title]" @click="shown[t.title] = !shown[t.title]">
          <component :is="shown[t.title] ? ChevronDown : ChevronRight" :size="14" :stroke-width="1.75" class="shrink-0" />
          <span class="text-sm flex-1 min-w-0 text-left">{{ t.title }}</span>
          <span class="text-xs muted font-mono">{{ t.inputs.map((i) => i.name).join(', ') || '파라미터 없음' }}</span>
          <span class="text-xs muted whitespace-nowrap">예시 질문 {{ t.sample_queries.length }}개</span>
        </button>
        <div v-if="shown[t.title]" class="flex flex-col gap-3 px-6 pb-3">
          <p class="text-sm m-0" style="color: var(--text-secondary);">{{ t.description }}</p>
          <SqlBlock :code="t.sql" label="SQL" />
          <div>
            <div class="label">예시 질문</div>
            <ul class="m-0 pl-4 text-sm"><li v-for="q in t.sample_queries" :key="q">{{ q }}</li></ul>
          </div>
          <div v-for="i in t.inputs" :key="i.name">
            <div class="label">값 집합 · <span class="font-mono">{{ i.value_set }}</span> — 파라미터 <span class="font-mono">{{ i.name }}</span> · 기본값 {{ i.default }}</div>
            <details v-for="v in valueSet(i.value_set)?.values ?? []" :key="v.value" class="text-xs">
              <summary class="cursor-pointer"><span class="font-mono">{{ v.value }}</span> <span class="muted">· 동의어 {{ v.synonyms.length }}개</span></summary>
              <p class="m-0 my-1 pl-4 muted">{{ v.synonyms.join(' · ') }}</p>
            </details>
          </div>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.box { background: var(--bg-elevated); border: 1px solid var(--border-default); border-radius: var(--radius-card); }
.head, .row { display: flex; align-items: center; gap: 8px; width: 100%; color: var(--text-primary); }
.head { padding: 12px 16px; }
.item { border-top: 1px solid var(--border-default); }
.row { padding: 8px 16px; }
.row:hover { background: var(--bg-hover); }
.muted { color: var(--text-muted); }
.label { font-size: 0.75rem; color: var(--text-muted); margin-bottom: 4px; }
</style>
