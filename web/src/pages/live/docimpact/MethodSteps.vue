<script setup lang="ts">
/** 처리 과정 — 단계마다(벡터와 RDF 는 질의 분석부터, Select AI 는 프로필에 등록된 것부터) 처리 방식, 실행한 쿼리(SQL · 벡터 SQL · SPARQL), 리턴 결과. 실행하는 동안 단계가 차례로 나타난다. */
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowUpRight, Check, ChevronDown, ChevronRight, ListOrdered, X as XIcon } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { useHandoffStore, type HandoffKind } from '@/stores/handoff'
import { fmtMs, fmtNum } from '@/lib/format'
import { METHOD_INPUT, STEP_FN, type GraphQuery, type MethodId, type Step } from '@/lib/docimpact'
import type { DocImpactStore, MethodRun } from '@/stores/docimpact'

const props = defineProps<{ store: DocImpactStore; method: MethodId; run: MethodRun }>()
const emit = defineEmits<{ open: [node: string] }>()

// 개정 조항이 여럿이면 하나씩 본다
const cards = computed(() => props.run.result?.answers.filter((a) => a.steps.length).map((a) => a.card) ?? Object.keys(props.run.steps))
const card = ref('')
watch(cards, (v) => { if (!v.includes(card.value)) card.value = v[0] ?? '' }, { immediate: true })
const options = computed(() => cards.value.map((n) => ({ value: n, label: props.store.cardOf(n)?.name ?? n })))
const steps = computed<Step[]>(() => {
  const a = props.run.result?.answers.find((x) => x.card === card.value)
  return a ? a.steps : props.run.steps[card.value] ?? []
})
const closed = ref<Record<string, boolean>>({})
const key = (s: Step) => `${props.method}:${s.key}`

// 벡터와 RDF 의 첫 단계는 함께 쓰는 질의 분석이다 — 이 방식을 실행하기 전에 끝나 있다
const asked = computed(() => (props.method !== 'nlp' && (steps.value.length || props.run.status === 'running') ? props.store.asked : null))
const askedCards = computed(() => (props.run.result?.cards ?? props.store.cards).map((n) => ({ node: n, name: props.store.cardOf(n)?.name ?? n })))
/** 질의 분석이 고른 개정 조항을 사용자가 바꿨다 */
const byHand = computed(() => !!asked.value && asked.value.cards.join() !== askedCards.value.map((c) => c.node).join())
const askKind = computed(() => (asked.value && props.store.kind !== asked.value.kind ? '개정 대상' : asked.value?.kind_label ?? ''))
const askOpen = ref(false)                                       // 방식의 고유 단계부터 보이게 접어 둔다
const fns = (s: Step) => s.fn ?? STEP_FN[props.method][s.key] ?? []
const context = (s: Step) => (s.result?.kind === 'context' ? s.result : null)
const title = (s: Step) => s.label.replace('LLM 판정', '조항 판정')      // 이름을 바꾸기 전에 저장한 결과

// 온톨로지의 질의 — 하나씩 골라 본다
const picked = ref<Record<string, string>>({})
const query = (s: Step): GraphQuery | undefined => s.queries?.find((q) => q.key === picked.value[card.value]) ?? s.queries?.[0]
const full = ref(false)

