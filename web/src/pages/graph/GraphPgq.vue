<script setup lang="ts">
/**
 * SQL/PGQ — ① 기존 표 위에 그래프를 "정의"만 한다(DDL) ② 같은 질문을 JOIN 과 MATCH 로 나란히.
 * 옛 화면의 그래프 관리·SQL vs SQL/PGQ·관계 탐색을 이 한 장으로 줄였다. 질문 셋은 app/envgraph.py 의 COMPARE_QUERIES 가 정본.
 * 그래프 생성/삭제는 샘플 환경에서만 — 실제 환경의 그래프는 데이터 쪽 소유라 읽기만 한다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Boxes, GitCompareArrows, CheckCircle2 } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import CompareView from '@/components/demo/CompareView.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { useRunParam } from '@/composables/useRunParam'
import { rowsEqual } from '@/lib/normalize'
import { useGraphStore } from '@/stores/graph'

const g = useGraphStore()
const route = useRoute()
const confirmDrop = ref(false)
onMounted(() => { void g.loadPgq() })
// `?run=1` 이면 한 번 실행한다 — 기능 지도 딥링크·헤드리스 캡처·시연용 (설계서 05 §3.3)
useRunParam('/graph', () => { void g.loadPgq().then(() => { if (!g.currentCompare) void g.compare() }) },
  () => route.query.sub !== 'rdf' && route.query.part === 'pgq')
watch(() => [g.source, g.mask], () => { void g.loadPgq(true) })

const options = computed(() => g.compareQueries.map((q) => ({ value: String(q.index), label: q.label })))
const selected = computed({ get: () => String(g.compareIndex), set: (v: string) => { g.compareIndex = Number(v) } })
const why = computed(() => g.compareQueries[g.compareIndex]?.why ?? '')
const result = computed(() => g.currentCompare)
const equal = computed(() => (result.value && !result.value.sql.error && !result.value.pgq.error) ? rowsEqual(result.value.sql, result.value.pgq) : null)
const lines = (s?: string) => (s ? s.split('\n').length : 0)
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="SQL Property Graph" subtitle="기존 테이블 위의 그래프 정의" :icon="Boxes">
      <div class="flex flex-col gap-3">
        <div class="flex flex-wrap items-center gap-2">
          <Badge v-if="g.graphDef" :tone="g.graphDef.exists ? 'positive' : 'warm'">{{ g.graphDef.exists ? 'ENV_GRAPH 있음' : 'ENV_GRAPH 없음' }}</Badge>
          <template v-if="g.graphDef?.writable">
            <Button size="sm" :busy="g.busy === 'create'" :disabled="g.busy !== '' && g.busy !== 'create'" @click="g.manageGraph('create')">그래프 생성</Button>
            <Button size="sm" variant="danger" :busy="g.busy === 'drop'" :disabled="g.busy !== '' && g.busy !== 'drop'" @click="confirmDrop = true">그래프 삭제</Button>
            <span class="text-xs" style="color: var(--text-muted);">정의만 생성 · 삭제 — 테이블 데이터는 유지</span>
          </template>
          <span v-else-if="g.graphDef?.note" class="text-xs" style="color: var(--text-muted);">{{ g.graphDef.note }}</span>
        </div>
        <ErrorBox mono :message="g.manageResult?.error" />
        <ErrorBox v-if="g.graphDef && !g.graphDef.exists" mono :message="g.graphDef.reason" />
        <div v-if="g.manageResult?.message && !g.manageResult.error" class="flex items-center gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-positive-soft); border-left: 3px solid var(--accent-positive); color: var(--text-primary);">
          <CheckCircle2 :size="16" :stroke-width="1.75" style="color: var(--accent-positive);" />{{ g.manageResult.message }}
        </div>
        <SqlBlock v-if="g.graphDef" :code="g.graphDef.ddl" label="그래프 정의 (DDL)" line-numbers max-height="360px" />
      </div>
    </Card>

    <Card title="JOIN · MATCH 비교" :icon="GitCompareArrows">
      <div class="flex flex-wrap items-center gap-2 mb-2">
        <div class="flex-1 min-w-[280px] max-w-[560px]"><SearchableSelect v-model="selected" :options="options" placeholder="질문 선택" :searchable="false" /></div>
        <Button :busy="g.busy === 'compare'" :disabled="!g.compareQueries.length" @click="g.compare()">비교 실행</Button>
      </div>
      <p v-if="why" class="text-sm m-0 mb-4" style="color: var(--text-secondary);">{{ why }}</p>

      <ErrorBox class="mb-4" :message="g.lastError"><Button size="sm" variant="ghost" @click="g.compareQueries.length ? g.compare() : g.loadPgq(true)">다시 조회</Button></ErrorBox>
      <LoadingBlock v-if="g.busy === 'compare' && !result" compact label="실행 중" />
      <EmptyState v-else-if="!result" :icon="GitCompareArrows" title="비교 실행" desc="질문을 선택해 JOIN · MATCH 를 함께 실행" compact />
      <CompareView v-else
        :left="{ title: `기존 SQL (JOIN) · ${lines(result.sql.sql)}줄`, elapsedMs: result.sql.elapsedMs, error: result.sql.error, rowCount: result.sql.rows.length }"
        :right="{ title: `SQL/PGQ (MATCH) · ${lines(result.pgq.sql)}줄`, elapsedMs: result.pgq.elapsedMs, error: result.pgq.error, rowCount: result.pgq.rows.length, badge: '26ai' }"
        :equal="equal">
        <template #left>
          <SqlBlock :code="result.sql.sql" label="SQL" max-height="300px" />
          <div class="mt-2"><ResultTable :rows="result.sql" dense max-height="340px" /></div>
          <details class="mt-2">
            <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">실행계획</summary>
            <ErrorBox v-if="result.sqlPlan.error" class="mt-2" mono :message="result.sqlPlan.error" />
            <div v-else-if="result.sqlPlan.text" class="mt-2"><SqlBlock :code="result.sqlPlan.text" label="DBMS_XPLAN" lang="text" max-height="300px" /></div>
          </details>
        </template>
        <template #right>
          <SqlBlock :code="result.pgq.sql" label="SQL/PGQ" max-height="300px" badge="GRAPH_TABLE" />
          <div class="mt-2"><ResultTable :rows="result.pgq" dense max-height="340px" /></div>
          <details class="mt-2">
            <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">실행계획</summary>
            <ErrorBox v-if="result.pgqPlan.error" class="mt-2" mono :message="result.pgqPlan.error" />
            <div v-else-if="result.pgqPlan.text" class="mt-2"><SqlBlock :code="result.pgqPlan.text" label="DBMS_XPLAN" lang="text" max-height="300px" /></div>
          </details>
        </template>
      </CompareView>
    </Card>

    <ConfirmModal :open="confirmDrop" title="샘플 그래프 정의를 삭제할까요?" danger confirm-label="삭제" :busy="g.busy === 'drop'"
      @confirm="confirmDrop = false; g.manageGraph('drop')" @cancel="confirmDrop = false">
      테이블 데이터는 유지됩니다. 삭제한 동안 「그래프 탐색」 과 SQL/PGQ 비교는 실패합니다. 복구: [그래프 생성].
    </ConfirmModal>
  </div>
</template>
