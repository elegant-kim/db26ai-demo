<script setup lang="ts">
/** Vector 검색 어시스턴트 메시지 — 답변(근거 번호 단추) · 청크 카드 · SQL · 후속(임베딩 과정/키워드 비교/인덱스/시각화) · 비교 모드는 CompareView */
import { computed, nextTick, ref } from 'vue'
import { Bot, FileText, Wand2, ArrowDownUp, Filter, Presentation } from 'lucide-vue-next'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import ScatterChart from '@/components/ui/ScatterChart.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import CompareView from '@/components/demo/CompareView.vue'
import ChunkCard from '@/components/demo/ChunkCard.vue'
import KvGrid from '@/components/demo/KvGrid.vue'
import { renderMarkdown } from '@/lib/markdown'
import { linkCitations } from '@/lib/cite'
import { fmtMs, fmtNum } from '@/lib/format'
import { useVectorStore, type VectorMessage } from '@/stores/vector'

const props = defineProps<{ msg: VectorMessage; readonly?: boolean }>()
const v = useVectorStore()
// hvi 도 hybrid 카드(융합·벡터·텍스트 점수 3개)를 쓴다 — 점수 의미가 같다(0~1 · 0~1 · 0~100)
const chunkMode = computed(() => (props.msg.mode === 'hybrid' || props.msg.mode === 'hvi' ? 'hybrid' : props.msg.mode === 'keyword' ? 'keyword' : 'vector'))
const embeddingKv = computed(() => props.msg.embeddingInfo ? { '모델': props.msg.embeddingInfo.model, '소스': props.msg.embeddingInfo.source, '차원 수': props.msg.embeddingInfo.dimensions, '처리 시간': `${props.msg.embeddingInfo.processing_ms}ms`, '벡터 미리보기': props.msg.embeddingInfo.vector_preview } : null)
const indexKv = computed(() => { const i = props.msg.indexInfo; if (!i) return null; return { '총 문서': `${i.total_documents}개`, '총 청크': `${i.total_chunks}개`, '임베딩 완료': `${i.embedded_chunks}개`, '임베딩 모델': i.embedding_model, '벡터 차원': i.vector_dimensions, '거리 메트릭': i.distance_metric, '인덱스명': i.index?.index_name ?? '—', '인덱스 타입': i.index?.index_type ?? '—', '상태': i.index?.status ?? '—' } })
/** 단계별 걸린 시간 — 켠 단계만. 「다듬기 1.9초 · 검색 0.1초 · 재정렬 3.4초 · 답변 2.2초」 */
const timingText = computed(() => {
  const t = props.msg.timing; if (!t) return ''
  const part = (label: string, ms?: number) => (ms == null ? null : `${label} ${(ms / 1000).toFixed(1)}초`)
  return [part('다듬기', t.rewrite_ms), part('검색', t.search_ms), part('재정렬', t.rerank_ms), part('답변', t.answer_ms)].filter(Boolean).join(' · ')
})
/** 다듬은 질문만 찾아낸 조각 수 — 질문 다듬기가 보탠 것 */
const addedByRewrite = computed(() => (props.msg.chunks ?? []).filter((c) => c.found_by === 'rewritten').length)
/** 재정렬이 순서를 바꾼 조각 수 — 검색 순위와 지금 자리가 다른 것 */
const moved = computed(() => (props.msg.chunks ?? []).filter((c, i) => c.rank_before != null && c.rank_before !== i + 1).length)
/** 근거 따라가기 — 답의 [1] 을 단추로 바꾸고, 누르면 아래의 그 조각으로 가서 펼치고 잠깐 강조한다 */
const answerHtml = computed(() => linkCitations(renderMarkdown(props.msg.answer), props.msg.chunks ?? []))
const cited = computed(() => new Set(props.msg.cited ?? []))
const root = ref<HTMLElement | null>(null)
const flash = ref<Record<number, number>>({})
function onCite(e: MouseEvent) {
  const el = (e.target as HTMLElement | null)?.closest<HTMLElement>('[data-cite]')
  const k = Number(el?.dataset.cite)
  if (!el || !k) return
  flash.value = { ...flash.value, [k]: (flash.value[k] ?? 0) + 1 }
  void nextTick(() => root.value?.querySelector(`[data-chunk="${k}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }))
}
function readVar(name: string, fb: string) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fb }
const vizDatasets = computed(() => {
  const z = props.msg.viz; if (!z) return []
  const pt = (p: any) => ({ x: p.x, y: p.y, meta: `${p.source_file} p.${p.page_num} (유사도 ${Number(p.x).toFixed(3)})` })
  const ds: any[] = [
    { label: '기타 청크', data: z.points.filter((p) => !p.matched).map(pt), color: readVar('--border-strong', '#cbd5e1'), radius: 4 },
    { label: '매칭 청크 (Top-K)', data: z.points.filter((p) => p.matched).map(pt), color: readVar('--accent-positive', '#16a34a'), radius: 7 },
  ]
  if (z.query_point) ds.push({ label: '검색 쿼리', data: [{ x: z.query_point.x, y: z.query_point.y, meta: `쿼리: ${z.query_point.label}` }], color: readVar('--accent-primary', '#C74634'), radius: 7, pointStyle: 'rectRot' })
  return ds
})
</script>

<template>
  <div ref="root" class="flex items-start gap-2.5 w-full min-w-0">
    <div class="w-7 h-7 rounded-full flex items-center justify-center shrink-0 mt-0.5" style="background: var(--bg-surface); border: 1px solid var(--border-default); color: var(--accent-primary);"><Bot :size="15" :stroke-width="1.75" /></div>
    <div class="flex-1 min-w-0 flex flex-col gap-2.5">
      <LoadingBlock v-if="msg.loading" compact :label="msg.loadingText || '검색 중…'" hint="임베딩 → 검색 → RAG 답변 (LLM 2~6초). 질문 다듬기 · 재정렬은 LLM 을 한 번씩 더 부른다" />
      <template v-else>
        <!-- 시연 카드로 돌린 검색 — 무엇을 보여 주려는 질문인지 · 어디를 볼지 -->
        <div v-if="msg.card" class="demo-card-note rounded-md px-3 py-2 flex items-start gap-2 text-xs" style="background: var(--accent-info-soft); color: var(--text-secondary);">
          <Presentation :size="14" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-info);" />
          <div class="min-w-0"><span class="font-semibold" style="color: var(--text-primary);">{{ msg.card.title }}</span><template v-if="msg.card.note"> — {{ msg.card.note }}</template></div>
        </div>
        <!-- 검색 과정 — 질문 다듬기 · 문서 고르기 · 재정렬을 켰을 때만. 실패하면 무엇으로 넘어갔는지 적는다 -->
        <div v-if="!msg.errorText && (msg.rewrite || msg.rerank || msg.docName)" class="search-steps rounded-md px-3 py-2.5 flex flex-col gap-1.5 text-xs" style="background: var(--bg-surface); border: 1px solid var(--border-default); color: var(--text-secondary);">
          <div v-if="msg.rewrite" class="flex items-start gap-2">
            <Wand2 :size="14" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-primary);" />
            <div v-if="msg.rewrite.rewritten" class="min-w-0"><span class="font-semibold" style="color: var(--text-primary);">질문 다듬기</span> — 원래 질문과 이 문장, 둘로 찾아 순위를 합쳤다: <span style="color: var(--text-primary);">「{{ msg.rewrite.rewritten }}」</span><template v-if="msg.chunks?.length"> · 다듬은 문장만 찾아낸 조각 {{ addedByRewrite }}개</template> <span style="color: var(--text-muted);">({{ fmtMs(msg.rewrite.elapsed_ms) }}{{ msg.mode === 'compare' ? '' : ' · 답변은 원래 질문에 한다' }})</span></div>
            <div v-else class="min-w-0"><span class="font-semibold" style="color: var(--text-primary);">질문 다듬기 실패</span> — 원래 질문으로 찾았다. <span class="font-mono break-all" style="color: var(--text-muted);">{{ msg.rewrite.error }}</span></div>
          </div>
          <div v-if="msg.docName" class="flex items-start gap-2">
            <Filter :size="14" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-primary);" />
            <div class="min-w-0"><span class="font-semibold" style="color: var(--text-primary);">문서 고르기</span> — 이 문서의 조각만: <span style="color: var(--text-primary);">{{ msg.docName }}</span></div>
          </div>
          <div v-if="msg.rerank" class="flex items-start gap-2">
            <ArrowDownUp :size="14" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-primary);" />
            <div v-if="!msg.rerank.error" class="min-w-0"><span class="font-semibold" style="color: var(--text-primary);">재정렬</span> — 검색이 가져온 후보 {{ msg.rerank.candidates }}개 중 {{ msg.chunks?.length ?? 0 }}개를 LLM 이 다시 골랐다. 자리가 바뀐 조각 {{ moved }}개<template v-if="msg.rerank.filled"> · LLM 이 덜 골라 검색 순서로 채운 것 {{ msg.rerank.filled }}개</template> <span style="color: var(--text-muted);">({{ fmtMs(msg.rerank.elapsed_ms) }})</span></div>
            <div v-else class="min-w-0"><span class="font-semibold" style="color: var(--text-primary);">재정렬 실패</span> — 검색 순서 그대로다. <span class="font-mono break-all" style="color: var(--text-muted);">{{ msg.rerank.error }}</span></div>
          </div>
        </div>

        <!-- 비교 모드 -->
        <div v-if="msg.errorText" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);"><strong>오류:</strong> <span class="font-mono text-xs break-all">{{ msg.errorText }}</span></div>
        <CompareView v-else-if="msg.mode === 'compare'"
          :left="{ title: '키워드 검색 (CONTAINS)', rowCount: msg.keywordResults?.match_count ?? 0, elapsedMs: msg.keywordResults?.elapsed_ms }"
          :right="{ title: '의미 검색 (VECTOR_DISTANCE)', rowCount: msg.vectorResults?.match_count ?? 0, elapsedMs: msg.vectorResults?.elapsed_ms, badge: 'VECTOR' }">
          <template #left>
            <SqlBlock :code="msg.keywordResults?.sql_executed" label="SQL" max-height="180px" />
            <div class="mt-2 flex flex-col gap-2"><ChunkCard v-for="(c, i) in msg.keywordResults?.chunks ?? []" :key="i" :chunk="c" mode="keyword" :rank="i + 1" /></div>
            <p class="text-xs mt-2 mb-0 px-2.5 py-1.5 rounded" style="background: var(--accent-warm-soft); color: var(--text-secondary);">정확한 단어만 매칭 — 의미적으로 관련된 내용은 놓친다.</p>
          </template>
          <template #right>
            <SqlBlock :code="msg.vectorResults?.sql_executed" label="SQL" max-height="180px" />
            <div class="mt-2 flex flex-col gap-2"><ChunkCard v-for="(c, i) in msg.vectorResults?.chunks ?? []" :key="i" :chunk="c" mode="vector" :rank="i + 1" /></div>
            <p class="text-xs mt-2 mb-0 px-2.5 py-1.5 rounded" style="background: var(--accent-positive-soft); color: var(--text-secondary);">단어가 없어도 의미적 유사성으로 포착한다.</p>
          </template>
        </CompareView>

        <template v-else>
          <div v-if="msg.answer" class="md-body answer-body text-sm rounded-md px-3.5 py-3" style="background: var(--bg-surface); color: var(--text-primary);" @click="onCite" v-html="answerHtml" />
          <div v-if="msg.answer && msg.chunks?.length" class="text-[11px] -mt-1" style="color: var(--text-muted);">
            <template v-if="cited.size">답이 근거로 적은 조각 {{ cited.size }}개 — 답 속의 번호를 누르면 아래의 그 조각으로 간다.</template>
            <template v-else>답이 근거 번호를 적지 않았다 — 아래 조각에서 답을 찾지 못했거나 LLM 이 번호를 빠뜨렸다.</template>
          </div>
          <div v-if="msg.hybridNote" class="px-3 py-2 rounded-md text-xs" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">⚠ {{ msg.hybridNote }}</div>
          <div v-if="msg.chunks?.length" class="flex flex-col gap-2">
            <div class="flex items-center gap-1.5 text-xs font-medium" style="color: var(--text-secondary);"><FileText :size="14" :stroke-width="1.75" /> 참조 문서 청크 ({{ msg.rerank && !msg.rerank.error ? 'LLM 이 고른 순' : msg.mode === 'hybrid' || msg.mode === 'hvi' ? '융합 점수 순' : msg.mode === 'keyword' ? 'Oracle Text 점수 순' : '유사도 순' }} · {{ msg.chunks.length }}건)<span v-if="msg.mode === 'hybrid'" class="ml-1" style="color: var(--text-muted);">hybrid = {{ msg.vectorWeight }} × vector + {{ msg.keywordWeight }} × keyword/100 (앱이 계산)</span><span v-else-if="msg.mode === 'hvi'" class="ml-1" style="color: var(--text-muted);">DBMS_HYBRID_VECTOR.SEARCH · fusion {{ msg.fusion }} · scorer {{ msg.scorer }} · 텍스트 조건 '{{ msg.containsQuery }}' (DB 가 계산)</span></div>
            <ChunkCard v-for="(c, i) in msg.chunks" :key="i" :chunk="c" :mode="chunkMode" :rank="i + 1" :cited="cited.has(i + 1)" :flash="flash[i + 1] ?? 0" :data-chunk="i + 1" />
          </div>
          <p v-else-if="!msg.errorText" class="text-sm m-0" style="color: var(--text-muted);">매칭된 청크가 없습니다 — 문서를 올렸는지, 검색 모드가 맞는지 확인하세요.</p>
          <SqlBlock v-if="msg.sql" :code="msg.sql" label="실행된 SQL" max-height="260px" :badge="msg.mode === 'hvi' ? 'DBMS_HYBRID_VECTOR.SEARCH' : msg.mode === 'hybrid' ? 'CONTAINS + VECTOR_DISTANCE' : msg.mode === 'keyword' ? 'CONTAINS' : 'VECTOR_DISTANCE'" />

          <div v-if="!readonly" class="flex flex-wrap items-center gap-1.5">
            <Badge v-if="msg.elapsedMs" tone="code" :title="timingText">{{ fmtMs(msg.elapsedMs) }}</Badge>
            <span v-if="timingText" class="text-[11px]" style="color: var(--text-muted);">{{ timingText }}</span>
            <Button size="sm" :variant="msg.embeddingInfo ? 'primary' : 'secondary'" :busy="msg.extraBusy === 'embedding'" :disabled="!!msg.extraBusy" @click="v.toggleExtra(msg, 'embedding')">임베딩 과정</Button>
            <Button v-if="msg.mode === 'vector'" size="sm" :variant="msg.keywordCompare ? 'primary' : 'secondary'" :busy="msg.extraBusy === 'keyword'" :disabled="!!msg.extraBusy" @click="v.toggleExtra(msg, 'keyword')">키워드 비교</Button>
            <Button size="sm" :variant="msg.indexInfo ? 'primary' : 'secondary'" :busy="msg.extraBusy === 'index'" :disabled="!!msg.extraBusy" @click="v.toggleExtra(msg, 'index')">벡터 인덱스 정보</Button>
            <Button v-if="msg.mode !== 'keyword'" size="sm" :variant="msg.viz ? 'primary' : 'secondary'" :busy="msg.extraBusy === 'viz'" :disabled="!!msg.extraBusy" @click="v.toggleExtra(msg, 'viz')">{{ msg.viz ? '시각화 닫기' : '벡터 시각화' }}</Button>
            <span class="text-[11px] ml-auto" style="color: var(--text-muted);">{{ msg.timestamp }}</span>
          </div>
          <Badge v-else-if="msg.elapsedMs" tone="code">{{ fmtMs(msg.elapsedMs) }}</Badge>

          <div v-if="msg.viz" class="rounded-md p-3" style="background: var(--bg-surface); border: 1px solid var(--border-default);">
            <div class="text-sm font-semibold" style="color: var(--text-primary);">임베딩 벡터 2D 시각화 (쿼리 중심 투영)</div>
            <div class="text-[11px] mb-2" style="color: var(--text-muted);">X축 = 쿼리와의 코사인 유사도 (오른쪽이 관련 높음) · 총 {{ fmtNum(msg.viz.total_chunks ?? msg.viz.points.length) }}개 청크</div>
            <ScatterChart :datasets="vizDatasets" x-title="← 관련 낮음   코사인 유사도   관련 높음 →" y-title="의미적 분포" height="340px" />
          </div>
          <div v-if="embeddingKv" class="rounded-md p-3" style="background: var(--bg-surface); border: 1px solid var(--border-default);"><div class="text-sm font-semibold mb-1" style="color: var(--text-primary);">임베딩 과정 — 질문이 벡터가 되는 순간</div><KvGrid :data="embeddingKv" /></div>
          <div v-if="indexKv" class="rounded-md p-3" style="background: var(--bg-surface); border: 1px solid var(--border-default);"><div class="text-sm font-semibold mb-1" style="color: var(--text-primary);">벡터 인덱스 정보 (HNSW)</div><KvGrid :data="indexKv" /></div>
          <div v-if="msg.keywordCompare" class="rounded-md p-3 flex flex-col gap-2" style="background: var(--bg-surface); border: 1px solid var(--border-default);">
            <div class="text-sm font-semibold" style="color: var(--text-primary);">같은 질문을 키워드 검색으로 — 매칭 {{ msg.keywordCompare.match_count }}건 · {{ fmtMs(msg.keywordCompare.elapsed_ms) }}</div>
            <ChunkCard v-for="(c, i) in msg.keywordCompare.chunks" :key="i" :chunk="c" mode="keyword" :rank="i + 1" />
            <SqlBlock :code="msg.keywordCompare.sql_executed" label="SQL (CONTAINS)" max-height="180px" />
          </div>
        </template>
      </template>
    </div>
  </div>
</template>

<style scoped>
/* 답 속의 근거 번호 단추 — v-html 로 들어온 요소라 :deep */
.answer-body :deep(.cite-chip) {
  display: inline-flex; align-items: center; margin: 0 2px; padding: 0 7px; height: 19px; border-radius: 999px; vertical-align: baseline;
  font-size: 11px; font-weight: 600; line-height: 1; white-space: nowrap; cursor: pointer;
  background: var(--accent-primary-soft); color: var(--accent-primary); border: 1px solid transparent;
}
.answer-body :deep(.cite-chip:hover), .answer-body :deep(.cite-chip:focus-visible) { border-color: var(--accent-primary); outline: none; }
</style>