// 쿼리를 그 기능의 메뉴에서 연다 — 쿼리는 넘김 저장소로, 돌아올 주소는 지금 화면
const route = useRoute()
const router = useRouter()
const OPEN_IN: Record<MethodId, { label: string; kind: HandoffKind; path: string; query: Record<string, string> }> = {
  nlp: { label: 'NL2SQL에서 열기', kind: 'sql', path: '/nl2sql', query: { sub: 'ask', ...(props.store.info?.profile ? { profile: props.store.info.profile } : {}) } },
  vector: { label: 'Vector Search에서 열기', kind: 'question', path: '/vector', query: { sub: 'search', mode: 'vector', rewrite: '0', rerank: '0' } },
  ontology: { label: 'RDF에서 열기', kind: 'sparql', path: '/graph', query: { sub: 'rdf', set: props.store.space, part: 'sparql' } },
}
// 그 화면이 받는 모양만 — SQL 직접 실행은 SELECT 로 시작하는 문장, 검색 · RAG 는 검색 질의
const handed = (s: Step) => (props.method === 'vector' ? s.query?.binds?.q?.[0] ?? '' : /^\s*select\b/i.test(s.query?.text ?? '') ? s.query!.text : '')
// 깊이를 정해 실행한 경로 질의는 그 깊이를 같이 넘긴다 — 한도 없이 돌리면 SPARQL 화면의 제한 시간을 넘긴다
const depthOf = (q: GraphQuery) => Number(/ALL_MAX_PP_DEPTH\(([1-9]\d*)\)/.exec(q.sql)?.[1] ?? 0) || undefined
function openIn(text: string, depth?: number) {
  const to = OPEN_IN[props.method]
  const back = router.resolve({ path: '/live', query: { ...route.query, sub: 'compare' } }).fullPath
  const h = useHandoffStore().put(to.kind, { text, back, depth })
  void router.push({ path: to.path, query: { ...to.query, from: 'live', h } })
}

/** 일치한 검색어를 표시해 나눈다 */
function parts(text: string, terms: string[]): { t: string; hit: boolean }[] {
  const words = [...terms].filter(Boolean).sort((a, b) => b.length - a.length).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  if (!words.length) return [{ t: text, hit: false }]
  return text.split(new RegExp(`(${words.join('|')})`, 'gi')).filter(Boolean).map((t) => ({ t, hit: terms.some((w) => w.toLowerCase() === t.toLowerCase()) }))
}
// 실패한 단계 — 서버가 실패로 적었거나, 끝나지 않은 채 실행이 끝났다
const over = computed(() => props.run.status !== 'running' || steps.value.some((x) => x.key === 'stop'))
const going = (s: Step) => s.status === 'running' && !over.value
const failed = (s: Step) => !!s.failed || (s.status === 'running' && over.value)
const heavy = (s: Step) => !!(s.how || s.call || s.query || s.queries?.length || s.result)
</script>

