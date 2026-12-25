<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Search, Eraser, Save } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import ChatThread from '@/components/demo/ChatThread.vue'
import ChatComposer from '@/components/demo/ChatComposer.vue'
import Segmented from '@/components/demo/Segmented.vue'
import Toggle from '@/components/ui/Toggle.vue'
import SessionTabs from '@/components/demo/SessionTabs.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { useRunParam } from '@/composables/useRunParam'
import VectorAnswer from './VectorAnswer.vue'
import VectorCards from './VectorCards.vue'
import { SEARCH_MODES, type SearchMode } from '@/lib/vector'
import { useSystemStore } from '@/stores/system'
import HandoffBar from '@/components/demo/HandoffBar.vue'
import { useHandoff } from '@/composables/useHandoff'
import { useVectorStore, type VectorMessage } from '@/stores/vector'

const v = useVectorStore()
const system = useSystemStore()
const route = useRoute()
// 딥링크 `?sub=search&mode=hybrid&q=…&run=1` · `&rewrite=1` `&rerank=1`(질의 재작성 · 재정렬) · `&doc=<doc_id>`.
// `&card=<카드 id>` 는 그 시연 카드를 바로 실행한다(카드의 설정이 위의 것들을 덮는다). 주소의 값이 브라우저에 남긴 값을 이긴다.
const onSearch = () => route.path === '/vector' && route.query.sub === 'search'
let loading: Promise<unknown> | null = null
function ready() {
  loading ??= Promise.all([v.loadConfig(), v.docsLoaded ? Promise.resolve() : v.loadDocs(), v.cardsLoaded ? Promise.resolve() : v.loadCards()]).finally(() => { loading = null })
  return loading
}
let applied = ''
// 페이지가 KeepAlive 라 주소를 감시한다. 같은 주소는 한 번만 — 다른 서브탭에 다녀와도 다시 돌지 않는다.
// 설정 · 카드를 여기서 먼저 적용하고, `q` + `run` 은 아래 useRunParam 이 받는다(등록 순서 = 실행 순서).
watch(() => route.fullPath, async (full) => {
  if (!onSearch() || applied === full) return
  applied = full
  const m = route.query.mode
  if (typeof m === 'string' && SEARCH_MODES.some((x) => x.value === m)) v.mode = m as SearchMode
  if (route.query.rewrite !== undefined) v.rewrite = route.query.rewrite !== '0'
  if (route.query.rerank !== undefined) v.rerank = route.query.rerank !== '0'
  const d = Number(route.query.doc)
  if (route.query.doc !== undefined && Number.isInteger(d)) v.docId = d
  const id = route.query.card
  if (id === undefined) return
  await ready()
  const card = v.cards.find((c) => String(c.id) === id && c.available)
  if (card) void v.useCard(card)
}, { immediate: true })
// 라이브 데모에서 넘겨받은 검색 질의 — 입력줄에 채우기만 한다. 문서는 「전체」(그쪽은 문서 세트의 내규 전체를 찾는다)
const back = useHandoff('question', '/vector', onSearch, (q) => { v.switchSession(-1); v.docId = null; v.input = q })
useRunParam('/vector', () => {
  const q = route.query.q
  if (route.query.card !== undefined || typeof q !== 'string' || !q) return
  void ready().then(() => v.send(q))
}, onSearch)
onMounted(() => { void ready() })
const modeOptions = SEARCH_MODES.map((m) => ({ value: m.value, label: m.label, hint: m.hint }))
const providerOptions = computed(() => [{ value: '', label: '서버 기본', sub: system.llmModel }, ...system.providers.map((p) => ({ value: p.id as string, label: p.name as string, sub: p.model as string }))])
// 문서 고르기 — '' = 전체 문서. SearchableSelect 는 문자열 값이라 doc_id 를 글자로 오간다
const docOptions = computed(() => [{ value: '', label: '전체 문서', sub: `${v.docs.length}건` }, ...v.docs.map((d) => ({ value: String(d.doc_id), label: d.filename, sub: `${d.chunks_count}청크` }))])
const docValue = computed(() => (v.docId === null ? '' : String(v.docId)))
function pickDoc(x: string) { v.docId = x === '' ? null : Number(x) }
const tabs = computed(() => [
  { id: 'current', label: '현재', sub: v.sourceLabel, time: v.model, closable: false },
  ...v.sessions.map((s) => ({ id: s.id, label: s.label, sub: s.source === 'database' ? 'ONNX' : 'API', time: s.timestamp, closable: true })),
])
const asMsg = (m: unknown) => m as VectorMessage
const readonly = computed(() => v.activeSession !== -1)
const hasCards = computed(() => !readonly.value && v.cards.some((c) => c.available))
</script>

