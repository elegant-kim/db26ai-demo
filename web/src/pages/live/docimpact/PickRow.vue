<script setup lang="ts">
/** 방식이 고른 내규 조항 하나 — 사유, 개정 내용(온톨로지는 개정안까지), 영향 경로(온톨로지) 또는 유사도 순위(벡터). */
import { computed, ref } from 'vue'
import { ChevronDown, ChevronRight } from 'lucide-vue-next'
import type { MethodId, Pick } from '@/lib/docimpact'
import PathChain from './PathChain.vue'

const props = defineProps<{ pick: Pick; method: MethodId; dense?: boolean }>()
const emit = defineEmits<{ open: [node: string] }>()
const more = ref(false)
const text = ref(false)
/** 경로 한 줄 — 「이 조항 —관계→ 다음 조항 …」 */
const line = computed(() => props.pick.path.map((p) => ({ rel: p.rel_name, to: p.to_name, back: !!p.reversed })))
</script>

<template>
  <li class="pick" :class="[pick.action, { dense }]">
    <div class="flex items-baseline gap-2">
      <button type="button" class="name" @click="emit('open', pick.node)">{{ pick.name }}<span v-if="pick.title && !pick.name.includes(pick.title)" class="title">{{ pick.title }}</span></button>
      <span class="flex-1"></span>
      <span v-if="method === 'vector' && pick.rank" class="rank">{{ pick.rank }}위 · {{ pick.similarity?.toFixed(3) }}</span>
    </div>
    <p v-if="pick.why" class="why">{{ pick.why }}</p>
    <p v-if="pick.via_name" class="why">선행 개정 조항과 연결 — {{ pick.via_name }}</p>
    <div v-if="pick.change" class="change">
      <span>개정 내용</span>{{ pick.change }}
      <button v-if="pick.draft" type="button" :aria-expanded="text" @click="text = !text">{{ text ? '개정안 닫기' : '개정안' }}</button>
      <p v-if="text">{{ pick.draft }}</p>
    </div>
    <template v-if="pick.path.length">
      <button type="button" class="path" :aria-expanded="more" @click="more = !more">
        <component :is="more ? ChevronDown : ChevronRight" :size="13" :stroke-width="2" class="shrink-0 mt-0.5" />
        <span v-if="dense">영향 경로 {{ line.length }}단계</span>
        <span v-else><template v-for="(p, i) in line" :key="i"><i>{{ p.back ? `← ${p.rel}` : `${p.rel} →` }}</i>{{ p.to }}</template></span>
      </button>
      <PathChain v-if="more" :path="pick.path" class="mt-2 mb-1 ml-1" @open="(n: string) => emit('open', n)" />
    </template>
  </li>
</template>

<style scoped>
.pick { padding: 10px 0 10px 12px; border-left: 3px solid var(--border-strong); }
.pick.fix { border-left-color: var(--accent-negative); }
.pick.check { border-left-color: var(--accent-info); }
.pick + .pick { margin-top: 8px; }
.dense { padding-top: 5px; padding-bottom: 5px; }
.name { padding: 0; border: none; background: transparent; text-align: left; font-size: 14px; font-weight: 600; color: var(--text-primary); }
.name:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.dense .name { font-size: 13px; font-weight: 500; }
.title { margin-left: 6px; font-weight: 400; font-size: 13px; color: var(--text-muted); }
.rank { font-family: var(--font-mono); font-size: 12px; color: var(--text-muted); white-space: nowrap; }
.why { margin: 3px 0 0; font-size: 13px; line-height: 1.6; color: var(--text-secondary); }
.change { margin: 5px 0 0; padding: 6px 10px; border-radius: var(--radius-control); background: var(--bg-surface); font-size: 13px; line-height: 1.6; color: var(--text-primary); }
.change span { margin-right: 8px; font-size: 11.5px; color: var(--text-muted); }
.change button { margin-left: 8px; padding: 0; border: none; background: transparent; color: var(--accent-primary); font-size: 12px; white-space: nowrap; }
.change button:hover { text-decoration: underline; text-underline-offset: 2px; }
.change p { margin: 6px 0 2px; padding-top: 6px; border-top: 1px solid var(--border-default); white-space: pre-wrap; }
.path { display: flex; align-items: flex-start; gap: 3px; margin-top: 4px; padding: 0; border: none; background: transparent; text-align: left; font-size: 12px; line-height: 1.6; color: var(--text-muted); }
.path:hover { color: var(--text-primary); }
.path i { margin: 0 5px; font-style: normal; color: var(--accent-info); }
.path i:first-child { margin-left: 0; }
</style>