<template>
  <Card title="처리 과정" :icon="ListOrdered">
    <Segmented v-if="cards.length > 1" size="sm" class="mb-4" :options="options" :model-value="card" @update:model-value="(v: string) => (card = v)" />
    <p v-if="!steps.length && !asked" class="m-0 py-6 text-center text-sm" style="color: var(--text-muted);">{{ run.status === 'running' ? '실행 중' : '미실행' }}</p>
    <ol v-else class="steps">
      <li v-if="asked" class="step">
        <span class="dot"><Check :size="12" :stroke-width="2.75" /></span>
        <button type="button" class="bar" :aria-expanded="askOpen" @click="askOpen = !askOpen">
          <span class="title">1. 질의 분석</span>
          <span class="detail">{{ askedCards.map((c) => c.name).join(', ') }}</span>
          <span class="flex-1"></span>
          <Badge v-if="asked.ms" tone="code">{{ fmtMs(asked.ms) }}</Badge>
          <component :is="askOpen ? ChevronDown : ChevronRight" :size="15" :stroke-width="1.75" class="shrink-0" style="color: var(--text-muted);" />
        </button>
        <div v-if="askOpen" class="body">
          <p class="how"><span>처리 방식</span>DBMS_CLOUD_AI.GENERATE(action =&gt; 'chat')로 질문의 유형과 관련 개정 조항, 대상 내규를 식별. 개정 조항은 3회 판정해 과반 선택<template v-if="asked.calls">, 호출 {{ asked.calls }}회</template></p>
          <dl class="kv">
            <dt>질문</dt><dd>{{ asked.question }}</dd>
            <dt>질문 유형</dt><dd>{{ askKind }}</dd>
            <dt>개정 조항</dt><dd><template v-for="(c, k) in askedCards" :key="c.node"><template v-if="k">, </template><button type="button" class="ref" @click="emit('open', c.node)">{{ c.name }}</button></template><Badge v-if="byHand" class="ml-1.5">사용자 선택</Badge></dd>
            <dt>대상 내규</dt><dd>{{ store.docs.length ? store.docs.map((d) => d.title).join(', ') : '전체' }}</dd>
            <dt>다음 단계</dt><dd>{{ METHOD_INPUT[method] }}</dd>
          </dl>
        </div>
      </li>
      <li v-for="(s, i) in steps" :key="`${s.key}:${i}`" class="step" :class="{ running: going(s), failed: failed(s) }">
        <span class="dot"><span v-if="going(s)" class="spin"></span><XIcon v-else-if="failed(s)" :size="12" :stroke-width="2.75" /><Check v-else :size="12" :stroke-width="2.75" /></span>
        <button type="button" class="bar" :disabled="!heavy(s)" :aria-expanded="!closed[key(s)]" @click="closed[key(s)] = !closed[key(s)]">
          <span class="title">{{ i + (asked ? 2 : 1) }}. {{ title(s) }}</span>
          <span v-for="f in fns(s)" :key="f" class="fn">{{ f }}</span>
          <span v-if="s.detail && s.key !== 'rewrite'" class="detail">{{ s.detail }}</span>
          <span class="flex-1"></span>
          <Badge v-if="s.ms != null && s.status !== 'running'" tone="code">{{ fmtMs(s.ms) }}</Badge>
          <component :is="closed[key(s)] ? ChevronRight : ChevronDown" v-if="heavy(s)" :size="15" :stroke-width="1.75" class="shrink-0" style="color: var(--text-muted);" />
        </button>

        <div v-if="heavy(s) && !closed[key(s)]" class="body">
          <p v-if="s.how" class="how"><span>처리 방식</span>{{ s.how }}</p>
          <template v-if="context(s)">
            <dl class="kv wide">
              <dt>프로필</dt><dd>{{ context(s)!.profile }}<Badge class="ml-1.5" tone="code">{{ context(s)!.model }}</Badge></dd>
              <dt>테이블</dt><dd>{{ context(s)!.tables.join(', ') }}</dd>
              <dt>설명</dt><dd>주석 {{ fmtNum(context(s)!.comments) }}건, Annotation {{ fmtNum(context(s)!.annotations) }}건</dd>
              <dt>Semantic Context</dt><dd>{{ context(s)!.source }}</dd>
            </dl>
            <div class="res">
              <div class="res-head">업무 용어 <b>{{ fmtNum(context(s)!.terms.length) }}건</b></div>
              <div class="scroll short">
                <table><tbody><tr v-for="t in context(s)!.terms" :key="t.term"><td style="width: 30%;">{{ t.term }}</td><td class="clip"><span class="two" :title="t.definition">{{ t.definition }}</span></td></tr></tbody></table>
              </div>
            </div>
            <details v-if="s.prompt" class="all"><summary>DB가 조립한 프롬프트 (showprompt)</summary><SqlBlock class="mt-2" :code="s.prompt" lang="text" label="프롬프트" max-height="320px" /></details>
          </template>
          <SqlBlock v-else-if="s.prompt" :code="s.prompt" lang="text" label="Select AI에 전달한 프롬프트" max-height="230px" />
          <SqlBlock v-if="s.call" :code="s.call" lang="sql" label="Select AI 호출" max-height="220px" />
          <p v-if="s.gist && !s.prompt" class="how"><span>개정 요지</span>{{ s.gist.replace(/^요지: /, '') }}<Badge tone="warm" class="ml-1.5">LLM 작성</Badge></p>
          <p v-if="s.key === 'rewrite' && s.detail" class="quote">{{ s.detail }}</p>
          <div v-if="s.terms?.length" class="terms"><span>검색어</span><i v-for="t in s.terms" :key="t">{{ t }}</i></div>

          <SqlBlock v-if="s.query" :code="s.query.text" :lang="s.query.lang === 'sparql' ? 'sparql' : 'sql'" :label="s.prompt || s.call ? '생성된 SQL' : '실행 쿼리'" :badge="s.query.model" badge-tone="info" max-height="300px">
            <template #actions><button v-if="handed(s)" type="button" class="go" @click="openIn(handed(s))">{{ OPEN_IN[method].label }}<ArrowUpRight :size="13" :stroke-width="1.75" /></button></template>
          </SqlBlock>
          <div v-if="s.query?.binds?.q?.length" class="binds"><span>:q</span><ol><li v-for="(b, k) in s.query.binds.q" :key="k">{{ b }}</li></ol></div>

          <!-- 온톨로지 — 질의마다 SPARQL 과 리턴 결과 -->
          <template v-if="s.queries?.length">
            <div class="tabs">
              <button v-for="q in s.queries" :key="q.key" type="button" :class="{ on: query(s)?.key === q.key }" @click="picked[card] = q.key">{{ q.title }}<b>{{ fmtNum(q.rows.length) }}</b></button>
            </div>
            <template v-if="query(s)">
              <p class="how"><span>처리 방식</span>{{ query(s)!.how }}</p>
              <SqlBlock :code="full ? query(s)!.sql : query(s)!.sparql" :lang="full ? 'sql' : 'sparql'" :label="full ? '실행 쿼리 — SQL(SEM_MATCH)' : '실행 쿼리 — SPARQL'" :elapsed-ms="query(s)!.ms" max-height="320px">
                <template #actions><button type="button" class="go" @click="openIn(query(s)!.sparql, depthOf(query(s)!))">{{ OPEN_IN.ontology.label }}<ArrowUpRight :size="13" :stroke-width="1.75" /></button></template>
              </SqlBlock>
              <button type="button" class="swap" @click="full = !full">{{ full ? 'SPARQL 보기' : 'SQL(SEM_MATCH) 전문 보기' }}</button>
              <div class="res">
                <div class="res-head">리턴 결과 <b>{{ fmtNum(query(s)!.count) }}건</b><span v-if="query(s)!.filter">{{ query(s)!.filter }} <b>{{ fmtNum(query(s)!.rows.length) }}건</b></span></div>
                <div class="scroll">
                  <table>
                    <thead><tr><th v-for="c in query(s)!.columns" :key="c">{{ c }}</th></tr></thead>
                    <tbody>
                      <tr v-for="(row, k) in query(s)!.rows" :key="k">
                        <td v-for="(c, j) in row" :key="j"><button v-if="c.n" type="button" class="ref" @click="emit('open', c.n)">{{ c.t }}</button><template v-else>{{ c.t || '—' }}</template></td>
                      </tr>
                      <tr v-if="!query(s)!.rows.length"><td :colspan="query(s)!.columns.length" class="empty">리턴 결과 없음</td></tr>
                    </tbody>
                  </table>
                </div>
              </div>
            </template>
            <details v-if="s.all?.length" class="all">
              <summary>전체 실행 쿼리 {{ s.all.length }}건</summary>
              <div class="ran"><span v-for="q in s.all" :key="q.key"><em>{{ q.title }}</em><b>{{ fmtNum(q.count) }}건</b><b>{{ fmtMs(q.ms) }}</b></span></div>
            </details>
          </template>

          <!-- 자연어 — LIKE 가 리턴한 행 -->
          <div v-if="s.result?.kind === 'sql'" class="res">
            <div class="res-head">리턴 결과 <b>{{ fmtNum(s.result.count) }}건{{ s.result.more ? ' 이상' : '' }}</b></div>
            <div class="scroll">
              <table>
                <thead><tr><th style="width: 34%;">내규 조항</th><th>본문</th></tr></thead>
                <tbody>
                  <tr v-for="(h, k) in s.result.rows" :key="k">
                    <td><button type="button" class="ref" @click="emit('open', h.node)"><template v-for="(p, j) in parts(h.name, h.terms)" :key="j"><mark v-if="p.hit">{{ p.t }}</mark><template v-else>{{ p.t }}</template></template></button></td>
                    <td class="clip"><template v-for="(p, j) in parts(h.text, h.terms)" :key="j"><mark v-if="p.hit">{{ p.t }}</mark><template v-else>{{ p.t }}</template></template></td>
                  </tr>
                  <tr v-if="!s.result.rows.length"><td colspan="2" class="empty">리턴 결과 없음</td></tr>
                </tbody>
              </table>
            </div>
          </div>

          <!-- 벡터 — 유사도 순위 -->
          <div v-else-if="s.result?.kind === 'vector'" class="res">
            <div class="res-head">리턴 결과 <b>{{ fmtNum(s.result.count) }}개 조</b></div>
            <div class="scroll">
              <table>
                <thead><tr><th class="r">순위</th><th class="r">유사도</th><th style="width: 34%;">내규 조항</th><th>청크</th></tr></thead>
                <tbody>
                  <template v-for="(h, k) in s.result.rows" :key="h.node">
                    <tr v-if="k && !h.given && s.result.rows[k - 1].given"><td colspan="4" class="cut">LLM 입력 범위 — 상위 {{ k }}개 조</td></tr>
                    <tr :class="{ out: !h.given }">
                      <td class="r tabular-nums">{{ h.rank }}</td>
                      <td class="r tabular-nums">{{ h.similarity.toFixed(3) }}</td>
                      <td><button type="button" class="ref" @click="emit('open', h.node)">{{ h.name }}</button></td>
                      <td class="clip">{{ h.text }}</td>
                    </tr>
                  </template>
                </tbody>
              </table>
            </div>
          </div>

          <!-- 벡터 — 개정 대상의 글로 재검색 -->
          <div v-else-if="s.result?.kind === 'next'" class="res">
            <div class="res-head">리턴 결과</div>
            <div class="scroll">
              <table>
                <thead><tr><th style="width: 40%;">검색 기준 조항</th><th>유사 조항</th><th class="r">유사도</th></tr></thead>
                <tbody>
                  <template v-for="g in s.result.rows" :key="g.node">
                    <tr v-for="(x, k) in g.rows" :key="x.node">
                      <td v-if="k === 0" :rowspan="g.rows.length">{{ g.name }}</td>
                      <td><button type="button" class="ref" @click="emit('open', x.node)">{{ x.name }}</button></td>
                      <td class="r tabular-nums">{{ x.similarity.toFixed(3) }}</td>
                    </tr>
                  </template>
                  <tr v-if="!s.result.rows.length"><td colspan="3" class="empty">리턴 결과 없음</td></tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </li>
    </ol>
  </Card>
