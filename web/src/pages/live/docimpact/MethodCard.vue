<script setup lang="ts">
/** 방식 하나의 카드 — 실행 단추와, 실행한 뒤의 요약(개정 대상 · 연동 확인 · 응답 시간 · LLM 호출). 카드를 누르면 그 방식의 결과를 본다. */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ArrowUpRight, Play, RotateCcw, Square } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import { fmtMs } from '@/lib/format'
import { METHOD_TECH, type MethodId } from '@/lib/docimpact'
import { menuById } from '@/lib/menu'
import type { MethodRun } from '@/stores/docimpact'

const props = defineProps<{ method: MethodId; label: string; run: MethodRun; active: boolean; disabled: boolean; space: string; profile?: string }>()
const emit = defineEmits<{ select: []; run: []; stop: [] }>()

// 그 방식의 기능 메뉴
const MENU = { nlp: 'nl2sql', vector: 'vector', ontology: 'graph' } as const
const menu = computed(() => ({
  nlp: { label: 'NL2SQL', to: { path: '/nl2sql', query: { sub: 'ask', ...(props.profile ? { profile: props.profile } : {}) } } },
  vector: { label: 'Vector Search', to: { path: '/vector', query: { sub: 'search' } } },
  ontology: { label: 'RDF', to: { path: '/graph', query: { sub: 'rdf', set: props.space } } },
})[props.method])

const now = ref(Date.now())
let timer: ReturnType<typeof setInterval> | undefined
watch(() => props.run.status, (v) => { clearInterval(timer); if (v === 'running') { now.value = Date.now(); timer = setInterval(() => { now.value = Date.now() }, 250) } }, { immediate: true })
onBeforeUnmount(() => clearInterval(timer))

const picks = computed(() => {
  const all = props.run.result?.answers.flatMap((a) => a.picks) ?? []
  const fix = new Set(all.filter((p) => p.action === 'fix').map((p) => p.node))
  return { fix: fix.size, check: new Set(all.filter((p) => !fix.has(p.node)).map((p) => p.node)).size }      // 개정 조항이 여럿이면 한쪽에서는 개정 대상, 다른 쪽에서는 연동 확인일 수 있다
})
const step = computed(() => Object.values(props.run.steps).flat().filter((x) => x.status === 'running').map((x) => x.label)[0] ?? '실행 중')
</script>

<template>
  <div class="method" :class="{ active }" @click="emit('select')">
    <div class="flex items-start justify-between gap-2">
      <button type="button" class="head" :aria-pressed="active" @click.stop="emit('select')">
        <span class="no"><component :is="menuById(MENU[method]).icon" :size="14" :stroke-width="2" /></span>
        <span class="name">{{ label }}</span>
      </button>
      <RouterLink :to="menu.to" class="go" @click.stop>{{ menu.label }}<ArrowUpRight :size="12" :stroke-width="1.75" /></RouterLink>
      <Button v-if="run.status === 'running'" size="sm" variant="secondary" title="실행 중지" @click.stop="emit('stop')"><Square :size="12" :stroke-width="2" /> 중지</Button>
      <Button v-else size="sm" :variant="run.result ? 'secondary' : 'primary'" :disabled="disabled" @click.stop="emit('run')">
        <component :is="run.result ? RotateCcw : Play" :size="13" :stroke-width="2" /> {{ run.result ? '재실행' : '실행' }}
      </Button>
    </div>
    <p class="tech">{{ METHOD_TECH[method] }}</p>
    <div class="foot">
      <template v-if="run.status === 'running'">
        <span class="spin"></span><span>{{ step }}</span><span class="tabular-nums" style="color: var(--text-muted);">{{ ((now - run.started) / 1000).toFixed(0) }}초</span>
      </template>
      <template v-else-if="run.result">
        <span class="num" :class="{ zero: !picks.fix }">개정 대상 <b>{{ picks.fix }}</b></span>
        <span class="num" :class="{ zero: !picks.check }">연동 확인 <b>{{ picks.check }}</b></span>
        <span class="flex-1"></span>
        <Badge v-if="run.status === 'error' || run.result.status !== 'OK'" tone="negative">{{ run.result.status === 'PARTIAL' ? '일부 오류' : '오류' }}</Badge>
        <Badge v-else-if="run.saved">저장된 결과</Badge>
        <span class="time tabular-nums">{{ fmtMs(run.result.elapsed_ms) }}</span>
      </template>
      <span v-else-if="run.status === 'error'" style="color: var(--accent-negative);">오류</span>
      <span v-else style="color: var(--text-muted);">미실행</span>
    </div>
  </div>
</template>

<style scoped>
.method { display: flex; flex-direction: column; justify-content: space-between; gap: 12px; padding: 14px 16px; border: 1px solid var(--border-default); border-radius: var(--radius-card); background: var(--bg-elevated); box-shadow: var(--shadow-card); cursor: pointer; transition: border-color 0.15s; }
.method:hover { border-color: var(--border-strong); }
.method.active { border-color: var(--accent-primary); box-shadow: inset 0 0 0 1px var(--accent-primary); }
.go { display: inline-flex; align-items: center; gap: 2px; margin-left: auto; padding-top: 4px; color: var(--accent-primary); font-size: 12px; white-space: nowrap; }
.head { display: flex; align-items: flex-start; gap: 10px; min-width: 0; padding: 0; border: none; background: transparent; text-align: left; }
.no { display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px; border-radius: 50%; background: var(--bg-surface); color: var(--text-secondary); font-size: 13px; font-weight: 600; flex-shrink: 0; }
.active .no { background: var(--accent-primary); color: var(--text-on-accent); }
.name { display: block; font-size: 15px; font-weight: 600; color: var(--text-primary); line-height: 1.6; }
.tech { margin: -6px 0 0; font-size: 12.5px; color: var(--text-muted); }
.foot { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; min-height: 24px; white-space: nowrap; font-size: 13px; color: var(--text-secondary); }
.num b { margin-left: 2px; font-size: 16px; font-weight: 600; color: var(--text-primary); font-variant-numeric: tabular-nums; }
.num.zero b { color: var(--text-muted); }
.time { font-family: var(--font-mono); font-size: 12px; }
.spin { width: 13px; height: 13px; border-radius: 50%; border: 2px solid var(--accent-primary); border-top-color: transparent; animation: turn 0.8s linear infinite; }
@keyframes turn { to { transform: rotate(360deg); } }
</style>
