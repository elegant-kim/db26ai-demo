<script setup lang="ts">
/** 정비 순서 — 승인권자별 단계(상위 내규부터). */
import Badge from '@/components/ui/Badge.vue'
import { ACTION_TONE, type ImpactView } from '@/lib/docimpact'

const props = defineProps<{ view: ImpactView }>()
const emit = defineEmits<{ select: [node: string] }>()
const of = (n: string) => props.view.items.find((i) => i.node === n)
</script>

<template>
  <div class="phases">
    <section v-for="(p, k) in view.phases" :key="p.phase">
      <h4>{{ k + 1 }}. {{ p.approval_label || '승인권자 미정' }}<span>{{ Object.entries(p.owners).map(([o, n]) => `${o || '소관 미정'} ${n}건`).join(', ') }}</span></h4>
      <ul>
        <li v-for="x in p.items" :key="x.node"><Badge v-if="of(x.node)" :tone="ACTION_TONE[of(x.node)!.action]">{{ of(x.node)!.action_label }}</Badge><button type="button" @click="emit('select', x.node)">{{ x.name }}</button></li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.phases { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px 28px; }
h4 { margin: 0 0 6px; font-size: 13.5px; font-weight: 600; color: var(--text-primary); }
h4 span { margin-left: 10px; font-size: 12.5px; font-weight: 400; color: var(--text-muted); }
ul { margin: 0; padding: 0; list-style: none; }
li { display: flex; align-items: flex-start; gap: 8px; padding: 7px 0; }
li + li { border-top: 1px solid var(--border-default); }
button { padding: 0; border: none; background: transparent; font-size: 13.5px; line-height: 1.6; color: var(--text-primary); text-align: left; }
button:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
</style>
