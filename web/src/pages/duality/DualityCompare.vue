<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { GitCompareArrows } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import CompareView from '@/components/demo/CompareView.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import Segmented from '@/components/demo/Segmented.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import { useRunParam } from '@/composables/useRunParam'
import { useDualityStore } from '@/stores/duality'
import { ORDER_VIEW, type OrderDoc } from '@/lib/duality'

const d = useDualityStore()
const route = useRoute()
const mode = ref<'json' | 'app'>('json')
useRunParam('/duality', () => { void d.loadViews().then(() => { if (d.hasViews && !d.compareResult) void d.compare() }) }, () => route.query.sub === 'compare')

const r = computed(() => d.compareResult)
// 결과가 어느 뷰의 것인지는 문서 모양으로 — 고른 뷰를 바꿔도 지난 결과는 남는다
const shownView = computed(() => {
  const first = r.value?.jsonDocs?.[0]
  if (!first) return d.compareView
  return 'items' in first ? ORDER_VIEW : 'firstName' in first ? 'JDV_CUSTOMER_DV' : 'JDV_PRODUCT_DV'
})
const orders = computed(() => (shownView.value === ORDER_VIEW ? (r.value?.jsonDocs ?? []) as unknown as OrderDoc[] : []))
/** 같은 건을 보고 있는가 — 관계형의 PK(중복 제거)와 문서 _id 의 순서, 주문이면 명세 건수까지 */
const equal = computed(() => {
  const x = r.value; if (!x || x.relational.error || x.jsonError || !x.jsonDocs) return null
  const pk = x.relational.columns[0]
  const a = [...new Set(x.relational.rows.map((row) => String(row[pk])))]
  const b = x.jsonDocs.map((doc) => String(doc._id))
  const same = a.length === b.length && a.every((v, i) => v === b[i])
  if (shownView.value !== ORDER_VIEW) return same
  const lines = x.relational.rows.filter((row) => row.LINE_NO != null).length
  return same && lines === orders.value.reduce((n, o) => n + (o.items?.length ?? 0), 0)
})
const summary = computed(() => {
  const x = r.value
  if (!x || x.relational.error || x.jsonError) return ''
  return `관계형 ${fmtNum(x.relational.rows.length)}건 · 테이블 ${x.relationalTables}개${x.relationalTables > 1 ? ' JOIN' : ''} ↔ 문서 ${fmtNum(x.jsonDocs?.length ?? 0)}건`
})
const equalText = computed(() => r.value ? `${summary.value} — 같은 ${shownView.value === ORDER_VIEW ? '주문' : '건'} · 소요 시간 관계형 ${fmtMs(r.value.relational.elapsedMs)} / JSON ${fmtMs(r.value.jsonElapsed)}` : '')
const MODES = [{ value: 'json', label: 'JSON 문서', hint: '_metadata.etag 포함' }, { value: 'app', label: '앱 화면', hint: 'JSON 문서를 카드로' }]
const jsonPretty = computed(() => r.value?.jsonDocs ? JSON.stringify(r.value.jsonDocs, null, 2) : '')
const flat = computed(() => (r.value?.jsonDocs ?? []) as Record<string, string | number | null>[])
const total = (o: OrderDoc) => (o.items ?? []).reduce((n, i) => n + (i.quantity ?? 0) * (i.unitPrice ?? 0), 0)
const sortedItems = (o: OrderDoc) => [...(o.items ?? [])].sort((a, b) => a.lineNo - b.lineNo)
</script>

