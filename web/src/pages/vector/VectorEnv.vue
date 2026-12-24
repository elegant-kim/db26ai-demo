<script setup lang="ts">
/** 「환경」 서브탭 — ① 벡터를 담는 테이블 → ② 임베딩 모델(DB 안) → ③ 벡터 인덱스 2종 · 실제 VECTOR_EMBEDDING 호출 */
import { computed, onMounted, ref } from 'vue'
import { Database, Cpu, Layers, Zap, ChevronRight, ChevronDown, CheckCircle2, XCircle } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import { useVectorStore } from '@/stores/vector'

const v = useVectorStore()
const confirmHvi = ref(false)
const showDdl = ref<Record<string, boolean>>({})
const toggle = (k: string) => { showDdl.value[k] = !showDdl.value[k] }
onMounted(() => { void v.loadConfig(); if (!v.docsLoaded) void v.loadDocs(); if (!v.hvi) void v.loadHvi() })

const info = computed(() => v.indexInfo)
const allEmbedded = computed(() => !!info.value && (info.value.total_chunks ?? 0) > 0 && info.value.embedded_chunks === info.value.total_chunks)
const hnswOk = computed(() => (info.value?.index?.status ?? '') === 'VALID')
const hviOk = computed(() => !!v.hvi?.exists && (v.hvi?.status ?? 'VALID') === 'VALID')
const ready = computed(() => allEmbedded.value && hnswOk.value)

// ① 테이블 — 스키마는 앱 코드가 정하므로 고정 목록. 카탈로그 원문은 「내부」에서
const COLUMNS = [
  { name: 'chunk_text', type: 'CLOB', meaning: '원문 청크 (500자 안팎)' },
  { name: 'embedding', type: 'VECTOR', meaning: '임베딩 벡터 — 검색 기준 거리' },
  { name: 'page_num · source_file', type: 'NUMBER · VARCHAR2', meaning: '출처 문서 · 쪽' },
  { name: 'doc_id · chunk_id', type: 'NUMBER', meaning: '문서 · 청크 식별자' },
]
</script>

