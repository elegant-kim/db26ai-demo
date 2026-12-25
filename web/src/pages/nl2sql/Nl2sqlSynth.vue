<script setup lang="ts">
/** 「합성 데이터」 서브탭 — 데모 테이블 DDL → 설정 → [생성 실행] → 단계 → 만들어진 행과 제약 확인. 프로필은 페이지 머리의 것. */
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { Play, RotateCcw, Sparkles, Table2, Settings2, ListOrdered } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Stat from '@/components/ui/Stat.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import StepList from '@/components/demo/StepList.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { useRunParam } from '@/composables/useRunParam'
import { fmtMs, fmtNum } from '@/lib/format'
import { useNl2sqlStore } from '@/stores/nl2sql'
import { useNl2sqlSynthStore } from '@/stores/nl2sqlSynth'

const y = useNl2sqlSynthStore()
const s = useNl2sqlStore()
const route = useRoute()

onMounted(() => { void s.init(route.query.profile); void y.loadMeta() })

const ddl = computed(() => (y.meta?.ddl ?? []).map((x) => `${x};`).join('\n\n'))
const sum = computed(() => y.summary)
const tables = computed(() => (y.steps ?? []).filter((x) => (x.kind === 'parent' || x.kind === 'child') && x.result))
// 행 표와 제약 확인 값은 위에 따로 그린다 — 단계에서는 생성 상태만 남긴다
const stepsShown = computed(() => (y.steps ?? []).map((x) => (x.kind === 'generate' ? x : { ...x, result: null })))
const tableName = (description: string) => description.split(' ')[0]

// `?run=1` — 기본값으로 한 번 실행
useRunParam('/nl2sql', () => {
  void (async () => {
    await Promise.all([s.init(route.query.profile), y.loadMeta()])
    if (y.running) return
    y.reset()
    await y.run(s.profile)
  })()
}, () => route.query.sub === 'synth')
</script>

<template>
  <div class="flex flex-col gap-4">
    <Card title="테이블 정의" subtitle="데모 테이블 2개 — 실행마다 생성 후 삭제" :icon="Table2">
      <SqlBlock v-if="ddl" :code="ddl" label="DDL · COMMENT" max-height="260px" />
    </Card>

    <Card title="설정" subtitle="DBMS_CLOUD_AI.GENERATE_SYNTHETIC_DATA — COMMENT · 제약 · 지시문을 LLM에 전달해 행 생성" :icon="Settings2">
      <template #actions>
        <Button variant="ghost" size="sm" :disabled="y.running" title="기본값으로" aria-label="입력값을 기본값으로" @click="y.reset()"><RotateCcw :size="14" :stroke-width="2" /></Button>
        <Button :busy="y.running" :disabled="!y.valid || !s.profile || !y.meta" @click="y.run(s.profile)"><Play :size="14" :stroke-width="2" /> 생성 실행</Button>
      </template>
      <div class="flex flex-wrap items-end gap-3">
        <label class="field">부모 행 수 (1~{{ y.limits.rows.parent }})
          <input v-model.number="y.rowsParent" type="number" min="1" :max="y.limits.rows.parent" :disabled="y.running" class="input w-28 tabular-nums" />
        </label>
        <label class="field">자식 행 수 (1~{{ y.limits.rows.child }})
          <input v-model.number="y.rowsChild" type="number" min="1" :max="y.limits.rows.child" :disabled="y.running" class="input w-28 tabular-nums" />
        </label>
        <label class="field flex-1 min-w-[280px]">지시문 (user_prompt) · {{ y.prompt.length }} / {{ y.limits.prompt }}
          <input v-model="y.prompt" type="text" :maxlength="y.limits.prompt" :disabled="y.running" class="input w-full" />
        </label>
      </div>
    </Card>

    <ErrorBox :message="y.error" mono />

    <Card v-if="sum" title="생성 결과" :subtitle="y.ranProfile" :icon="Sparkles">
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="행 수 · 부모 / 자식" :value="`${fmtNum(sum.parent_rows)} / ${fmtNum(sum.child_rows)}`" size="md" />
        <Stat label="FK가 끊긴 행" :value="fmtNum(sum.orphans)" :tone="sum.orphans ? 'negative' : 'positive'" size="md" />
        <Stat label="CHECK 위반" :value="fmtNum(sum.violations)" :tone="sum.violations ? 'negative' : 'positive'" size="md" />
        <Stat label="생성 호출 소요 시간" :value="fmtMs(sum.gen_ms)" :tone="sum.generated ? 'default' : 'negative'" :hint="sum.generated ? undefined : '생성 실패'" size="md" />
      </div>
      <div class="flex flex-col gap-4 mt-4">
        <div v-for="t in tables" :key="t.kind">
          <div class="text-xs font-mono mb-1.5" style="color: var(--text-secondary);">{{ tableName(t.description) }}</div>
          <ResultTable :rows="t.result!" dense max-height="320px" />
        </div>
      </div>
    </Card>

    <Card v-if="y.steps || y.running" title="처리 단계" :icon="ListOrdered">
      <StepList :steps="stepsShown" :running="y.running" fail-label="실패" />
    </Card>
  </div>
</template>

<style scoped>
.field { display: flex; flex-direction: column; gap: 4px; font-size: 0.75rem; color: var(--text-secondary); }
.input { border-radius: 6px; padding: 6px 8px; font-size: 0.875rem; background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary); }
</style>
