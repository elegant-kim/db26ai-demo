<script setup lang="ts">
/** 영향 경로 — 내규 조항에서 변경된 외부 조항까지, 칸마다 관계와 그 근거(본문 명시 · LLM 추출 · 추론 · 조항 계층). */
import { ArrowDown } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import { BASIS_LABEL, BASIS_TONE, type PathStep } from '@/lib/docimpact'

defineProps<{ path: PathStep[]; compact?: boolean }>()
const emit = defineEmits<{ open: [node: string] }>()

/** 그 관계를 뒷받침하는 글 한 줄 */
function basis(p: PathStep): string {
  if (p.sentence) return p.sentence
  if (p.requirements?.length) return p.requirements.map((r) => `${r.mine.label || r.mine.text} → ${r.theirs.label || r.theirs.text}`).join(', ')
  if (p.terms?.length) return p.terms.map((t) => (t.used === t.defined ? `용어 「${t.used}」` : `용어 「${t.used}」 → 「${t.defined}」`)).join(', ')
  if (p.upper_name) return `${p.upper_name} — ${p.upper_rel}${p.of?.sentence ? ` · ${p.of.sentence}` : ''}`
  return ''
}
</script>

<template>
  <ol class="chain" :class="{ compact }">
    <li v-for="(p, i) in path" :key="i">
      <button v-if="i === 0" type="button" class="node" @click="emit('open', p.from)">{{ p.from_name }}</button>
      <div class="hop">
        <ArrowDown :size="13" :stroke-width="1.75" class="arrow" />
        <span class="rel">{{ p.reversed ? `← ${p.rel_name}` : p.rel_name }}</span>
        <Badge :tone="BASIS_TONE[p.basis]">{{ BASIS_LABEL[p.basis] }}</Badge>
        <span v-if="!compact && p.rule" class="rule">{{ p.rule }}</span>
        <span v-if="!compact && p.basis === 'ai' && p.share" class="rule">신뢰도 {{ Math.round(p.share * 100) }}%</span>
      </div>
      <p v-if="!compact && basis(p)" class="basis">{{ basis(p) }}</p>
      <button type="button" class="node" @click="emit('open', p.to)">{{ p.to_name }}</button>
    </li>
  </ol>
</template>

<style scoped>
.chain { margin: 0; padding: 0; list-style: none; font-size: 13px; }
.node { padding: 0; border: none; background: transparent; color: var(--text-primary); font-weight: 500; text-align: left; }
.node:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.hop { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 3px 0 3px 2px; }
.arrow { color: var(--text-muted); flex-shrink: 0; }
.rel { color: var(--text-secondary); font-size: 12px; }
.rule { color: var(--text-muted); font-size: 12px; }
.basis { margin: 0 0 4px 21px; padding-left: 8px; border-left: 2px solid var(--border-default); color: var(--text-secondary); font-size: 12px; line-height: 1.55; }
.compact { font-size: 12px; }
.compact .hop { margin: 1px 0 1px 1px; }
</style>
