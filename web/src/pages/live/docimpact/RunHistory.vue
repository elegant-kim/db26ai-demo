<script setup lang="ts">
/** 실행 이력 — 저장된 실행 결과를 질문마다 묶어 보이고 다시 연다. 고정한 결과는 보관 건수를 넘겨도 남는다. */
import { computed, onBeforeUnmount, onDeactivated, onMounted, ref } from 'vue'
import { History, Pin, X as XIcon } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import { fmtDateTime, fmtMs } from '@/lib/format'
import { METHOD_IDS, type MethodId, type RunHead } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import { useDialogFocus } from '@/composables/useDialogFocus'

const props = defineProps<{ store: DocImpactStore }>()
const emit = defineEmits<{ close: [] }>()
const s = props.store

/** 같은 질문 · 같은 개정 조항 — 방식마다 하나: 고정한 것, 정상 종료한 것, 나중 것의 차례(목록은 나중 것부터 온다) */
const rank = (r: RunHead) => (r.pinned ? 4 : 0) + (r.status === 'OK' ? 2 : r.status === 'PARTIAL' ? 1 : 0)
const groups = computed(() => {
  const out = new Map<string, { question: string; subject: string[]; at: string; runs: Partial<Record<MethodId, RunHead>> }>()
  for (const r of s.history ?? []) {
    const key = `${r.question}|${r.subject.join(',')}`
    const g = out.get(key) ?? { question: r.question, subject: r.subject, at: r.created_at, runs: {} }
    if (r.method && (!g.runs[r.method] || rank(r) > rank(g.runs[r.method]!))) g.runs[r.method] = r
    out.set(key, g)
  }
  return [...out.values()]
})
async function open(g: { runs: Partial<Record<MethodId, RunHead>> }) {
  await s.open(METHOD_IDS.flatMap((m) => (g.runs[m] ? [g.runs[m]!.run_id] : [])))
  emit('close')                                        // 열지 못했으면 까닭은 질문 칸 아래에 보인다
}
const panel = ref<HTMLElement | null>(null)
useDialogFocus(() => true, panel)
function onKey(e: KeyboardEvent) { if (e.key === 'Escape') emit('close') }
onMounted(() => { void s.loadHistory(); window.addEventListener('keydown', onKey) })
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
onDeactivated(() => emit('close'))                    // 페이지가 KeepAlive 라 다른 메뉴로 가도 body 에 띄운 창은 남는다
</script>

<template>
  <Teleport to="body">
    <div class="fixed inset-0 z-[60]" style="background: rgba(0,0,0,0.4);" @click.self="emit('close')">
      <aside ref="panel" role="dialog" aria-modal="true" aria-label="실행 이력" tabindex="-1" class="absolute right-0 top-0 bottom-0 w-full max-w-[680px] flex flex-col outline-none" style="background: var(--bg-base); box-shadow: var(--shadow-elevated);">
        <header class="flex items-center justify-between px-5 shrink-0" style="height: 56px; border-bottom: 1px solid var(--border-default);">
          <span class="flex items-center gap-2 font-semibold text-base" style="color: var(--text-primary);"><History :size="18" :stroke-width="1.75" style="color: var(--accent-primary);" /> 실행 이력</span>
          <button class="p-1.5 rounded-md" style="color: var(--text-secondary);" title="닫기 (ESC)" @click="emit('close')"><XIcon :size="18" :stroke-width="1.75" /></button>
        </header>
        <div class="flex-1 overflow-auto p-5">
          <p v-if="s.historyError" class="m-0 mb-3 text-sm" style="color: var(--accent-negative);">{{ s.historyError }}</p>
          <LoadingBlock v-if="!s.history && !s.historyError" compact />
          <EmptyState v-else-if="!groups.length" :icon="History" title="실행 이력 없음" compact />
          <ul v-else class="m-0 p-0 list-none flex flex-col gap-3">
            <li v-for="(g, i) in groups" :key="i" class="group">
              <div class="flex items-start gap-3">
                <div class="flex-1 min-w-0">
                  <div class="text-sm font-medium" style="color: var(--text-primary);">{{ g.question }}</div>
                  <div class="text-xs mt-0.5" style="color: var(--text-muted);">{{ fmtDateTime(g.at) }} · {{ g.subject.map((n) => s.cardOf(n)?.name ?? n).join(', ') }}</div>
                </div>
                <Button size="sm" variant="secondary" @click="open(g)">열기</Button>
              </div>
              <div class="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                <template v-for="m in METHOD_IDS" :key="m">
                  <span v-if="g.runs[m]" class="inline-flex items-center gap-1.5 text-xs" style="color: var(--text-secondary);">
                    {{ s.info?.methods[m] }} <Badge tone="code">{{ fmtMs(g.runs[m]!.elapsed_ms) }}</Badge>
                    <Badge v-if="g.runs[m]!.status !== 'OK'" tone="negative">{{ g.runs[m]!.status === 'ERROR' ? '오류' : '일부 오류' }}</Badge>
                    <button type="button" class="pin" :class="{ on: g.runs[m]!.pinned }" :title="g.runs[m]!.pinned ? '고정 해제' : '고정'" @click="s.pin(g.runs[m]!)"><Pin :size="13" :stroke-width="1.75" :fill="g.runs[m]!.pinned ? 'currentColor' : 'none'" /></button>
                  </span>
                </template>
              </div>
            </li>
          </ul>
        </div>
      </aside>
    </div>
  </Teleport>
</template>

<style scoped>
.group { padding: 12px 14px; border: 1px solid var(--border-default); border-radius: var(--radius-card); background: var(--bg-elevated); }
.pin { display: inline-flex; padding: 3px; border: none; border-radius: 4px; background: transparent; color: var(--text-muted); }
.pin:hover, .pin.on { color: var(--accent-primary); }
</style>