<template>
  <Card title="관계형 vs JSON 비교" subtitle="관계형 SQL과 Duality View 문서를 같은 PK 순서로 조회" :icon="GitCompareArrows">
    <div class="flex flex-wrap items-center gap-2 mb-4">
      <div class="w-[260px]"><SearchableSelect v-model="d.compareView" :options="d.viewOptions" placeholder="뷰 선택" :searchable="false" /></div>
      <label class="flex items-center gap-1.5 text-sm" style="color: var(--text-secondary);">건수
        <input v-model="d.compareLimit" type="number" min="1" max="50" class="w-16 rounded-md px-2 py-1.5 text-sm" style="background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);" />
      </label>
      <Button :busy="d.compareBusy" :disabled="!d.hasViews" @click="d.compare()">비교 실행</Button>
    </div>

    <ErrorBox :message="d.compareError" mono class="mb-4" />
    <EmptyState v-if="d.viewsLoaded && !d.hasViews" :icon="GitCompareArrows" title="Duality View 생성" desc="「뷰 관리」에서 생성" compact />
    <LoadingBlock v-else-if="d.compareBusy && !r" compact label="두 방식으로 조회 중…" />
    <EmptyState v-else-if="!r" :icon="GitCompareArrows" title="[비교 실행]" desc="관계형 SQL 1건 · Duality View 조회 1건" compact />

    <CompareView v-else
      :left="{ title: '관계형 SQL', elapsedMs: r.relational.elapsedMs, error: r.relational.error, rowCount: r.relational.rows.length }"
      :right="{ title: 'JSON Duality View', elapsedMs: r.jsonElapsed, error: r.jsonError, rowCount: r.jsonDocs?.length ?? 0, badge: '26ai' }"
      :equal="equal" :equal-text="equalText" different-text="두 쪽의 건이 다릅니다.">
      <template #left>
        <SqlBlock :code="r.relational.sql" label="SQL" max-height="220px" />
        <div class="mt-2"><ResultTable :rows="r.relational" dense max-height="480px" /></div>
      </template>
      <template #right>
        <ErrorBox :message="r.jsonError" mono />
        <SqlBlock :code="r.jsonSql" label="SQL" max-height="220px" badge="DUALITY" />
        <div class="mt-2">
          <Segmented :model-value="mode" :options="MODES" size="sm" @update:model-value="(v: string) => (mode = v as 'json' | 'app')" />
        </div>
        <div v-if="mode === 'json'" class="mt-2"><SqlBlock :code="jsonPretty" lang="json" label="JSON 문서" max-height="480px" /></div>
        <div v-else-if="shownView === ORDER_VIEW" class="mt-2 grid grid-cols-1 xl:grid-cols-2 gap-2">
          <div v-for="o in orders" :key="o._id" class="rounded-md px-3 py-2.5" style="background: var(--bg-surface); border: 1px solid var(--border-default);">
            <div class="flex items-center justify-between gap-2">
              <span class="text-sm font-semibold" style="color: var(--text-primary);">주문 #{{ o._id }}</span>
              <span class="text-xs" style="color: var(--text-muted);">{{ String(o.orderDate ?? '').slice(0, 10) }} · {{ o.status }}</span>
            </div>
            <div class="text-xs mb-1.5" style="color: var(--text-secondary);">{{ o.customer?.firstName }} {{ o.customer?.lastName }} · {{ o.customer?.city }}</div>
            <div v-for="i in sortedItems(o)" :key="i.itemId" class="flex items-center justify-between gap-2 text-xs" style="color: var(--text-primary);">
              <span class="truncate">{{ i.product?.name }}</span>
              <span class="shrink-0 tabular-nums" style="color: var(--text-secondary);">{{ fmtNum(i.quantity) }} × {{ fmtNum(i.unitPrice) }}</span>
            </div>
            <div class="text-xs font-medium text-right mt-1.5" style="color: var(--accent-primary);">합계 {{ fmtNum(total(o), 2) }}</div>
          </div>
        </div>
        <div v-else class="mt-2 grid grid-cols-1 xl:grid-cols-2 gap-2">
          <div v-for="doc in flat" :key="String(doc._id)" class="rounded-md px-3 py-2.5 min-w-0" style="background: var(--bg-surface); border: 1px solid var(--border-default);">
            <div class="text-sm font-semibold truncate" style="color: var(--text-primary);">{{ shownView === 'JDV_CUSTOMER_DV' ? `${doc.firstName} ${doc.lastName}` : doc.prodName }}</div>
            <div class="text-xs truncate" style="color: var(--text-secondary);">{{ shownView === 'JDV_CUSTOMER_DV' ? [doc.city, doc.incomeLevel].filter(Boolean).join(' · ') : doc.prodCategory }}</div>
            <div class="text-xs font-medium" style="color: var(--accent-primary);">{{ shownView === 'JDV_CUSTOMER_DV' ? `Credit ${fmtNum(Number(doc.creditLimit))}` : `$ ${fmtNum(Number(doc.prodListPrice))}` }}</div>
          </div>
        </div>
      </template>
    </CompareView>
  </Card>
</template>
