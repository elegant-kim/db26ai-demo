<script setup lang="ts">
/**
 * SQL/PGQ — Property Graph 를 소개하는 최소한: ① 기존 표 위에 그래프를 "정의"만 한다(DDL) ② 같은 질문을 JOIN 과 MATCH 로 나란히.
 * 옛 화면의 그래프 관리·SQL vs SQL/PGQ·관계 탐색을 이 한 장으로 줄였다. 질문 셋은 app/envgraph.py 의 COMPARE_QUERIES 가 정본.
 * 그래프 생성/삭제는 샘플 환경에서만 — 실제 환경의 그래프는 데이터 쪽 소유라 읽기만 한다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Boxes, GitCompareArrows, CheckCircle2, AlertTriangle } from 'lucide-vue-next'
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
import VersusBox from '@/components/demo/VersusBox.vue'
import { rowsEqual } from '@/lib/normalize'
import { useGraphStore } from '@/stores/graph'

const g = useGraphStore()
const route = useRoute()
const confirmDrop = ref(false)
// `?run=1` 이면 mount 직후 한 번 실행한다 — 기능 지도 딥링크·헤드리스 캡처·시연용 (설계서 05 §3.3)
onMounted(() => { void g.loadPgq().then(() => { if (route.query.run !== undefined && !g.currentCompare) void g.compare() }) })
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
    <Card title="SQL Property Graph — 기존 표 위에 그래프를 정의만 한다" :icon="Boxes">
      <VersusBox left-title="전용 그래프 DB" left-desc="데이터를 별도 DB 로 옮겨 담고 계속 맞춰야 합니다. 전용 질의 언어, 트랜잭션은 따로."
        right-title="Oracle Property Graph (SQL/PGQ)">
        리소스 표(<span class="font-mono">ENV_RESOURCE</span>)와 관계 표(<span class="font-mono">ENV_RELATION</span>)는 그대로 두고,
        <strong style="color: var(--text-primary);">어느 표가 정점이고 어느 표가 간선인지</strong>만 선언합니다.
        질의는 SQL 안에서 <span class="font-mono">GRAPH_TABLE(… MATCH …)</span> — SQL:2023 표준입니다.
        <template #right><strong>복제 없음.</strong> 표에 행이 들어오는 순간 그래프에도 있습니다. 같은 SQL 문 안에서 JOIN·집계·JSON 과 섞어 씁니다.</template>
      </VersusBox>

      <div class="mt-4 flex flex-col gap-3">
        <div class="flex flex-wrap items-center gap-2">
          <Badge v-if="g.graphDef" :tone="g.graphDef.exists ? 'positive' : 'warm'">{{ g.graphDef.exists ? 'ENV_GRAPH 있음' : 'ENV_GRAPH 없음' }}</Badge>
          <template v-if="g.graphDef?.writable">
            <Button size="sm" :busy="g.busy === 'create'" :disabled="g.busy !== '' && g.busy !== 'create'" @click="g.manageGraph('create')">그래프 생성</Button>
            <Button size="sm" variant="danger" :busy="g.busy === 'drop'" :disabled="g.busy !== '' && g.busy !== 'drop'" @click="confirmDrop = true">그래프 삭제</Button>
            <span class="text-xs" style="color: var(--text-muted);">정의만 만들고 지웁니다 — 표와 데이터는 그대로입니다.</span>
          </template>
          <span v-else-if="g.graphDef?.note" class="text-xs" style="color: var(--text-muted);">{{ g.graphDef.note }}</span>
        </div>
        <div v-if="g.manageResult?.error" class="flex items-start gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">
          <AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-negative);" /><span class="font-mono text-xs break-all">{{ g.manageResult.error }}</span>
        </div>
        <div v-else-if="g.manageResult?.message" class="flex items-center gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-positive-soft); border-left: 3px solid var(--accent-positive); color: var(--text-primary);">
          <CheckCircle2 :size="16" :stroke-width="1.75" style="color: var(--accent-positive);" />{{ g.manageResult.message }}
        </div>
        <SqlBlock v-if="g.graphDef" :code="g.graphDef.ddl" label="그래프 정의 (DDL)" line-numbers max-height="360px" />
      </div>
    </Card>

    <Card title="같은 질문을 JOIN 과 MATCH 로" subtitle="결과는 같아야 합니다 — 달라지는 것은 문장의 모양입니다" :icon="GitCompareArrows">
      <div class="flex flex-wrap items-center gap-2 mb-2">
        <div class="flex-1 min-w-[280px] max-w-[560px]"><SearchableSelect v-model="selected" :options="options" placeholder="질문 선택" :searchable="false" /></div>
        <Button :busy="g.busy === 'compare'" :disabled="!g.compareQueries.length" @click="g.compare()">비교 실행</Button>
      </div>
      <p v-if="why" class="text-sm m-0 mb-4" style="color: var(--text-secondary);">{{ why }}</p>

      <div v-if="g.lastError" class="px-3 py-2.5 rounded-md text-sm mb-4" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ g.lastError }}</div>
      <LoadingBlock v-if="g.busy === 'compare' && !result" compact label="두 방식으로 실행 중…" />
      <EmptyState v-else-if="!result" :icon="GitCompareArrows" title="질문을 고르고 [비교 실행]을 누르세요" desc="3번 「쓰는데 접속 허용이 없는 연결」 이 하이라이트입니다 — 접속 장애의 원인을 그래프 질의로 찾습니다." compact />
      <CompareView v-else
        :left="{ title: `기존 SQL (JOIN) · ${lines(result.sql.sql)}줄`, elapsedMs: result.sql.elapsedMs, error: result.sql.error, rowCount: result.sql.rows.length }"
        :right="{ title: `SQL/PGQ (MATCH) · ${lines(result.pgq.sql)}줄`, elapsedMs: result.pgq.elapsedMs, error: result.pgq.error, rowCount: result.pgq.rows.length, badge: '26ai' }"
        :equal="equal">
        <template #left>
          <SqlBlock :code="result.sql.sql" label="SQL" max-height="300px" />
          <div class="mt-2"><ResultTable :rows="result.sql" dense max-height="340px" /></div>
        </template>
        <template #right>
          <SqlBlock :code="result.pgq.sql" label="SQL/PGQ" max-height="300px" badge="GRAPH_TABLE" />
          <div class="mt-2"><ResultTable :rows="result.pgq" dense max-height="340px" /></div>
        </template>
      </CompareView>
    </Card>

    <ConfirmModal :open="confirmDrop" title="샘플 그래프 정의를 삭제할까요?" danger confirm-label="삭제" :busy="g.busy === 'drop'"
      @confirm="confirmDrop = false; g.manageGraph('drop')" @cancel="confirmDrop = false">
      그래프는 표 위의 정의라 데이터는 그대로입니다. 지운 동안 「그래프 탐색」 과 비교의 SQL/PGQ 쪽이 실패합니다 — [그래프 생성] 으로 다시 만듭니다.
    </ConfirmModal>
  </div>
</template>
