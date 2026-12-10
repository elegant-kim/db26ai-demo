<script setup lang="ts">
/**
 * 시연 카드(2026-12-10) — 검색 · RAG 의 예시 질문. 카드 = 질문 + 「무엇을 보여 주나」 + 그 질문을 돌릴 설정.
 * 누르면 방식 · 스위치 · 문서를 맞추고 바로 돌린다(연필 = 입력줄에만 넣는다). 올라와 있는 문서의 카드만 보인다.
 */
import { computed, ref } from 'vue'
import { ChevronDown, ChevronRight, Pencil, Play, Presentation, Settings2 } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import VectorCardEditor from './VectorCardEditor.vue'
import { SEARCH_MODES, type DemoCard } from '@/lib/vector'
import { useVectorStore } from '@/stores/vector'

const v = useVectorStore()
/** 접기 — 대화가 없으면 펼쳐 두고, 한 번이라도 물은 뒤에는 접는다(사람이 누른 쪽이 이긴다) */
const userOpen = ref<boolean | null>(null)
const open = computed(() => userOpen.value ?? !v.messages.length)
const editing = ref(false)
const usable = computed(() => v.cards.filter((c) => c.available))
/** 문서별 묶음 — 문서가 정해지지 않은 카드(어느 문서든)는 맨 뒤 */
const groups = computed(() => {
  const by = new Map<string, DemoCard[]>()
  for (const c of usable.value) { const k = c.doc_name ?? ''; by.set(k, [...(by.get(k) ?? []), c]) }
  return [...by.entries()].sort((a, b) => (a[0] === '' ? 1 : b[0] === '' ? -1 : 0)).map(([doc, cards]) => ({ doc, cards }))
})
const modeLabel = (m: string) => SEARCH_MODES.find((x) => x.value === m)?.label.replace(' (26ai)', '') ?? m
</script>

<template>
  <div class="demo-cards rounded-md" style="border: 1px solid var(--border-default); background: var(--bg-surface);">
    <div class="flex items-center gap-2 px-3 py-2">
      <button type="button" class="flex items-center gap-1.5 text-xs font-semibold" style="color: var(--text-primary);" :aria-expanded="open" @click="userOpen = !open">
        <component :is="open ? ChevronDown : ChevronRight" :size="14" :stroke-width="2" />
        <Presentation :size="14" :stroke-width="1.75" style="color: var(--accent-primary);" /> 시연 카드
        <span class="font-normal" style="color: var(--text-muted);">{{ usable.length }}개</span>
      </button>
      <span v-if="open && usable.length" class="text-[11px] hidden md:inline" style="color: var(--text-muted);">누르면 그 카드의 방식 · 스위치 · 문서로 맞추고 바로 찾는다</span>
      <span class="flex-1" />
      <Button variant="ghost" size="sm" title="카드를 더하고 · 고치고 · 지운다" @click="editing = true"><Settings2 :size="13" :stroke-width="1.75" /> 카드 관리</Button>
    </div>

    <div v-if="open" class="px-3 pb-3 flex flex-col gap-2.5">
      <p v-if="v.cardsNote" class="text-xs m-0" style="color: var(--text-muted);">{{ v.cardsNote }}</p>
      <p v-else-if="v.cardsLoaded && !usable.length" class="text-xs m-0" style="color: var(--text-muted);">
        지금 올라와 있는 문서에 맞는 카드가 없습니다 — 「카드 관리」 에서 입력줄의 질문과 지금 설정으로 카드를 만들 수 있습니다.
      </p>
      <div v-for="g in groups" :key="g.doc" class="flex flex-col gap-1.5">
        <div class="text-[11px] truncate" style="color: var(--text-muted);">{{ g.doc || '어느 문서든' }}</div>
        <div class="grid gap-2" style="grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));">
          <div v-for="c in g.cards" :key="c.id" class="demo-card rounded-md flex flex-col" :data-card="c.id">
            <button type="button" class="demo-card-run text-left px-3 pt-2.5 pb-2 flex-1 flex flex-col gap-1" :disabled="v.searching" :title="c.note || '누르면 바로 찾는다'" @click="v.useCard(c)">
              <span class="flex items-start gap-1.5 text-xs font-semibold" style="color: var(--text-primary);"><Play :size="12" :stroke-width="2" class="shrink-0 mt-0.5" style="color: var(--accent-primary);" />{{ c.title }}</span>
              <span class="text-xs line-clamp-2" style="color: var(--text-secondary); line-height: 1.5;">{{ c.question }}</span>
            </button>
            <div class="flex items-center gap-1 px-3 pb-2 flex-wrap">
              <Badge tone="code">{{ modeLabel(c.mode) }}</Badge>
              <Badge v-if="c.rewrite" tone="primary">다듬기</Badge>
              <Badge v-if="c.rerank" tone="primary">재정렬</Badge>
              <Badge v-if="c.pin_doc" tone="info">이 문서만</Badge>
              <span class="flex-1" />
              <button type="button" class="demo-card-fill" title="돌리지 않고 질문과 설정만 입력줄에 넣는다" :disabled="v.searching" @click="v.useCard(c, false)"><Pencil :size="12" :stroke-width="1.75" /></button>
            </div>
          </div>
        </div>
      </div>
    </div>
    <VectorCardEditor v-if="editing" @close="editing = false" />
  </div>
</template>

<style scoped>
.demo-card { background: var(--bg-elevated); border: 1px solid var(--border-default); transition: border-color 0.15s ease; }
.demo-card:hover { border-color: var(--accent-primary); }
.demo-card-run:disabled { cursor: not-allowed; opacity: 0.6; }
.demo-card-fill { display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px; border-radius: 6px; color: var(--text-muted); }
.demo-card-fill:hover:not(:disabled) { background: var(--bg-surface); color: var(--accent-primary); }
</style>
