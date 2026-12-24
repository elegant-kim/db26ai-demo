<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { UploadCloud, FileText, Trash2, ChevronRight, ChevronDown } from 'lucide-vue-next'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import PipelineProgress from '@/components/demo/PipelineProgress.vue'
import Segmented from '@/components/demo/Segmented.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import VectorLinked from './VectorLinked.vue'
import VectorDeleteModal from './VectorDeleteModal.vue'
import { fmtMs, fmtNum, fmtDateTime } from '@/lib/format'
import { useVectorStore } from '@/stores/vector'
import { deleteBlockReason, type Chunker } from '@/lib/vector'

const v = useVectorStore()
const input = ref<HTMLInputElement | null>(null)
const over = ref(false)
const pendingDelete = ref<number | null>(null)
const target = computed(() => v.docs.find((d) => d.doc_id === pendingDelete.value) ?? null)
// 확인 창을 열 때 목록을 다시 읽어 「연결된 것」 을 최신으로
function askDelete(id: number) { pendingDelete.value = id; v.deleteError = null; void v.loadDocs() }
const blocked = computed(() => deleteBlockReason(target.value ? [target.value] : [], v.docsError))
function confirmDelete() { const id = pendingDelete.value; pendingDelete.value = null; if (id !== null) void v.removeDoc(id) }
onMounted(() => { void v.loadDocs(); void v.loadConfig() })
function pick(files: FileList | null) { const f = files?.[0]; if (f) void v.upload(f) }
const steps = computed(() => v.pipeline.map((p) => ({ label: p.label, detail: p.detail, time: p.duration_ms ? fmtMs(p.duration_ms) : undefined })))
const current = computed(() => (v.uploading ? v.currentStep : v.pipeline.length + 1))
// 진행 숫자는 임베딩이 실제로 된 것 — 실패한 배치는 따로 적는다(예전에는 실패해도 숫자가 올라갔다)
const barLabel = computed(() => {
  const p = v.progress; if (!p) return undefined
  return `${p.embedded ?? p.current}/${p.total} (${p.percent}%)` + (p.failed ? ` · 실패 ${p.failed}` : '')
})
const chunkerOptions = [
  { value: 'python', label: '앱이 자른다', hint: '앱(Python) 청킹 — 기본' },
  { value: 'db', label: 'DB 가 자른다', hint: 'DB 청킹 — DBMS_VECTOR_CHAIN.UTL_TO_CHUNKS' },
  { value: 'clause', label: '조항 단위', hint: '규정 문서용 — 항 단위' },
]
const CHUNKER_NOTE: Record<Chunker, string> = {
  python: '쪽마다 500자 · 겹침 50자, 문장 · 줄 경계에서',
  db: 'DBMS_VECTOR_CHAIN.UTL_TO_CHUNKS — 문자 500 · 겹침 50, 쪽마다 한 번',
  clause: '규정 문서 — 조의 항마다 하나, 첫 줄에 문서 이름 · 조 번호 · 제목. 조항 번호가 없으면 500자',
}
// 단계별 실행 내역 — 서버가 단계마다 실행한 SQL 과 결과 표본을 보낸다. 기본은 접힘
const openStep = ref<Record<number, boolean>>({})
const toggleStep = (n: number) => { openStep.value[n] = !openStep.value[n] }
const stepsWithSql = computed(() => v.pipeline.filter((p) => p.status === 'done' && (p.sql || p.sample)))
const tone = (s: string) => (s === 'indexed' ? 'positive' : s === 'processing' ? 'info' : s === 'error' ? 'negative' : 'default')
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="PDF 업로드" subtitle="문서 등록 → 텍스트 추출(pdfplumber) → 청크 분할 → 임베딩(DB 안 VECTOR_EMBEDDING) → 인덱싱" :icon="UploadCloud">
      <div v-if="v.dimensionWarning" class="mb-3 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">⚠ {{ v.dimensionWarning }}</div>
      <div class="flex flex-wrap items-center gap-2 mb-3 text-xs" style="color: var(--text-secondary);">
        <span class="font-medium">청킹</span>
        <Segmented :model-value="v.chunker" :options="chunkerOptions" size="sm" @update:model-value="(c: string) => { if (!v.uploading) v.chunker = c as Chunker }" />
        <span style="color: var(--text-muted);">{{ CHUNKER_NOTE[v.chunker] }}</span>
      </div>
      <div class="drop rounded-lg flex flex-col items-center justify-center gap-1.5 px-4 py-7 cursor-pointer text-center" :class="{ over, busy: v.uploading }"
        role="button" tabindex="0" :aria-disabled="v.uploading" @keydown.enter.prevent="!v.uploading && input?.click()" @keydown.space.prevent="!v.uploading && input?.click()"
        @click="!v.uploading && input?.click()" @dragover.prevent="over = true" @dragleave="over = false" @drop.prevent="over = false; !v.uploading && pick($event.dataTransfer?.files ?? null)">
        <UploadCloud :size="28" :stroke-width="1.5" style="color: var(--accent-primary);" />
        <div class="text-sm font-medium" style="color: var(--text-primary);">PDF 파일을 놓거나 클릭해서 선택</div>
        <div class="text-xs" style="color: var(--text-muted);">최대 10MB · 임베딩 {{ v.sourceLabel }} · {{ v.model || '—' }}</div>
        <input ref="input" type="file" accept=".pdf" class="hidden" @change="pick(($event.target as HTMLInputElement).files); ($event.target as HTMLInputElement).value = ''" />
      </div>
      <ErrorBox class="mt-3" :message="v.uploadError" />
      <div v-if="v.pipeline.length" class="mt-4 rounded-md p-4" style="background: var(--bg-surface); border: 1px solid var(--border-default);">
        <PipelineProgress :title="v.uploading ? 'PDF 처리 중' : (v.uploadError ? '처리 중단' : '처리 완료')" subtitle="추출: 앱 · 임베딩 · 인덱싱: DB" :steps="steps" :current="current"
          :percent="v.ringPercent" :elapsed-sec="v.uploadElapsedSec" :bar-percent="v.uploading && v.currentStep === 4 && v.progress ? v.progress.percent : null" :bar-label="barLabel" />

        <!-- 단계별 실행 내역 — 어떤 SQL 이 돌았고 무엇이 나왔나 -->
        <div v-if="stepsWithSql.length" class="mt-4 flex flex-col gap-1.5">
          <div class="text-xs font-semibold" style="color: var(--text-secondary);">단계별 실행 내역</div>
          <div v-for="p in stepsWithSql" :key="p.step" class="rounded-md overflow-hidden" style="border: 1px solid var(--border-default);">
            <button type="button" class="w-full flex items-center gap-2 px-3 py-2 text-left text-sm" style="background: var(--bg-elevated);" @click="toggleStep(p.step)">
              <component :is="openStep[p.step] ? ChevronDown : ChevronRight" :size="14" :stroke-width="2" style="color: var(--text-muted);" />
              <span class="font-semibold" style="color: var(--text-primary);">{{ p.step }}. {{ p.label }}</span>
              <span class="text-xs truncate" style="color: var(--text-muted);">{{ p.detail }}</span>
              <Badge v-if="p.duration_ms" tone="code" class="ml-auto">{{ fmtMs(p.duration_ms) }}</Badge>
            </button>
            <div v-if="openStep[p.step]" class="px-3 py-3 flex flex-col gap-3" style="background: var(--bg-surface);">
              <SqlBlock v-if="p.sql" :code="p.sql" :label="p.sql.startsWith('--') ? '이 단계는' : '실행된 SQL'" max-height="180px" />
              <!-- 3단계 표본: 청크가 어떻게 잘렸나 -->
              <template v-if="p.step === 3 && p.sample?.chunks">
                <div class="text-xs" style="color: var(--text-secondary);">{{ p.sample.chunker === 'db' ? `DB 청킹 ${p.sample.db_chunked_pages}/${p.sample.pages}` : p.sample.chunker === 'clause' ? '조항 단위' : `앱 청킹 ${p.sample.pages}쪽` }} · 최대 {{ p.sample.params?.max_chunk_size }}자 · 겹침 {{ p.sample.params?.overlap }}자 · 앞 {{ p.sample.chunks.length }}청크 표본</div>
                <div v-if="p.sample.db_error" class="text-xs px-2.5 py-1.5 rounded" style="background: var(--accent-warm-soft); color: var(--text-primary);">DB 청킹이 실패한 쪽은 앱이 잘랐다 — <span class="font-mono break-all">{{ p.sample.db_error }}</span></div>
                <div v-for="(c, i) in p.sample.chunks" :key="i" class="rounded-md px-3 py-2 text-xs" style="background: var(--bg-elevated); border: 1px solid var(--border-default);">
                  <div class="flex items-center gap-1.5 mb-1"><Badge tone="code">#{{ i + 1 }} · p.{{ c.page_num }}</Badge><span style="color: var(--text-muted);">{{ c.chars }}자</span></div>
                  <div class="whitespace-pre-wrap line-clamp-3" style="color: var(--text-primary);">{{ c.text }}</div>
                </div>
              </template>
              <!-- 4단계 표본: 텍스트가 숫자가 됐다 -->
              <template v-else-if="p.step === 4 && p.sample?.preview">
                <div class="text-xs" style="color: var(--text-secondary);">청크 #{{ p.sample.chunk_id }} (p.{{ p.sample.page_num }}) → <strong style="color: var(--text-primary);">{{ p.sample.dims }}차원</strong> 벡터. 앞 8개:</div>
                <div class="font-mono text-xs px-3 py-2 rounded-md" style="background: var(--bg-elevated); border: 1px solid var(--border-default); color: var(--text-primary);">[{{ p.sample.preview.join(', ') }}, …]</div>
                <div class="text-xs whitespace-pre-wrap line-clamp-2" style="color: var(--text-muted);">"{{ p.sample.text }}…"</div>
                <SqlBlock v-if="p.sample.sample_sql" :code="p.sample.sample_sql" label="표본 조회" max-height="80px" />
              </template>
              <!-- 5단계 표본: 인덱스가 늘었다 -->
              <template v-else-if="p.step === 5 && p.sample">
                <div class="text-xs" style="color: var(--text-secondary);">{{ p.sample.hybrid_index }} 내부 조각 {{ p.sample.pieces_before ?? '—' }} → <strong style="color: var(--text-primary);">{{ p.sample.pieces_after ?? '—' }}</strong> · SYNC {{ fmtMs(p.sample.sync_ms ?? 0) }}</div>
              </template>
            </div>
          </div>
        </div>
        <div v-if="v.uploadResult" class="mt-3 flex flex-wrap items-center gap-1.5 text-xs" style="color: var(--text-secondary);">
          <Badge tone="positive">{{ v.uploadResult.filename }}</Badge>
          <span>{{ v.uploadResult.pages_count ?? '—' }}쪽 · 청크 {{ v.uploadResult.chunks_count }}건 · 임베딩 {{ v.uploadResult.embedded_count ?? v.uploadResult.chunks_count }}건 · 소요 시간 {{ fmtMs(v.uploadResult.total_ms || 0) }}</span>
        </div>
        <div v-if="v.uploadResult?.warning" class="mt-2 px-3 py-2 rounded-md text-xs" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">⚠ {{ v.uploadResult.warning }}</div>
      </div>
    </Card>

    <Card title="업로드된 문서" :subtitle="v.docs.length ? `${v.docs.length}건 · 인덱스 ${v.indexInfo?.embedding_model ?? '—'} (${v.indexInfo?.vector_dimensions ?? '—'}차원) · 임베딩 완료 청크 ${v.indexInfo?.embedded_chunks ?? '—'}/${v.indexInfo?.total_chunks ?? '—'}` : '문서 없음'" :icon="FileText">
      <template #actions><Button variant="ghost" size="sm" @click="v.loadDocs(); v.loadConfig(true)">새로고침</Button></template>
      <ErrorBox :message="v.docsError" title="문서 목록 조회 실패" />
      <ErrorBox class="mb-3" :message="v.deleteError" title="문서 삭제 실패" />
      <EmptyState v-if="!v.docs.length && !v.docsError" :icon="FileText" title="PDF 업로드" desc="청크 분할 → 임베딩 → 인덱싱" compact />
      <div v-if="v.docs.length" class="rounded-md overflow-hidden" style="border: 1px solid var(--border-default);">
        <div v-for="d in v.docs" :key="d.doc_id" class="row flex items-center gap-3 px-3 py-2 text-sm" style="background: var(--bg-elevated);">
          <FileText :size="16" :stroke-width="1.75" class="shrink-0" style="color: var(--text-muted);" />
          <span class="flex-1 min-w-0 truncate font-medium" style="color: var(--text-primary);">{{ d.filename }}</span>
          <Badge v-if="d.linked?.rules?.length" tone="info" class="shrink-0">라이브 데모 연결</Badge>
          <Badge :tone="tone(d.status)">{{ d.status }}</Badge>
          <span class="text-xs tabular-nums" style="color: var(--text-secondary);">{{ fmtNum(d.chunks_count) }}청크<template v-if="d.embed_dim"> · {{ d.embed_dim }}차원</template></span>
          <span class="text-xs hidden md:inline" style="color: var(--text-muted);">{{ fmtDateTime(d.upload_date) }}</span>
          <button class="p-1 rounded" style="color: var(--text-muted);" title="삭제" aria-label="삭제" @click="askDelete(d.doc_id)"><Trash2 :size="15" :stroke-width="1.75" /></button>
        </div>
      </div>
    </Card>

    <VectorDeleteModal :open="pendingDelete !== null" title="문서 삭제" confirm-label="삭제" :blocked="!!blocked" @confirm="confirmDelete" @cancel="pendingDelete = null">
      <div class="font-medium break-all" style="color: var(--text-primary);">{{ target?.filename }}</div>
      문서 · 청크 · 임베딩 삭제(복구 불가)
      <VectorLinked :docs="target ? [target] : []" :error="v.docsError" />
    </VectorDeleteModal>
  </div>
</template>

<style scoped>
.drop { border: 2px dashed var(--border-strong); background: var(--bg-surface); transition: border-color 150ms, background 150ms; }
.drop:hover, .drop.over { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.drop.busy { opacity: 0.6; cursor: progress; }
.row + .row { border-top: 1px solid var(--border-default); }
</style>