<template>
  <div class="flex flex-col gap-5">
    <ErrorBox :message="v.indexError" />
    <ErrorBox :message="v.configError" title="설정 조회 실패" />

    <!-- 준비 상태 — 한눈에. 값 + 뜻 -->
    <Card compact>
      <template #header>
        <div class="flex items-center gap-2">
          <component :is="ready ? CheckCircle2 : XCircle" :size="18" :stroke-width="1.75" :style="{ color: ready ? 'var(--accent-positive)' : 'var(--accent-warm)' }" />
          <h3 class="font-semibold text-base m-0" style="color: var(--text-primary);">{{ ready ? '검색 준비 완료' : '검색 준비 미완' }}</h3>
        </div>
      </template>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mt-1">
        <div>
          <div class="text-xs mb-1" style="color: var(--text-muted);">검색 대상</div>
          <div class="text-lg font-semibold tabular-nums" style="color: var(--text-primary);">문서 {{ v.docs.length }} · 청크 {{ fmtNum(info?.total_chunks ?? 0) }}</div>
          <div class="text-xs mt-1" style="color: var(--text-secondary);">{{ allEmbedded ? '전체 임베딩 완료' : `임베딩 ${info?.embedded_chunks ?? 0} / ${info?.total_chunks ?? 0}` }}</div>
        </div>
        <div>
          <div class="text-xs mb-1" style="color: var(--text-muted);">텍스트 → 벡터</div>
          <div class="text-lg font-semibold font-mono" style="color: var(--text-primary);">{{ v.model || '—' }}</div>
          <div class="text-xs mt-1" style="color: var(--text-secondary);">{{ v.source === 'database' ? 'DB 안 ONNX 모델' : '외부 API' }} · <strong style="color: var(--text-primary);">{{ info?.vector_dimensions ?? '—' }}차원</strong>{{ info?.dimensions_measured ? ' (저장된 벡터에서 실측)' : ' (설정값)' }}</div>
        </div>
        <div>
          <div class="text-xs mb-1" style="color: var(--text-muted);">벡터 인덱스</div>
          <div class="flex flex-wrap gap-1.5 mt-1"><Badge :tone="hnswOk ? 'positive' : 'negative'">HNSW {{ hnswOk ? '✓' : '✗' }}</Badge><Badge :tone="hviOk ? 'positive' : 'default'">Hybrid Vector Index {{ hviOk ? '✓' : '없음' }}</Badge></div>
        </div>
      </div>
    </Card>

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
      <!-- ① 테이블 -->
      <Card title="① 벡터를 담는 테이블" subtitle="doc_chunks — VECTOR 컬럼" :icon="Database">
        <div class="flex flex-col">
          <div v-for="c in COLUMNS" :key="c.name" class="py-1.5 text-sm" style="border-bottom: 1px solid var(--border-default);">
            <div class="flex items-baseline gap-2"><span class="font-mono font-semibold" style="color: var(--text-primary);">{{ c.name }}</span><span class="font-mono text-xs" style="color: var(--text-muted);">{{ c.type }}</span></div>
            <div class="text-xs mt-0.5" style="color: var(--text-secondary);">{{ c.meaning }}</div>
          </div>
        </div>
        <span class="text-xs mt-2 inline-block" style="color: var(--text-muted);">컬럼 정의 · 데이터 — 「내부」</span>
      </Card>

      <!-- ② 모델 -->
      <Card title="② 텍스트를 벡터로 바꾸는 모델" subtitle="문서 · 질문에 같은 임베딩 모델" :icon="Cpu">
        <div class="text-sm" style="color: var(--text-primary);">
          <div class="flex items-baseline gap-2"><span class="font-mono font-semibold">{{ v.model || '—' }}</span><Badge tone="code">{{ info?.vector_dimensions ?? '—' }}차원</Badge></div>
          <div class="text-xs mt-1" style="color: var(--text-secondary);">{{ v.source === 'database' ? 'VECTOR_EMBEDDING() — DB 안에서 실행' : '외부 임베딩 API — 텍스트가 DB 밖으로 전송' }}</div>
        </div>
        <div class="mt-3 pt-3 flex flex-col gap-2" style="border-top: 1px solid var(--border-default);">
          <div class="text-xs font-semibold" style="color: var(--text-secondary);"><Zap :size="12" :stroke-width="2" class="inline -mt-0.5" /> 이 문장을 벡터로</div>
          <input v-model="v.envEmbedText" :disabled="v.envEmbedBusy" class="w-full rounded-md px-2.5 py-1.5 text-sm" style="background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);" @keydown.enter.prevent="v.testEmbed()" />
          <div><Button size="sm" :busy="v.envEmbedBusy" :disabled="!v.model || v.source !== 'database'" @click="v.testEmbed()">VECTOR_EMBEDDING 실행</Button></div>
          <LoadingBlock v-if="v.envEmbedBusy" compact label="임베딩 생성 중…" />
          <template v-else-if="v.envEmbed">
            <ErrorBox v-if="v.envEmbed.error" :message="v.envEmbed.error" mono />
            <template v-else>
              <div class="text-xs" style="color: var(--text-secondary);"><strong style="color: var(--text-primary);">{{ v.envEmbed.dimensions }}차원</strong> · 소요 시간 {{ fmtMs(v.envEmbed.processing_ms) }}</div>
              <div class="font-mono text-xs px-2.5 py-2 rounded-md break-all" style="background: var(--bg-elevated); border: 1px solid var(--border-default); color: var(--text-primary);">{{ v.envEmbed.vector_preview }}</div>
              <SqlBlock :code="v.envEmbed.sql_executed" label="실행된 SQL" max-height="90px" />
            </template>
          </template>
        </div>
      </Card>

      <!-- ③ 인덱스 -->
      <Card title="③ 벡터 인덱스 2종" subtitle="HNSW(embedding) · Hybrid Vector Index(chunk_text)" :icon="Layers">
        <template #actions><Button size="sm" variant="ghost" :busy="v.hviBusy === 'load'" @click="v.loadHvi(); v.loadConfig(true)">새로고침</Button></template>
        <div class="flex flex-col gap-3">
          <div class="rounded-md px-3 py-2.5" style="background: var(--bg-surface); border: 1px solid var(--border-default);">
            <div class="flex flex-wrap items-center gap-1.5"><span class="font-mono text-sm font-semibold" style="color: var(--text-primary);">HNSW</span><Badge :tone="hnswOk ? 'positive' : 'negative'">{{ info?.index?.status ?? '없음' }}</Badge><span class="text-xs" style="color: var(--text-muted);">embedding 컬럼 · COSINE</span></div>
            <div class="text-xs mt-1" style="color: var(--text-secondary);">이웃 그래프 근사 검색(목표 정확도 95%) — <strong style="color: var(--text-primary);">의미 검색</strong></div>
            <button type="button" class="mt-1.5 inline-flex items-center gap-1 text-xs" style="color: var(--text-muted);" @click="toggle('hnsw')"><component :is="showDdl.hnsw ? ChevronDown : ChevronRight" :size="12" :stroke-width="2" /> 만든 문장</button>
            <SqlBlock v-if="showDdl.hnsw && info?.hnsw_ddl" class="mt-1.5" :code="info.hnsw_ddl" label="CREATE VECTOR INDEX" max-height="120px" />
          </div>
          <div class="rounded-md px-3 py-2.5" style="background: var(--bg-surface); border: 1px solid var(--border-default);">
            <div class="flex flex-wrap items-center gap-1.5"><span class="font-mono text-sm font-semibold" style="color: var(--text-primary);">Hybrid Vector Index</span><Badge tone="primary">26ai</Badge><Badge :tone="hviOk ? 'positive' : 'default'">{{ v.hvi?.exists ? (v.hvi.status || 'VALID') : '없음' }}</Badge><span class="text-xs" style="color: var(--text-muted);">chunk_text 컬럼</span></div>
            <div class="text-xs mt-1" style="color: var(--text-secondary);">청킹 · 임베딩 · 텍스트 인덱스 · 벡터 인덱스를 DB가 생성 — <strong style="color: var(--text-primary);">키워드 검색 · Hybrid Vector Index</strong></div>
            <div v-if="v.hvi?.exists" class="text-xs mt-1" style="color: var(--text-secondary);">내부 조각 <strong style="color: var(--text-primary);">{{ fmtNum(v.hvi.indexed_chunks ?? 0) }}건</strong> · 원본 청크 {{ fmtNum(info?.total_chunks ?? 0) }}건</div>
            <ErrorBox class="mt-1.5" :message="v.hviError" mono />
            <div class="mt-1.5 flex items-center gap-3">
              <button type="button" class="inline-flex items-center gap-1 text-xs" style="color: var(--text-muted);" @click="toggle('hvi')"><component :is="showDdl.hvi ? ChevronDown : ChevronRight" :size="12" :stroke-width="2" /> 만든 문장</button>
              <Button size="sm" :variant="v.hvi?.exists ? 'secondary' : 'primary'" :busy="v.hviBusy === 'create'" :disabled="v.hviBusy !== ''" @click="confirmHvi = true">{{ v.hvi?.exists ? '재생성' : '생성' }}</Button>
            </div>
            <SqlBlock v-if="showDdl.hvi && v.hvi?.create_sql" class="mt-1.5" :code="v.hvi.create_sql" label="CREATE HYBRID VECTOR INDEX" max-height="120px" />
            <div v-if="v.hviResult" class="mt-2 flex flex-col gap-2">
              <ErrorBox :message="v.hviResult.error" mono />
              <SqlBlock v-for="(st, i) in v.hviResult.steps ?? []" :key="i" :code="st.sql" :label="st.note" :elapsed-ms="st.duration_ms" max-height="120px" />
            </div>
          </div>
        </div>
      </Card>
    </div>

    <ConfirmModal :open="confirmHvi" title="Hybrid Vector Index 생성" confirm-label="생성" :busy="v.hviBusy === 'create'" @confirm="confirmHvi = false; v.createHvi(!!v.hvi?.exists)" @cancel="confirmHvi = false">
      전체 청크 재임베딩. 같은 컬럼의 Oracle Text 인덱스(DOC_CHUNKS_TEXT_IDX)는 삭제되고 이 인덱스가 CONTAINS도 처리합니다.
    </ConfirmModal>
  </div>
</template>
