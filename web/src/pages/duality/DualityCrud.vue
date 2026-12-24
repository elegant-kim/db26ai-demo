<script setup lang="ts">
import { computed, ref } from 'vue'
import { FileJson, Search, ListOrdered, Save, FilePlus2, Trash2 } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import { useDualityStore } from '@/stores/duality'
import { ORDER_VIEW, QUICK_EDITS } from '@/lib/duality'
import type { Rows } from '@/lib/normalize'

const d = useDualityStore()
const confirmDelete = ref(false)
const isOrder = computed(() => d.crudView === ORDER_VIEW)
const etag = computed(() => (d.doc as { _metadata?: { etag?: string } } | null)?._metadata?.etag ?? null)
const docKey = computed(() => String((d.doc as { _id?: number } | null)?._id ?? ''))

const KIND = { updated: '수정', inserted: '추가', deleted: '삭제' } as const
const changeRows = computed<Rows | null>(() => {
  const changes = d.writeResult?.changes
  if (!changes) return null
  return {
    columns: ['테이블', 'PK', '컬럼', '전', '후', '종류'],
    rows: changes.map((c) => ({
      '테이블': c.table, 'PK': String(c.pk), '컬럼': c.column ?? '행 전체',
      '전': c.before == null ? null : String(c.before), '후': c.after == null ? null : String(c.after), '종류': KIND[c.kind],
    })),
  }
})
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="JSON 문서 CRUD" subtitle="문서 쓰기가 관계형 테이블의 행에 반영 — _metadata.etag 로 충돌 검사" :icon="FileJson">
      <div class="flex flex-wrap items-center gap-2">
        <div class="w-[240px]"><SearchableSelect v-model="d.crudView" :options="d.viewOptions" placeholder="뷰 선택" :searchable="false" /></div>
        <input v-model="d.docId" placeholder="문서 ID (_id)" aria-label="문서 ID" class="w-36 rounded-md px-2.5 py-1.5 text-sm" style="background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);" @keydown.enter="d.docId.trim() && d.fetchDoc()" />
        <Button :busy="d.crudBusy === 'doc'" :disabled="!d.hasViews || !d.docId.trim()" @click="d.fetchDoc()"><Search :size="14" :stroke-width="2" /> 조회</Button>
        <Button variant="secondary" :busy="d.crudBusy === 'docs'" :disabled="!d.hasViews" @click="d.listDocs()"><ListOrdered :size="14" :stroke-width="2" /> 문서 목록</Button>
        <Button v-if="isOrder" variant="secondary" :disabled="!d.hasViews" @click="d.newDoc()"><FilePlus2 :size="14" :stroke-width="2" /> 새 문서</Button>
      </div>
      <p v-if="!isOrder && d.hasViews" class="text-xs mt-2 mb-0" style="color: var(--accent-warm);">SH 원본 테이블 — 저장하면 데이터가 바뀝니다(UPDATE만)</p>
      <ErrorBox :message="d.docError" mono class="mt-3" />
      <EmptyState v-if="d.viewsLoaded && !d.hasViews" class="mt-3" :icon="FileJson" title="Duality View 생성" desc="「뷰 관리」에서 생성" compact />

      <div v-if="d.docList.length" class="mt-4">
        <div class="text-xs font-medium mb-1.5" style="color: var(--text-muted);">문서 목록 (앞 10건)</div>
        <div class="rounded-md overflow-hidden" style="border: 1px solid var(--border-default);">
          <button v-for="item in d.docList" :key="item.id" type="button" class="doc-row w-full flex items-center gap-3 px-3 py-2 text-left text-sm"
            :style="{ background: item.id === d.docId ? 'var(--accent-primary-soft)' : 'var(--bg-elevated)' }" @click="d.fetchDoc(item.id)">
            <span class="font-mono text-xs w-16 shrink-0" style="color: var(--text-secondary);">{{ item.id }}</span>
            <span class="flex-1 truncate" style="color: var(--text-primary);">{{ item.summary }}</span>
            <span class="text-xs" style="color: var(--accent-primary);">조회</span>
          </button>
        </div>
      </div>
    </Card>

    <Card v-if="d.doc" :title="d.isNew ? '새 문서' : 'JSON 문서 편집'" :subtitle="`${d.crudView} · _id ${docKey}`">
      <template #actions>
        <Badge v-if="etag && !d.isNew" tone="code">ETag {{ etag }}</Badge>
        <Button v-if="isOrder && !d.isNew" variant="danger" :busy="d.crudBusy === 'delete'" :disabled="d.crudBusy !== ''" @click="confirmDelete = true"><Trash2 :size="14" :stroke-width="2" /> 문서 삭제</Button>
        <Button :busy="d.crudBusy === 'write'" :disabled="d.crudBusy !== ''" @click="d.saveDoc()"><Save :size="14" :stroke-width="2" /> {{ d.isNew ? '추가 (INSERT)' : '저장 (UPDATE)' }}</Button>
      </template>
      <div v-if="isOrder && !d.isNew" class="flex flex-wrap gap-2 mb-2">
        <Button v-for="q in QUICK_EDITS" :key="q.id" size="sm" variant="secondary" :disabled="d.crudBusy !== ''" @click="d.applyQuickEdit(q.id)">{{ q.label }}</Button>
      </div>
      <textarea v-model="d.docText" spellcheck="false" aria-label="JSON 문서" class="w-full rounded-md p-3 font-mono text-xs leading-relaxed resize-y" style="min-height: 320px; background: var(--code-bg); color: var(--code-text); border: 1px solid var(--border-default);"></textarea>
      <div v-if="d.docSql && !d.writeResult" class="mt-3"><SqlBlock :code="d.docSql" label="조회 SQL" max-height="140px" /></div>
    </Card>

    <Card v-if="d.writeResult" title="리턴 결과">
      <ErrorBox :message="d.writeResult.error" mono />
      <div v-if="d.writeResult.success" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-positive-soft); border-left: 3px solid var(--accent-positive); color: var(--text-primary);">
        {{ d.writeResult.message }}
        <span v-if="d.writeResult.new_etag" class="ml-2 font-mono text-xs" style="color: var(--text-secondary);">새 ETag {{ d.writeResult.new_etag }}</span>
      </div>
      <div v-if="changeRows" class="mt-3"><ResultTable :rows="changeRows" dense hide-footer empty-text="바뀐 행이 없습니다." /></div>
      <div v-if="d.writeResult.sql_executed" class="mt-3"><SqlBlock :code="d.writeResult.sql_executed" label="실행 SQL" max-height="140px" /></div>
    </Card>

    <ConfirmModal :open="confirmDelete" title="문서를 삭제할까요?" danger confirm-label="삭제" :busy="d.crudBusy === 'delete'"
      @confirm="confirmDelete = false; d.removeDoc()" @cancel="confirmDelete = false">
      _id {{ docKey }} 주문과 명세 행이 삭제됩니다.
    </ConfirmModal>
  </div>
</template>

<style scoped>
.doc-row + .doc-row { border-top: 1px solid var(--border-default); }
.doc-row:hover { background: var(--bg-surface) !important; }
</style>
