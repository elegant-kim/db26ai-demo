<script setup lang="ts">
/** 미반영 의무 — 새 의무를 이행하는 내규 요건이 없는 것과 반영 위치 후보. */
import { FilePlus2 } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import type { ImpactView } from '@/lib/docimpact'

defineProps<{ view: ImpactView }>()
const emit = defineEmits<{ open: [node: string]; select: [node: string] }>()
</script>

<template>
  <Card v-if="!view.gaps.length"><EmptyState :icon="FilePlus2" title="미반영 의무 없음" compact /></Card>
  <div v-else class="flex flex-col gap-5">
    <Card v-for="g in view.gaps" :key="g.change" :title="g.requirement.label" :icon="FilePlus2">
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div class="lg:col-span-5">
          <button type="button" class="nm" @click="emit('open', g.unit)">{{ g.name }}</button>
          <p class="text">{{ g.text }}</p>
        </div>
        <div class="lg:col-span-7">
          <h5>반영 위치 후보</h5>
          <ol>
            <li v-for="(p, i) in g.places" :key="p.node">
              <span class="no">{{ i + 1 }}</span>
              <div class="min-w-0"><button type="button" class="nm" @click="emit('select', p.node)">{{ p.name }}</button><div class="why"><span v-for="(r, k) in p.reasons" :key="k">{{ r.text }}</span></div></div>
              <span class="score">{{ p.score.toFixed(1) }}</span>
            </li>
          </ol>
          <template v-if="g.partial.length"><h5 class="mt-4">일부 반영 조항</h5><p v-for="p in g.partial" :key="p.unit" class="m-0 text-sm" style="color: var(--text-secondary);"><button type="button" class="ref" @click="emit('open', p.unit)">{{ p.name }}</button><template v-if="p.missing"> — 미반영 사항: {{ p.missing }}</template></p></template>
        </div>
      </div>
    </Card>
  </div>
</template>

<style scoped>
.nm { padding: 0; border: none; background: transparent; font-size: 14px; font-weight: 600; color: var(--text-primary); text-align: left; }
.nm:hover, .ref:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.ref { padding: 0; border: none; background: transparent; font-size: 13px; color: var(--text-primary); text-align: left; }
.text { margin: 6px 0 0; padding: 10px 14px; border-radius: var(--radius-control); background: var(--bg-surface); font-size: 13.5px; line-height: 1.75; color: var(--text-primary); }
h5 { margin: 0 0 8px; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); }
ol { margin: 0; padding: 0; list-style: none; }
li { display: flex; align-items: flex-start; gap: 12px; padding: 9px 0; }
li + li { border-top: 1px solid var(--border-default); }
.no { display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px; flex-shrink: 0; border-radius: 50%; background: var(--bg-surface); font-size: 12px; font-weight: 600; color: var(--text-secondary); }
li:first-child .no { background: var(--accent-primary); color: var(--text-on-accent); }
.why { margin-top: 2px; font-size: 12.5px; line-height: 1.6; color: var(--text-secondary); }
.why span { display: block; }
.score { margin-left: auto; font-family: var(--font-mono); font-size: 12px; color: var(--text-muted); }
</style>
