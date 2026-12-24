<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Layers, CheckCircle2, Network } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Segmented from '@/components/demo/Segmented.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import { useDualityStore } from '@/stores/duality'
import type { StructTable } from '@/lib/duality'
import type { Rows } from '@/lib/normalize'

const d = useDualityStore()
const confirmDrop = ref(false)
const confirmReseed = ref(false)

watch(() => [d.structView, d.viewsLoaded] as const, () => { if (d.viewsLoaded && d.structure?.view_name !== d.structView) void d.loadStructure() }, { immediate: true })

const tree = computed(() => {
  const tables = d.structure?.tables ?? []
  const out: { table: StructTable; depth: number }[] = []
  const walk = (parent: number | null, depth: number) => {
    for (const t of tables.filter((x) => x.parent_table_number === parent)) {
      out.push({ table: t, depth })
      walk(t.table_number, depth + 1)
    }
  }
  walk(null, 0)
  return out
})
const allows = (t: StructTable) => [t.allow_insert && 'INSERT', t.allow_update && 'UPDATE', t.allow_delete && 'DELETE'].filter(Boolean) as string[]

const columnRows = computed<Rows>(() => ({
  columns: ['테이블', '컬럼', '타입', 'JSON 키', 'PK', '갱신', 'ETag 계산'],
  rows: (d.structure?.columns ?? []).map((c) => ({
    '테이블': c.table_name, '컬럼': c.column_name, '타입': c.data_type, 'JSON 키': c.json_key_name ?? '(조인 키)',
    'PK': c.primary_key ? 'PK' : '', '갱신': c.read_only || !c.allow_update ? '불가' : '가능', 'ETag 계산': c.etag ? '포함' : '제외',
  })),
}))
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="뷰 생성 · 삭제 · 목록" subtitle="ORDERS_DV(4테이블) · CUSTOMERS_DV · PRODUCTS_DV(1테이블) — 주문 · 명세는 SH 의 SALES 에서 생성" :icon="Layers">
      <template #actions>
        <span v-if="d.viewsLoaded" class="text-xs" style="color: var(--text-muted);">현재 {{ d.views.length }}개</span>
        <Badge v-for="v in d.views" :key="v.name" tone="positive">{{ v.name }}</Badge>
      </template>
      <div class="flex flex-wrap gap-2">
        <Button :busy="d.manageBusy === 'create-views'" :disabled="d.manageBusy !== ''" @click="d.manage('create-views')">Duality View 생성</Button>
        <Button variant="danger" :busy="d.manageBusy === 'drop-views'" :disabled="d.manageBusy !== ''" @click="confirmDrop = true">Duality View 삭제</Button>
        <Button variant="secondary" :busy="d.manageBusy === 'reseed'" :disabled="d.manageBusy !== '' || !d.hasViews" @click="confirmReseed = true">주문 데이터 초기화</Button>
        <Button variant="secondary" :busy="d.manageBusy === 'views'" :disabled="d.manageBusy !== ''" @click="d.manage('views')">목록 조회</Button>
      </div>
      <ErrorBox :message="d.manageError" mono class="mt-3" />
      <div v-if="d.manageResult" class="mt-4 flex flex-col gap-3">
        <div v-if="d.manageResult.message" class="flex items-center gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-positive-soft); border-left: 3px solid var(--accent-positive); color: var(--text-primary);">
          <CheckCircle2 :size="16" :stroke-width="1.75" style="color: var(--accent-positive);" />{{ d.manageResult.message }}
        </div>
        <SqlBlock v-if="d.manageResult.sql_executed" :code="d.manageResult.sql_executed" label="실행 SQL" line-numbers max-height="320px" />
      </div>
    </Card>

    <Card title="뷰 구조" subtitle="USER_JSON_DUALITY_VIEW_TABS · _LINKS · _TAB_COLS · DBMS_JSON_SCHEMA.DESCRIBE" :icon="Network">
      <template #actions>
        <Segmented v-if="d.hasViews" :model-value="d.structView" :options="d.views.map((v) => ({ value: v.name, label: v.name }))" size="sm" @update:model-value="(v: string) => (d.structView = v)" />
      </template>
      <ErrorBox :message="d.structError" mono class="mb-3" />
      <EmptyState v-if="d.viewsLoaded && !d.hasViews" :icon="Network" title="[Duality View 생성]" desc="데모 테이블 2개 · 뷰 3개 생성" compact />
      <LoadingBlock v-else-if="d.structBusy && !d.structure" compact label="딕셔너리 조회 중…" />
      <div v-else-if="d.structure" class="flex flex-col gap-4">
        <div>
          <div class="text-xs font-medium mb-1.5" style="color: var(--text-muted);">테이블</div>
          <div class="flex flex-col gap-1">
            <div v-for="node in tree" :key="node.table.table_number" class="flex flex-wrap items-center gap-1.5 rounded-md px-3 py-2 text-sm"
              :style="{ marginLeft: `${node.depth * 24}px`, background: 'var(--bg-surface)', border: '1px solid var(--border-default)' }">
              <span class="font-mono font-semibold" style="color: var(--text-primary);">{{ node.table.table_name }}</span>
              <Badge v-if="node.table.root_table" tone="primary">루트</Badge>
              <Badge v-else tone="info">{{ node.table.relationship }}</Badge>
              <Badge v-for="a in allows(node.table)" :key="a" tone="positive">{{ a }}</Badge>
              <Badge v-if="!allows(node.table).length" tone="warm">읽기 전용</Badge>
            </div>
          </div>
        </div>
        <div v-if="d.structure.links.length">
          <div class="text-xs font-medium mb-1.5" style="color: var(--text-muted);">링크</div>
          <div v-for="l in d.structure.links" :key="l.parent_table_name + l.child_table_name" class="font-mono text-xs py-0.5" style="color: var(--text-secondary);">
            {{ l.parent_table_name }}.{{ l.from_column }} → {{ l.child_table_name }}.{{ l.to_column }} · {{ l.join_type }}<template v-if="l.key_name"> · JSON 키 "{{ l.key_name }}"</template>
          </div>
        </div>
        <div>
          <div class="text-xs font-medium mb-1.5" style="color: var(--text-muted);">JSON 키 ↔ 컬럼</div>
          <ResultTable :rows="columnRows" dense max-height="320px" />
        </div>
        <SqlBlock :code="d.structure.ddl" label="생성 DDL" max-height="320px" />
        <details>
          <summary class="text-sm cursor-pointer" style="color: var(--text-secondary);">JSON 스키마 · 조회 SQL</summary>
          <div class="mt-2 flex flex-col gap-2">
            <ErrorBox :message="d.structure.json_schema_error" mono />
            <SqlBlock v-if="d.structure.json_schema" :code="d.structure.json_schema" lang="json" label="JSON 스키마" max-height="320px" />
            <SqlBlock :code="d.structure.sql_executed" label="조회 SQL" max-height="240px" />
          </div>
        </details>
      </div>
    </Card>

    <ConfirmModal :open="confirmDrop" title="Duality View 를 삭제할까요?" danger confirm-label="삭제" :busy="d.manageBusy === 'drop-views'"
      @confirm="confirmDrop = false; d.manage('drop-views')" @cancel="confirmDrop = false">
      뷰 3개와 데모 테이블 DEMO_DV_ORDERS · DEMO_DV_ORDER_ITEMS 가 삭제됩니다. CUSTOMERS · PRODUCTS 는 그대로입니다.
    </ConfirmModal>
    <ConfirmModal :open="confirmReseed" title="주문 데이터를 초기화할까요?" danger confirm-label="초기화" :busy="d.manageBusy === 'reseed'"
      @confirm="confirmReseed = false; d.manage('reseed')" @cancel="confirmReseed = false">
      DEMO_DV_ORDERS · DEMO_DV_ORDER_ITEMS 의 행을 모두 삭제하고 SH 의 SALES 에서 다시 넣습니다. 수정 · 추가한 주문은 사라집니다.
    </ConfirmModal>
  </div>
</template>
