<script setup lang="ts">
/** 「내부」 서브탭 — 테이블 생성 · 조회, Hybrid Vector Index 내부, 실행계획 비교, 임베딩 설정 · ONNX 모델 */
import { computed, onMounted, ref } from 'vue'
import { Table2, ListTree, Layers } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import Segmented from '@/components/demo/Segmented.vue'
import VectorEmbedding from './VectorEmbedding.vue'
import CompareView from '@/components/demo/CompareView.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import VectorLinked from './VectorLinked.vue'
import VectorDeleteModal from './VectorDeleteModal.vue'
import { fmtNum } from '@/lib/format'
import { deleteBlockReason, planNote } from '@/lib/vector'
import { useVectorStore } from '@/stores/vector'

const v = useVectorStore()
const confirmDrop = ref(false)
function askDrop() { confirmDrop.value = true; void v.loadDocs() }
const dropBlocked = computed(() => deleteBlockReason(v.docs, v.docsError))
onMounted(() => { if (!v.docsLoaded) void v.loadDocs() })
const TARGETS = [{ value: 'DOC_CHUNKS', label: 'DOC_CHUNKS' }, { value: 'DOCUMENTS', label: 'DOCUMENTS' }]
const tone = (s: string) => (s === 'created' ? 'positive' : s === 'existing' ? 'info' : s === 'dropped' ? 'negative' : 'default')
const KINDS = [{ k: 'def', label: '컬럼 정의', hint: 'USER_TAB_COLUMNS' }, { k: 'data', label: '데이터 조회', hint: '앞 50건 · VECTOR 컬럼은 타입만' }, { k: 'idx', label: '인덱스 조회', hint: 'USER_INDEXES' }] as const
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="테이블 생성 · 초기화" subtitle="documents · doc_chunks" :icon="Table2">
      <div class="flex flex-wrap gap-2">
        <Button :busy="v.tableBusy === 'create'" :disabled="v.tableBusy !== '' && v.tableBusy !== 'create'" @click="v.manageTables('create')">테이블 연결 / 생성</Button>
        <Button variant="danger" :busy="v.tableBusy === 'drop'" :disabled="v.tableBusy !== '' && v.tableBusy !== 'drop'" @click="askDrop">전체 삭제 (초기화)</Button>
      </div>
      <div v-if="v.tableAction" class="mt-4 flex flex-col gap-3">
        <ErrorBox :message="v.tableAction.error" mono />
        <div v-if="v.tableAction.tables?.length" class="flex flex-wrap gap-1.5">
          <span v-for="t in v.tableAction.tables" :key="t.table" class="inline-flex items-center gap-1.5 text-xs"><Badge :tone="tone(t.status)">{{ t.table }} · {{ t.status }}</Badge><span v-if="t.message" style="color: var(--text-muted);">{{ t.message }}</span></span>
        </div>
        <SqlBlock v-if="v.tableAction.sql_executed" :code="v.tableAction.sql_executed" label="실행된 SQL" line-numbers max-height="420px" />
      </div>
    </Card>

    <Card title="테이블 조회" subtitle="정의 · 데이터 · 인덱스 — 카탈로그 뷰" :icon="ListTree">
      <template #actions><Segmented :model-value="v.inspectTarget" :options="TARGETS" size="sm" @update:model-value="(t: string) => (v.inspectTarget = t as 'DOC_CHUNKS' | 'DOCUMENTS')" /></template>
      <div class="flex flex-wrap gap-2">
        <Button v-for="k in KINDS" :key="k.k" variant="secondary" size="sm" :title="k.hint" :busy="v.inspectBusy === k.k" :disabled="v.inspectBusy !== '' && v.inspectBusy !== k.k" @click="v.runInspect(k.k)">{{ k.label }}</Button>
      </div>
      <div v-for="k in KINDS" :key="'r' + k.k" class="mt-4 flex flex-col gap-2">
        <template v-if="v.inspect[k.k]">
          <div class="text-xs font-semibold" style="color: var(--text-secondary);">{{ k.label }} — {{ v.inspectTarget }}</div>
          <SqlBlock :code="v.inspect[k.k]!.sql" label="SQL" max-height="180px" />
          <ResultTable :rows="v.inspect[k.k]!" dense max-height="360px" />
        </template>
      </div>
    </Card>

    <!-- P4: 인덱스 하나가 실제로는 테이블 여러 개 — 무엇이 들어 있나 -->
    <Card title="Hybrid Vector Index 안 들여다보기" subtitle="내부 테이블 · 토큰($I) · 조각($VR)" :icon="Layers">
      <template #actions><Button size="sm" :busy="v.hviInternalsBusy" @click="v.loadHviInternals()">{{ v.hviInternals ? '새로고침' : '들여다보기' }}</Button></template>
      <p v-if="!v.hviInternals" class="text-sm m-0" style="color: var(--text-muted);">내부 테이블 · 상위 토큰 15건 · 조각 표본 5건</p>
      <ErrorBox v-else-if="v.hviInternals.error" :message="v.hviInternals.error" mono />
      <p v-else-if="!v.hviInternals.exists" class="text-sm m-0" style="color: var(--text-muted);">Hybrid Vector Index 없음 — 「환경」에서 생성</p>
      <div v-else class="grid grid-cols-1 xl:grid-cols-3 gap-4 items-start">
        <div>
          <div class="text-xs font-semibold mb-1.5" style="color: var(--text-secondary);">내부 테이블 {{ v.hviInternals.tables?.length }}건</div>
          <div class="rounded-md overflow-hidden" style="border: 1px solid var(--border-default);">
            <div v-for="t in v.hviInternals.tables" :key="t.name" class="row px-2.5 py-1.5" style="background: var(--bg-elevated);">
              <div class="flex items-baseline gap-2"><span class="font-mono text-xs truncate" style="color: var(--text-primary);" :title="t.name">{{ t.name.replace('VECTOR$DR$DOC_CHUNKS_HVI$VI$', 'VECTOR$…$').replace('DR$DOC_CHUNKS_HVI', 'DR$…') }}</span><span class="ml-auto text-xs tabular-nums shrink-0" style="color: var(--text-secondary);">{{ t.rows == null ? '—' : fmtNum(t.rows) }}건</span></div>
              <div class="text-[11px]" style="color: var(--text-muted);">{{ t.role }}</div>
            </div>
          </div>
        </div>
        <div>
          <div class="text-xs font-semibold mb-1.5" style="color: var(--text-secondary);">상위 토큰 15 — 전체 {{ fmtNum(v.hviInternals.token_total ?? 0) }}건</div>
          <div class="flex flex-wrap gap-1.5">
            <span v-for="tk in v.hviInternals.tokens" :key="tk.text" class="inline-flex items-baseline gap-1 rounded-md px-2 py-1 text-xs" style="background: var(--bg-elevated); border: 1px solid var(--border-default);"><span class="font-mono" style="color: var(--text-primary);">{{ tk.text }}</span><span class="tabular-nums" style="color: var(--text-muted);">{{ tk.count }}</span></span>
          </div>
          <p class="text-[11px] mt-2 m-0" style="color: var(--text-secondary); line-height: 1.5;">토큰은 공백 단위(조사 포함) — 키워드 검색은 앞부분 일치(<span class="font-mono">카드%</span>)</p>
        </div>
        <div>
          <div class="text-xs font-semibold mb-1.5" style="color: var(--text-secondary);">조각 표본 5($VR)</div>
          <div class="flex flex-col gap-1.5">
            <div v-for="p in v.hviInternals.pieces" :key="p.chunk_id" class="rounded-md px-2.5 py-1.5 text-xs" style="background: var(--bg-elevated); border: 1px solid var(--border-default);">
              <div class="flex items-center gap-1.5 mb-0.5"><Badge tone="code">#{{ p.chunk_id }}</Badge><span style="color: var(--text-muted);">{{ p.length }}자 · {{ p.dims }}차원</span></div>
              <div class="line-clamp-2" style="color: var(--text-primary);">{{ p.text }}</div>
            </div>
          </div>
        </div>
      </div>
      <template v-if="v.hviInternals?.exists && v.hviInternals.sql">
        <p class="text-xs mt-3 mb-2" style="color: var(--text-secondary); line-height: 1.5;"><span class="font-mono">CONTAINS</span>는 $I, 벡터 검색은 $VR · <span class="font-mono">DBMS_HYBRID_VECTOR.SEARCH</span>가 DB 안에서 융합</p>
        <details class="text-xs"><summary class="cursor-pointer" style="color: var(--text-muted);">조회 SQL 3건</summary>
          <div class="mt-2 flex flex-col gap-2"><SqlBlock :code="v.hviInternals.sql.tables" label="내부 테이블" max-height="100px" /><SqlBlock :code="v.hviInternals.sql.tokens" label="상위 토큰 ($I)" max-height="100px" /><SqlBlock :code="v.hviInternals.sql.pieces" label="조각 표본 ($VR)" max-height="100px" /></div>
        </details>
      </template>
    </Card>

    <Card title="실행계획 비교 — 술어 유무" subtitle="같은 벡터 검색의 EXPLAIN PLAN 2건: WHERE embedding IS NOT NULL 유무">
      <template #actions><Button size="sm" :busy="v.planBusy" @click="v.loadPlan()">실행계획 조회</Button></template>
      <div v-if="v.plan" class="flex flex-col gap-2">
        <ErrorBox :message="v.plan.error" mono />
        <CompareView v-if="v.plan.before && v.plan.after"
          :left="{ title: '술어 있음 · WHERE embedding IS NOT NULL + FETCH FIRST', badge: v.plan.before.access || '—' }"
          :right="{ title: '술어 없음 · FETCH APPROX FIRST', badge: v.plan.after.access || '—' }">
          <template #left>
            <SqlBlock :code="v.plan.before.target_sql" label="EXPLAIN PLAN FOR" max-height="200px" />
            <SqlBlock class="mt-2" :code="v.plan.before.plan_text" lang="text" label="실행 계획" max-height="360px" />
            <p class="text-xs mt-2 mb-0 px-2.5 py-1.5 rounded" style="background: var(--bg-surface); color: var(--text-secondary);">{{ planNote(v.plan.before) }}</p>
          </template>
          <template #right>
            <SqlBlock :code="v.plan.after.target_sql" label="EXPLAIN PLAN FOR" max-height="200px" />
            <SqlBlock class="mt-2" :code="v.plan.after.plan_text" lang="text" label="실행 계획" max-height="360px" />
            <p class="text-xs mt-2 mb-0 px-2.5 py-1.5 rounded" :style="{ background: v.plan.after.uses_index ? 'var(--accent-positive-soft)' : 'var(--accent-negative-soft)', color: 'var(--text-secondary)' }">
              {{ planNote(v.plan.after) }}{{ v.plan.after.uses_index ? '' : ' — 「인덱스 조회」에서 인덱스 상태 확인' }}
            </p>
          </template>
        </CompareView>
        <template v-else-if="v.plan.plan_text">
          <SqlBlock :code="v.plan.target_sql" label="EXPLAIN PLAN FOR" max-height="220px" />
          <SqlBlock :code="v.plan.plan_text" lang="text" label="실행 계획 (DBMS_XPLAN)" max-height="480px" />
        </template>
      </div>
      <p v-else class="text-sm m-0" style="color: var(--text-muted);">EXPLAIN PLAN — 술어 있음 · 없음</p>
    </Card>

    <!-- 관리: 임베딩 소스·ONNX 모델 적재 — 가끔 손대는 것이라 「내부」 맨 아래 -->
    <VectorEmbedding />

    <VectorDeleteModal :open="confirmDrop" title="Vector Store 초기화" confirm-label="전체 삭제" :blocked="!!dropBlocked" :busy="v.tableBusy === 'drop'" @confirm="confirmDrop = false; v.manageTables('drop')" @cancel="confirmDrop = false">
      documents · doc_chunks 테이블과 모든 청크 · 임베딩 삭제(복구 불가) — 문서 {{ v.docs.length }}건
      <VectorLinked :docs="v.docs" :error="v.docsError" />
    </VectorDeleteModal>
  </div>
</template>

<style scoped>
.row + .row { border-top: 1px solid var(--border-default); }
</style>
