<script setup lang="ts">
/**
 * 단계 카드 목록 — 시뮬레이션·파이프라인처럼 "순서가 내용"인 결과를 그린다 (설계서 05 §6.2).
 * 실패는 오류가 아니라 "거부됨" 서사일 때가 많아 라벨을 props 로 바꿀 수 있다.
 * 단계에 세션 · 소요 시간 · 바인드 · DB 오류 원문 · 조회 결과가 실려 오면 같이 그린다(2026-12-25).
 */
import { computed } from 'vue'
import { CheckCircle2, XCircle, Hourglass } from 'lucide-vue-next'
import type { Step } from '@/lib/types/steps'
import { fmtMs } from '@/lib/format'
import Badge from '@/components/ui/Badge.vue'
import SqlBlock from './SqlBlock.vue'
import ResultTable from './ResultTable.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'

const props = withDefaults(defineProps<{
  steps: Step[]
  /** 지금까지 드러낼 단계 수 — 생략하면 전부(단계가 생길 때마다 오는 SSE 는 생략한다) */
  revealed?: number
  running?: boolean
  okLabel?: string
  failLabel?: string
  waitLabel?: string
  pendingLabel?: string
}>(), { revealed: undefined, running: false, okLabel: '성공', failLabel: '거부', waitLabel: '대기', pendingLabel: '다음 단계 실행 중…' })

const shown = computed(() => props.revealed === undefined ? props.steps : props.steps.slice(0, props.revealed))
const pending = computed(() => props.running && (props.revealed === undefined || shown.value.length < props.steps.length))

type State = 'ok' | 'fail' | 'wait'
const stateOf = (s: Step): State => s.state ?? (s.success ? 'ok' : 'fail')
const TONE: Record<State, { fg: string; bg: string }> = {
  ok: { fg: 'var(--accent-positive)', bg: 'var(--accent-positive-soft)' },
  fail: { fg: 'var(--accent-negative)', bg: 'var(--accent-negative-soft)' },
  wait: { fg: 'var(--accent-warm)', bg: 'var(--accent-warm-soft)' },
}
const ICON = { ok: CheckCircle2, fail: XCircle, wait: Hourglass }
const label = (s: Step) => ({ ok: props.okLabel, fail: props.failLabel, wait: props.waitLabel })[stateOf(s)]
const bindText = (b: Record<string, unknown>) => Object.entries(b).map(([k, v]) => `:${k} = ${v}`).join(' · ')
</script>

<template>
  <ol class="m-0 p-0 list-none flex flex-col gap-2.5">
    <li v-for="(s, i) in shown" :key="i" class="step rounded-md px-3.5 py-3"
      :style="{ background: TONE[stateOf(s)].bg, borderLeft: `3px solid ${TONE[stateOf(s)].fg}` }">
      <div class="flex items-start gap-2.5">
        <component :is="ICON[stateOf(s)]" :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" :style="{ color: TONE[stateOf(s)].fg }" />
        <div class="min-w-0 flex-1">
          <div class="text-sm flex flex-wrap items-center gap-x-2 gap-y-1" style="color: var(--text-primary); line-height: 1.6;">
            <span class="font-semibold">Step {{ i + 1 }}</span>
            <span v-if="s.session" class="text-[11px] font-semibold px-1.5 py-0.5 rounded" style="background: var(--bg-elevated); color: var(--text-secondary); border: 1px solid var(--border-default);">{{ /^[A-Z]$/.test(s.session) ? `세션 ${s.session}` : s.session }}</span>
            <span class="text-[11px] font-medium px-1.5 py-0.5 rounded" :style="{ background: 'var(--bg-elevated)', color: TONE[stateOf(s)].fg }">{{ label(s) }}</span>
            <span>{{ s.description }}</span>
            <span v-if="s.elapsed_ms != null" class="ml-auto text-xs tabular-nums whitespace-nowrap" style="color: var(--text-secondary);">소요 시간 {{ fmtMs(s.elapsed_ms) }}</span>
          </div>
          <div v-if="s.etag" class="mt-1.5"><Badge tone="code">ETag {{ s.etag }}</Badge></div>
          <div v-if="s.error" class="mt-1.5 font-mono text-xs break-all" style="color: var(--accent-negative);">{{ s.error }}</div>
          <div v-if="s.sql" class="mt-2"><SqlBlock :code="s.sql" label="SQL" max-height="220px" /></div>
          <div v-if="s.binds" class="mt-1 font-mono text-[11px]" style="color: var(--text-muted);">{{ bindText(s.binds) }}</div>
          <div v-if="s.result" class="mt-2"><ResultTable :rows="s.result" dense hide-footer max-height="200px" /></div>
        </div>
      </div>
    </li>
    <li v-if="pending"><LoadingBlock compact :label="pendingLabel" /></li>
  </ol>
</template>
