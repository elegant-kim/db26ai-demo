<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { Zap, Play } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Stat from '@/components/ui/Stat.vue'
import StepList from '@/components/demo/StepList.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtMs } from '@/lib/format'
import { useRunParam } from '@/composables/useRunParam'
import { useProductivityStore } from '@/stores/productivity'

const p = useProductivityStore()
const route = useRoute()
const steps = computed(() => p.steps.priority)
const running = computed(() => p.busy === 'priority')
const sum = computed(() => p.prioritySummary)
const valid = computed(() => Number.isInteger(p.params.priority.hold_s) && p.params.priority.hold_s >= 2 && p.params.priority.hold_s <= 10)
useRunParam('/productivity', () => { if (!steps.value) void p.run('priority') }, () => route.query.sub === 'priority')
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="Priority Transactions" subtitle="TXN_PRIORITY — HIGH 가 LOW 의 행 잠금에 막히면 대기 목표 경과 후 DB 가 LOW 를 롤백" :icon="Zap">
      <template #actions>
        <Button :busy="running" :disabled="!valid || (p.busy !== '' && !running)" @click="p.run('priority')"><Play :size="14" :stroke-width="2" /> 시뮬레이션 실행</Button>
      </template>
      <div class="flex flex-wrap items-end gap-3 mb-4">
        <label class="flex flex-col gap-1 text-xs" style="color: var(--text-secondary);">대기 관찰 시간(초) · 2~10
          <input v-model.number="p.params.priority.hold_s" type="number" min="2" max="10" :disabled="running" class="w-28 rounded-md px-2 py-1.5 text-sm tabular-nums"
            style="background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);" />
        </label>
        <code class="font-mono text-xs pb-2" style="color: var(--text-muted);">ALTER SESSION SET TXN_PRIORITY = HIGH | MEDIUM | LOW</code>
      </div>

      <div v-if="sum" class="grid grid-cols-1 md:grid-cols-3 gap-3 mb-4">
        <Stat label="PRIORITY_TXNS_HIGH_WAIT_TARGET" :value="sum.target_s == null ? '미설정' : `${sum.target_s}초`" hint="이 DB 의 현재 값 (V$PARAMETER)" size="md" />
        <Stat label="자동 롤백" :value="sum.auto_rollback ? '발생' : '없음'" :hint="sum.armed ? '대기 목표 경과 시 LOW 롤백' : '대기 목표 미설정 — HIGH 는 LOW 가 끝날 때까지 대기'" :tone="sum.auto_rollback ? 'positive' : 'warm'" size="md" />
        <Stat label="세션 B(HIGH) UPDATE 대기" :value="fmtMs(sum.high_waited_ms)" size="md" />
      </div>

      <ErrorBox :message="p.error.priority" mono class="mb-3" />
      <EmptyState v-if="!steps && !running" :icon="Zap" title="[시뮬레이션 실행]" desc="세션 3개 · 데모 테이블 1개 생성 후 삭제 · 대기 관찰 시간 + 약 2초" compact />
      <StepList v-else :steps="steps ?? []" :running="running" fail-label="롤백됨" />
    </Card>
  </div>
</template>
