<script setup lang="ts">
/**
 * 영향 경로 — 위가 바뀐 외부 조항, 아래가 내규 조항. 칸마다 관계와 그 근거(본문 명시 · 내용 판단 · 추론)를 적는다.
 * 내규에 없는 새 의무는 이어진 것이 없으므로 끊긴 선 아래에 반영 위치 후보를 적는다(gap).
 */
import { computed } from 'vue'
import Badge from '@/components/ui/Badge.vue'
import { BASIS_LABEL, BASIS_TONE, type Basis, type Finding, type Gap, type PathStep } from '@/lib/docimpact'

const props = defineProps<{ finding: Finding; gap?: Gap | null; article?: { node: string; name: string }; head?: string }>()
const emit = defineEmits<{ open: [node: string] }>()

/** 그 관계를 뒷받침하는 것 한 줄 — 외부 쪽을 먼저 적는다 */
function evidence(p: PathStep): string {
  if (p.sentence) return p.sentence
  if (p.requirements?.length) return p.requirements.map((r) => `${r.theirs.label || r.theirs.text} → ${r.mine.label || r.mine.text}`).join(', ')
  if (p.terms?.length) return p.terms.map((t) => (t.used === t.defined ? `용어 「${t.used}」` : `용어 「${t.defined}」 → 「${t.used}」`)).join(', ')
  if (p.upper_name) return `${p.upper_name} — ${p.upper_rel}`
  return ''
}
/** 추론한 관계가 내용으로 판단한 관계에서 나왔으면 둘 다 */
function basis(p: PathStep): Basis[] {
  if (p.basis === 'structure' || p.basis === 'place') return []
  return p.basis === 'inferred' && (p.requirements?.some((r) => r.ai) || p.of?.basis === 'ai') ? ['inferred', 'ai'] : [p.basis]
}
const steps = computed(() => [...props.finding.path].reverse())
const start = computed(() => {
  if (props.gap) return { node: props.gap.unit, name: props.gap.name }
  const p = steps.value[0]
  return p ? { node: p.to, name: p.to_name } : { node: props.finding.unit, name: props.finding.name }
})
const rank = computed(() => (props.gap?.places.findIndex((p) => p.node === props.article?.node) ?? -1) + 1)
const place = computed(() => props.gap?.places[rank.value - 1] ?? null)
const others = computed(() => props.gap?.places.map((p, i) => ({ ...p, rank: i + 1 })).filter((p) => p.rank !== rank.value) ?? [])
</script>

<template>
  <ol class="chain">
    <li class="node from"><button type="button" @click="emit('open', start.node)">{{ start.name }}</button><span v-if="gap?.requirement.label || head">{{ gap?.requirement.label || head }}</span></li>
    <template v-if="gap">
      <li class="hop cut">대응 내규 조항 없음</li>
      <li v-if="place" class="node place"><button type="button" @click="emit('open', place.node)">{{ article?.name }}</button><Badge tone="primary">반영 위치 {{ rank }}순위</Badge></li>
      <li v-for="(r, i) in place?.reasons ?? []" :key="i" class="why">{{ r.text }}</li>
      <li v-if="others.length" class="why">다른 후보 — <template v-for="(p, i) in others" :key="p.node">{{ i ? ', ' : '' }}<button type="button" @click="emit('open', p.node)">{{ p.name }}</button></template></li>
    </template>
    <template v-for="(p, i) in steps" v-else :key="i">
      <li class="hop">
        <span>{{ p.basis === 'structure' ? '조항 계층' : p.rel_name }}</span><Badge v-for="b in basis(p)" :key="b" :tone="BASIS_TONE[b]">{{ BASIS_LABEL[b] }}</Badge>
        <em v-if="evidence(p)" :title="evidence(p)">{{ evidence(p) }}</em>
      </li>
      <li class="node" :class="{ to: i === steps.length - 1 }"><button type="button" @click="emit('open', p.from)">{{ p.from_name }}</button></li>
    </template>
  </ol>
</template>

<style scoped>
.chain { margin: 0; padding: 0 0 0 5px; list-style: none; }
.node { position: relative; display: flex; flex-wrap: wrap; align-items: center; gap: 2px 8px; padding-left: 18px; font-size: 13.5px; line-height: 1.5; }
.node::before { content: ''; position: absolute; left: -5px; top: 5px; width: 8px; height: 8px; border: 2px solid var(--border-strong); border-radius: 50%; background: var(--bg-elevated); }
.node.from::before, .node.to::before { border-color: var(--accent-primary); background: var(--accent-primary); }
.node.place::before { border-color: var(--accent-primary); border-style: dashed; }
.node span { font-size: 13px; color: var(--text-secondary); }
button { padding: 0; border: none; background: transparent; font-size: inherit; font-weight: 600; color: var(--text-primary); text-align: left; }
button:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.hop { display: flex; align-items: center; gap: 7px; min-width: 0; padding: 5px 0 5px 17px; border-left: 2px solid var(--border-strong); font-size: 12.5px; color: var(--text-secondary); }
.hop > span { flex-shrink: 0; }
.hop em { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-style: normal; color: var(--text-muted); }
.hop.cut { border-left-style: dashed; border-left-color: var(--accent-primary); color: var(--accent-primary); font-weight: 500; }
.why { padding-left: 18px; font-size: 12.5px; line-height: 1.6; color: var(--text-secondary); }
.why button { font-weight: 400; color: var(--text-secondary); }
</style>
