<script setup lang="ts">
/** 조항의 개정 전후 글 — 낱말 단위로 비교해 지운 말과 더한 말을 표시한다. 한쪽뿐이면(신설 · 삭제) 표시 없이 그 글만 보인다. */
import { computed } from 'vue'
import { lineDiff, type DiffLine } from '@/lib/diff'

const props = defineProps<{ before: string; after: string }>()
const words = (t: string) => (t.match(/[가-힣A-Za-z0-9.]+|\s+|[^\s]/g) ?? []).map((w) => w.replace(/\n/g, ' ')).join('\n')
const parts = computed<DiffLine[]>(() => {
  if (!props.before || !props.after) return [{ kind: 'same', text: props.after || props.before }]
  const out: DiffLine[] = []
  for (const l of lineDiff(words(props.before), words(props.after))) {
    const last = out[out.length - 1]
    if (last?.kind === l.kind) last.text += l.text
    else out.push({ ...l })
  }
  return out
})
</script>

<template><span><template v-for="(m, i) in parts" :key="i"><del v-if="m.kind === 'del'">{{ m.text }}</del><ins v-else-if="m.kind === 'add'">{{ m.text }}</ins><template v-else>{{ m.text }}</template></template></span></template>

<style scoped>
del { color: var(--accent-negative); text-decoration-thickness: 1px; background: var(--accent-negative-soft); }
ins { color: var(--accent-positive); text-decoration: none; background: var(--accent-positive-soft); }
</style>
