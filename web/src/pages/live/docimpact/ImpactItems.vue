<script setup lang="ts">
/** 정비 대상 내규(가운데 열) — 고른 개정 조항 때문에 고치거나 검토할 조와 고칠 내용 한 줄. 개정안이 만들어지면 함께 고치게 된 연동 조항도 여기에 온다. 그 밖에 닿은 조(연동 확인 · 참고 · 유지)는 접어 둔다. */
import { computed, ref } from 'vue'
import { ChevronDown, ChevronRight, ListChecks } from 'lucide-vue-next'
import Panel from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { ACTION_TONE, TO_DO, isLinkedRevision, needsWork, type Draft, type Target } from '@/lib/docimpact'

const props = defineProps<{ rows: Target[] | null; selected: string; drafts: Record<string, Draft>; busy: string }>()
const emit = defineEmits<{ select: [node: string] }>()
const isTodo = (r: Target) => TO_DO.includes(r.action)
const draftOf = (r: Target) => { const d = props.drafts[r.item.node]; return d && (isTodo(r) || d.ripple) ? d : null }
const todo = computed(() => props.rows?.filter((r) => needsWork(r, props.drafts)) ?? [])
/** 상위 내규의 개정안과 대조한 조를 먼저 */
const rest = computed(() => (props.rows ?? []).filter((r) => !needsWork(r, props.drafts)).sort((a, b) => Number(!!draftOf(b)) - Number(!!draftOf(a))))
const more = ref(false)
const opened = computed(() => more.value || !todo.value.length || rest.value.some((r) => r.item.node === props.selected))
</script>

<template>
  <Panel title="정비 대상 내규" :icon="ListChecks">
    <template #actions><span v-if="rows" class="total">{{ todo.length }}<small>건</small></span></template>
    <LoadingBlock v-if="busy" :label="busy" />
    <p v-else-if="!rows" class="blank">분석 전</p>
    <div v-else class="scroll">
      <ul v-if="todo.length" class="reveal">
        <li v-for="r in todo" :key="r.item.node">
          <button type="button" :class="{ on: r.item.node === selected }" :aria-pressed="r.item.node === selected" @click="emit('select', r.item.node)">
            <span class="top"><Badge :tone="isTodo(r) ? ACTION_TONE[r.action] : 'warm'">{{ isTodo(r) ? r.action_label : '연동 개정' }}</Badge><span class="nm">{{ r.item.name }}</span></span>
            <span class="fix">{{ draftOf(r)?.head || r.findings[0].why }}</span>
          </button>
        </li>
      </ul>
      <p v-else class="none">정비 대상 없음</p>
      <template v-if="rest.length">
        <button type="button" class="more" :aria-expanded="opened" @click="more = !opened"><component :is="opened ? ChevronDown : ChevronRight" :size="14" :stroke-width="2" />그 외 영향 조항<b>{{ rest.length }}건</b></button>
        <ul v-if="opened" class="small">
          <li v-for="r in rest" :key="r.item.node">
            <button type="button" :class="{ on: r.item.node === selected }" :aria-pressed="r.item.node === selected" @click="emit('select', r.item.node)">
              <span class="top"><Badge :tone="ACTION_TONE[r.action]">{{ r.action_label }}</Badge><span class="nm">{{ r.item.name }}</span><Badge v-if="draftOf(r)" :tone="isLinkedRevision(draftOf(r)) ? 'warm' : 'default'">{{ isLinkedRevision(draftOf(r)) ? '연동 개정' : '현행 유지 가능' }}</Badge></span>
            </button>
          </li>
        </ul>
      </template>
    </div>
  </Panel>
</template>

<style scoped>
.scroll { flex: 1; min-height: 0; margin: 0 -8px; padding: 0 8px 2px; overflow-y: auto; }
.total { font-size: 20px; font-weight: 600; line-height: 1.2; font-variant-numeric: tabular-nums; color: var(--accent-primary); }
.total small { margin-left: 2px; font-size: 13px; font-weight: 500; }
.blank { display: flex; align-items: center; justify-content: center; flex: 1; min-height: 200px; margin: 0; border: 1px dashed var(--border-strong); border-radius: var(--radius-control); font-size: 13px; color: var(--text-muted); }
.none { margin: 0; padding: 14px 0; font-size: 13px; color: var(--text-muted); }
ul { display: flex; flex-direction: column; gap: 6px; margin: 0; padding: 0; list-style: none; }
li button { display: block; width: 100%; padding: 9px 12px; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-elevated); text-align: left; }
li button:hover { border-color: var(--border-strong); background: var(--bg-hover); }
li button.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.top { display: flex; flex-wrap: wrap; align-items: center; gap: 3px 7px; }
.nm { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.fix { display: block; margin-top: 4px; font-size: 13px; line-height: 1.55; color: var(--text-primary); }
.small { gap: 4px; }
.small li button { padding: 6px 10px; }
.small .nm { font-size: 13px; font-weight: 500; }
.more { display: inline-flex; align-items: center; gap: 4px; margin: 14px 0 8px; padding: 0; border: none; background: transparent; font-size: 13px; color: var(--text-secondary); }
.more:hover { color: var(--text-primary); }
.more b { font-weight: 600; font-variant-numeric: tabular-nums; }
.reveal { animation: reveal 0.24s ease-out; }
@keyframes reveal { from { opacity: 0; transform: translateX(-8px); } }
@media (prefers-reduced-motion: reduce) { .reveal { animation: none; } }
</style>
