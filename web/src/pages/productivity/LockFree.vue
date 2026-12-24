<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { Lock, Play, RotateCcw } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Stat from '@/components/ui/Stat.vue'
import StepList from '@/components/demo/StepList.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import { useRunParam } from '@/composables/useRunParam'
import { useProductivityStore } from '@/stores/productivity'

const p = useProductivityStore()
const route = useRoute()
const steps = computed(() => p.steps.lockfree)
const running = computed(() => p.busy === 'lockfree')
const sum = computed(() => p.lockfreeSummary)
const FIELDS = [
  { key: 'balance', label: '초기 잔액' },
  { key: 'a', label: '세션 A 차감' },
  { key: 'b', label: '세션 B 차감' },
  { key: 'c', label: '세션 C 차감' },
] as const
const valid = computed(() => FIELDS.every((f) => Number.isInteger(p.params.lockfree[f.key]) && p.params.lockfree[f.key] >= 1))
// `?run=1` 이면 열자마자 한 번 실행한다 (기능 지도 딥링크 · 캡처 · 시연)
useRunParam('/productivity', () => { if (!steps.value) void p.run('lockfree') }, () => (route.query.sub ?? 'lockfree') === 'lockfree')
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="Lock-Free Reservations" subtitle="RESERVABLE 컬럼 — 증감을 예약 저널에 기록하고 COMMIT 시점에 합산" :icon="Lock">
      <template #actions>
        <Button variant="ghost" size="sm" :disabled="running" title="기본값으로" aria-label="입력값을 기본값으로" @click="p.resetParams('lockfree')"><RotateCcw :size="14" :stroke-width="2" /></Button>
        <Button :busy="running" :disabled="!valid || (p.busy !== '' && !running)" @click="p.run('lockfree')"><Play :size="14" :stroke-width="2" /> 시뮬레이션 실행</Button>
      </template>
      <div class="flex flex-wrap items-end gap-3 mb-4">
        <label v-for="f in FIELDS" :key="f.key" class="flex flex-col gap-1 text-xs" style="color: var(--text-secondary);">{{ f.label }}
          <input v-model.number="p.params.lockfree[f.key]" type="number" min="1" :disabled="running" class="w-28 rounded-md px-2 py-1.5 text-sm tabular-nums"
            style="background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);" />
        </label>
        <code class="font-mono text-xs pb-2" style="color: var(--text-muted);">balance NUMBER RESERVABLE CONSTRAINT … CHECK (balance &gt;= 0)</code>
      </div>

      <div v-if="sum && sum.reservable_b_ms != null && sum.plain_b_ms != null" class="grid grid-cols-1 md:grid-cols-3 gap-3 mb-4">
        <Stat label="세션 B UPDATE · RESERVABLE 컬럼" :value="fmtMs(sum.reservable_b_ms)" hint="A 미커밋 상태에서 대기 없음" tone="positive" size="md" />
        <Stat label="세션 B UPDATE · 일반 컬럼" :value="fmtMs(sum.plain_b_ms)" hint="A 의 COMMIT 까지 행 잠금 대기" tone="warm" size="md" />
        <Stat label="최종 잔액" :value="fmtNum(sum.final_balance)" :hint="sum.c_rejected ? '세션 C 는 CHECK 제약으로 거부' : '세 세션 모두 반영'" size="md" />
      </div>

      <ErrorBox :message="p.error.lockfree" mono class="mb-3" />
      <EmptyState v-if="!steps && !running" :icon="Lock" title="[시뮬레이션 실행]" desc="세션 4개 · 데모 테이블 2개 생성 후 삭제 · 약 4초" compact />
      <StepList v-else :steps="steps ?? []" :running="running" fail-label="거부" />
    </Card>
  </div>
</template>