<template>
  <div class="w-full flex flex-col gap-4">
    <HandoffBar :back="back" />
    <div v-if="v.docsLoaded && !v.docs.length" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">문서 없음 — 「적재」에서 PDF 업로드</div>
    <ErrorBox :message="v.configError" />
    <ErrorBox :message="v.docsError" title="문서 목록 조회 실패" />

    <Card compact>
      <div class="flex items-center gap-2 flex-wrap mb-3">
        <SessionTabs :tabs="tabs" :model-value="v.activeSession + 1" @update:model-value="(i: number) => v.switchSession(i - 1)" @close="(i: number) => v.removeSession(i - 1)" />
        <span class="flex-1" />
        <Button v-if="!readonly && v.messages.length" variant="ghost" size="sm" title="현재 대화를 세션 탭으로 보관" @click="v.saveSession(); v.clearCurrent()"><Save :size="14" :stroke-width="1.75" /> 세션으로 보관</Button>
        <Button v-if="!readonly && v.messages.length" variant="ghost" size="sm" title="대화 비우기" @click="v.clearCurrent()"><Eraser :size="14" :stroke-width="1.75" /></Button>
      </div>

      <!-- 대화가 없고 시연 카드가 있으면 빈 자리를 두지 않는다 — 카드가 곧 첫 화면이다 -->
      <ChatThread v-if="v.visibleMessages.length || !hasCards" :messages="v.visibleMessages" max-height="calc(100vh - 440px)" min-height="160px">
        <template #assistant="{ msg }"><VectorAnswer :msg="asMsg(msg)" :readonly="readonly" /></template>
      </ChatThread>
      <EmptyState v-if="!v.visibleMessages.length && !hasCards" :icon="Search" title="문서 검색" desc="질문 임베딩 → 벡터 · 키워드 검색 → RAG 답변(LLM)" compact />

      <div v-if="!readonly" class="mt-4 pt-4 flex flex-col gap-3" style="border-top: 1px solid var(--border-default);">
        <VectorCards />
        <ChatComposer v-model="v.input" :busy="v.searching" placeholder="문서에 대해 자연어로 질문하세요…" send-label="검색" @send="v.send(v.input)">
          <div class="flex flex-wrap items-center gap-2">
            <Segmented :model-value="v.mode" :options="modeOptions" size="sm" @update:model-value="(m: string) => (v.mode = m as SearchMode)" />
            <label class="flex items-center gap-1.5 text-xs" style="color: var(--text-secondary);">Top-K
              <input v-model.number="v.topK" type="number" min="1" max="20" class="w-14 rounded-md px-2 py-1 text-xs" style="background: var(--bg-elevated); border: 1px solid var(--border-strong); color: var(--text-primary);" />
            </label>
            <div class="w-[190px]"><SearchableSelect v-model="v.provider" :options="providerOptions" placeholder="LLM" :searchable="false" /></div>
          </div>
          <div class="flex flex-wrap items-center gap-x-4 gap-y-2 mt-2">
            <Toggle v-model="v.rewrite" label="질의 재작성" hint="LLM 재작성 + 원래 질문, 순위 융합(RRF) · LLM 호출 1회 추가" />
            <Toggle v-model="v.rerank" :disabled="v.mode === 'compare'" label="재정렬" hint="후보 10~20건을 LLM이 다시 선택 · LLM 호출 1회 추가 · 비교 모드 제외" />
            <div class="w-[260px]"><SearchableSelect :model-value="docValue" :options="docOptions" placeholder="문서 고르기" @update:model-value="pickDoc" /></div>
          </div>
        </ChatComposer>
        <div class="text-[11px]" style="color: var(--text-muted);">{{ SEARCH_MODES.find((m) => m.value === v.mode)?.hint }} · 임베딩 {{ v.sourceLabel }} · {{ v.model || '—' }}</div>
      </div>
      <p v-else class="text-xs mt-3 mb-0" style="color: var(--text-muted);">보관된 세션(읽기 전용) — 새 검색은 「현재」 탭</p>
    </Card>
  </div>
</template>