</template>

<style scoped>
.steps { margin: 0; padding: 0; list-style: none; }
.step { position: relative; padding: 0 0 18px 30px; }
.step::before { content: ''; position: absolute; left: 9px; top: 22px; bottom: 0; width: 2px; background: var(--border-default); }
.step:last-child { padding-bottom: 0; }
.step:last-child::before { display: none; }
.dot { position: absolute; left: 0; top: 3px; display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px; border-radius: 50%; background: var(--accent-positive-soft); color: var(--accent-positive); }
.running .dot { background: transparent; }
.failed .dot { background: var(--accent-negative-soft); color: var(--accent-negative); }
.spin { width: 16px; height: 16px; border-radius: 50%; border: 2px solid var(--accent-primary); border-top-color: transparent; animation: turn 0.8s linear infinite; }
@keyframes turn { to { transform: rotate(360deg); } }
.bar { display: flex; align-items: baseline; gap: 10px; width: 100%; padding: 2px 0; border: none; background: transparent; text-align: left; }
.bar :deep(svg) { align-self: center; }
.title { font-size: 14px; font-weight: 600; color: var(--text-primary); white-space: nowrap; }
.fn { flex-shrink: 0; padding: 1px 7px; border: 1px solid var(--accent-info); border-radius: var(--radius-control); color: var(--accent-info); font-size: 11.5px; font-weight: 500; line-height: 1.5; white-space: nowrap; }
.detail { font-size: 12.5px; color: var(--text-secondary); min-width: 0; }
.body { display: flex; flex-direction: column; gap: 10px; margin-top: 8px; min-width: 0; }
.how { margin: 0; font-size: 13px; line-height: 1.65; color: var(--text-secondary); }
.how > span, .terms > span, .binds > span { margin-right: 8px; font-size: 11.5px; font-weight: 600; color: var(--text-muted); white-space: nowrap; }
.kv { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 5px 10px; margin: 0; padding: 10px 12px; border-radius: var(--radius-control); background: var(--bg-surface); font-size: 13px; line-height: 1.55; }
.kv.wide { grid-template-columns: 118px minmax(0, 1fr); }
.kv dt { font-size: 12px; color: var(--text-muted); line-height: 1.7; }
.kv dd { margin: 0; color: var(--text-primary); }
.quote { margin: 0; padding: 8px 12px; border-left: 3px solid var(--accent-info); border-radius: 0 var(--radius-control) var(--radius-control) 0; background: var(--bg-surface); font-size: 13.5px; line-height: 1.65; color: var(--text-primary); white-space: pre-line; }
.terms { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; }
.terms i { padding: 1px 8px; border-radius: var(--radius-pill); background: var(--accent-warm-soft); color: var(--accent-warm); font-style: normal; font-size: 12px; font-weight: 500; }
.binds { display: flex; font-size: 12.5px; color: var(--text-secondary); line-height: 1.6; }
.binds > span { font-family: var(--font-mono); }
.binds ol { margin: 0; padding-left: 18px; min-width: 0; }
.tabs { display: flex; flex-wrap: wrap; gap: 6px; }
.tabs button { padding: 4px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-secondary); font-size: 12.5px; }
.tabs button b { margin-left: 6px; font-weight: 600; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.tabs button.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
.tabs button.on b { color: inherit; }
.go { display: inline-flex; align-items: center; gap: 3px; padding: 4px 8px; border: none; background: transparent; color: var(--accent-primary); font-size: 12px; white-space: nowrap; }
.swap { align-self: flex-start; margin-top: -4px; padding: 0; border: none; background: transparent; color: var(--accent-primary); font-size: 12px; }
.res { border: 1px solid var(--border-default); border-radius: var(--radius-control); overflow: hidden; }
.res-head { padding: 6px 10px; font-size: 12px; font-weight: 500; color: var(--text-secondary); background: var(--bg-surface); border-bottom: 1px solid var(--border-default); }
.res-head b { margin-left: 4px; color: var(--text-primary); }
.res-head span { margin-left: 10px; padding-left: 10px; border-left: 1px solid var(--border-strong); font-weight: 400; }
.scroll { max-height: 290px; overflow: auto; }
.scroll.short { max-height: 210px; }
.two { display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
th { position: sticky; top: 0; z-index: 1; padding: 6px 10px; text-align: left; font-size: 11.5px; font-weight: 600; color: var(--text-secondary); background: var(--bg-elevated); box-shadow: inset 0 -1px 0 var(--border-default); white-space: nowrap; }
td { padding: 6px 10px; border-bottom: 1px solid var(--border-default); color: var(--text-primary); vertical-align: top; line-height: 1.55; }
tr:last-child td { border-bottom: none; }
.r { text-align: right; white-space: nowrap; }
.clip { color: var(--text-secondary); }
.out td { opacity: 0.55; }
.cut { padding: 4px 10px; text-align: center; font-size: 11.5px; color: var(--accent-info); background: var(--accent-info-soft); }
.empty { text-align: center; color: var(--text-muted); padding: 14px; }
.ref { padding: 0; border: none; background: transparent; color: inherit; text-align: left; font-size: inherit; }
.ref:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
mark { padding: 0 1px; border-radius: 2px; background: var(--accent-warm-soft); color: var(--accent-warm); font-weight: 600; }
.all summary { cursor: pointer; font-size: 12px; color: var(--text-secondary); }
.ran { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 2px 18px; margin-top: 8px; font-size: 12px; color: var(--text-secondary); }
.ran span { display: flex; gap: 8px; }
.ran em { flex: 1; min-width: 0; font-style: normal; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ran b { font-weight: 400; font-family: var(--font-mono); font-size: 11.5px; color: var(--text-muted); }
</style>
