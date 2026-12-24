<script setup lang="ts">
/** 세 방식 비교 — 자연어 질문과 질의 분석(어느 개정 조항에 관한 질문이고, 어느 내규의 이름을 들었나). 식별된 개정 조항은 사용자가 바꾸고, 대상 내규는 해제할 수 있다. */
import { computed } from 'vue'
import { Check, History, Search, X as XIcon } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import { fmtMs } from '@/lib/format'
import type { DocImpactStore } from '@/stores/docimpact'
import CardChanges from './CardChanges.vue'

const props = defineProps<{ store: DocImpactStore }>()
const emit = defineEmits<{ history: []; open: [node: string] }>()
const s = props.store
const current = computed(() => s.asked?.question === s.question.trim())
/** 관련 개정이 없다고 한 질문이라도 사용자가 개정 조항을 고르면 개정 대상을 묻는 것으로 실행한다 */
const kindLabel = computed(() => (s.asked && s.kind !== s.asked.kind ? '개정 대상' : s.asked?.kind_label ?? ''))
const chosen = computed(() => (s.info?.cards ?? []).filter((c) => s.cards.includes(c.node)))
function toggle(node: string) { s.setCards(s.cards.includes(node) ? s.cards.filter((n) => n !== node) : [...s.cards, node]) }
function example(q: string) { s.question = q; void s.ask() }
</script>

<template>
  <Card>
    <form class="flex items-stretch gap-2" @submit.prevent="s.ask()">
      <label class="ask">
        <Search :size="17" :stroke-width="1.75" style="color: var(--text-muted);" class="shrink-0" />
        <input v-model="s.question" type="text" maxlength="400" placeholder="개정 내용에 대한 질문" aria-label="질문" />
      </label>
      <Button type="submit" :busy="s.asking" :disabled="!s.question.trim()">질의 분석</Button>
    </form>
    <div v-if="s.info?.questions.length" class="mt-2.5 flex flex-wrap items-center gap-1.5">
      <span class="lab">예시 질문</span>
      <button v-for="q in s.info.questions" :key="q" type="button" class="chip" :class="{ on: s.question === q }" :disabled="s.asking" @click="example(q)">{{ q }}</button>
    </div>

    <div class="mt-3 pt-3 flex flex-wrap items-start gap-x-3 gap-y-2" style="border-top: 1px solid var(--border-default);">
      <span class="lab pt-1">개정 조항</span>
      <div class="flex-1 min-w-0 flex flex-wrap gap-1.5">
        <button v-for="c in s.info?.cards ?? []" :key="c.node" type="button" class="card" :class="{ on: s.cards.includes(c.node) }" :aria-pressed="s.cards.includes(c.node)" :title="c.doc_title" @click="toggle(c.node)">
          <Check v-if="s.cards.includes(c.node)" :size="13" :stroke-width="2.25" />
          <span class="font-medium">{{ c.name }}</span><span class="t">{{ c.title }}</span>
          <span class="type">{{ c.types.join(', ') }}</span>
        </button>
      </div>
      <div class="flex items-center gap-2 pt-0.5">
        <template v-if="s.asked && current">
          <Badge :tone="s.kind === 'none' ? 'default' : 'primary'">{{ kindLabel }}</Badge>
          <Badge v-if="s.asked.ms" tone="code">{{ fmtMs(s.asked.ms) }}</Badge>
        </template>
        <button type="button" class="hist" @click="emit('history')"><History :size="14" :stroke-width="1.75" /> 실행 이력</button>
      </div>
    </div>
    <div v-if="s.docs.length" class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5">
      <span class="lab">대상 내규</span>
      <button v-for="d in s.docs" :key="d.code" type="button" class="card on" :aria-label="`${d.title} 해제`" @click="s.dropDoc(d.code)">
        <span class="font-medium">{{ d.title }}</span><XIcon :size="13" :stroke-width="2" />
      </button>
    </div>
    <CardChanges v-if="chosen.length" :cards="chosen" @open="(n: string) => emit('open', n)" />
    <p v-if="s.askError" class="m-0 mt-2.5 text-sm" style="color: var(--accent-negative);">{{ s.askError }}</p>
    <p v-else-if="s.asked && current && s.kind === 'none'" class="m-0 mt-2.5 text-sm" style="color: var(--text-secondary);">관련 개정 조항이 없습니다.</p>
  </Card>
</template>

<style scoped>
.ask { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; padding: 0 12px; height: 42px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); }
.ask:focus-within { border-color: var(--accent-primary); }
.ask input { flex: 1; min-width: 0; border: none; outline: none; background: transparent; color: var(--text-primary); font-size: 15px; }
.lab { font-size: 12px; color: var(--text-muted); white-space: nowrap; }
.chip { padding: 3px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-secondary); font-size: 12px; }
.chip:hover:not(:disabled) { border-color: var(--accent-primary); color: var(--accent-primary); }
.chip.on { border-color: var(--accent-primary); color: var(--accent-primary); background: var(--accent-primary-soft); }
.card { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-secondary); font-size: 12.5px; text-align: left; }
.card:hover { border-color: var(--accent-primary); }
.card.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
.card .t { color: var(--text-muted); }
.card.on .t { color: inherit; opacity: 0.85; }
.card .type { padding-left: 6px; border-left: 1px solid var(--border-strong); color: var(--text-muted); font-size: 11.5px; white-space: nowrap; }
.card.on .type { border-color: var(--accent-primary); color: inherit; opacity: 0.8; }
.hist { display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border: none; border-radius: var(--radius-control); background: transparent; color: var(--text-secondary); font-size: 12px; white-space: nowrap; }
.hist:hover { background: var(--bg-hover); color: var(--text-primary); }
</style>
