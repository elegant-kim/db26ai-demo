<script setup lang="ts">
/**
 * 「참고-KMS」 — DB성능관리 지식 라이브러리(2026-12-04 다시 만듦).
 * 진단 · 분석 · 튜닝에 쓰는 지식(개념 · 절차 · SQL · 스크립트 · 체크리스트 · 사전 · 용어)을 주제별로 정리해 두고 현장에서 찾아 쓴다.
 * 왼쪽 = 주제 트리, 오른쪽 = 찾기 + 목록 / 항목 / 용어집. 주소: `&topic=<주제>` `&kind=<종류>` `&q=<찾는 말>` `&entry=<항목 코드>` `&part=terms|list|drafts`.
 * 콘텐츠는 저장소 밖 폴더에 있다 — 연결되지 않은 서버(운영)는 안내와 표본만 보여 준다. 정본 app/perf_kms.py.
 * 이 Mac 에서 연 실제 라이브러리는 앱에서 쓰고 고친다(2026-12-04): `&edit=new|<코드>` 편집기 · 빠른 추가(n) · 고치기(e) · 용어집 안에서 용어.
 * 판정 기준(2026-12-06, 5단계) = `&part=criteria&crit=<규칙>` — 2.진단결과의 규칙이 쓰는 선(kms/KmsCriteria). 라이브러리가 없는 서버에서도 코드의 기준을 읽기만으로 본다.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { BookA, ChevronDown, ChevronLeft, ChevronRight, FlaskConical, History, LayoutList, Library, Lock, Pencil, PencilLine, Plus, Scale, Search, X, Zap } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import { errorMessage } from '@/lib/api'
import {
  getKms, getKmsEntry, KIND_HINT, KIND_TONE, pushRecent, recentCodes, searchKms,
  type KmsEntry, type KmsEntryMeta, type KmsIndex, type KmsKind, type KmsPart, type KmsSearch,
} from '@/lib/perfKms'
import KmsEntryView from './kms/KmsEntryView.vue'
import KmsEntryEditor from './kms/KmsEntryEditor.vue'
import KmsQuickAdd from './kms/KmsQuickAdd.vue'
import KmsTermEditor from './kms/KmsTermEditor.vue'
import KmsCriteria from './kms/KmsCriteria.vue'
import { usePerfCriteriaStore } from '@/stores/perfCriteria'

const route = useRoute()
const router = useRouter()

// ── 색인 ───────────────────────────────────────────────────────────────────────────────────────────────
const ix = ref<KmsIndex | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const sample = ref(false)

async function load(asSample: boolean) {
  loading.value = true; error.value = null
  try {
    const d = await getKms(asSample)
    if (!d.success) throw new Error(d.error || '라이브러리를 읽지 못했습니다.')
    ix.value = d; sample.value = asSample
  } catch (e) { error.value = errorMessage(e) } finally { loading.value = false }
}
const critStore = usePerfCriteriaStore()      // 왼쪽 「판정 기준」 의 규칙 수 — 화면은 kms/KmsCriteria 가 다시 읽는다
onMounted(() => { void load(false); void critStore.load() })

const topics = computed(() => ix.value?.topics ?? [])
const entries = computed(() => ix.value?.entries ?? [])
const terms = computed(() => ix.value?.terms ?? [])
const byCode = computed(() => new Map(entries.value.map((e) => [e.code, e])))
const topicName = computed(() => {
  const m = new Map<string, string>()
  for (const t of topics.value) { m.set(t.code, t.name); for (const c of t.children) m.set(c.code, `${t.name} › ${c.name}`) }
  return m
})

// ── 주소가 상태다 — 다른 화면 · 빠른 이동에서 그대로 들어온다 ─────────────────────────────────────────────────
const here = computed(() => route.path === '/perf' && route.query.sub === 'kms')
const qs = (k: string) => (here.value && typeof route.query[k] === 'string' ? (route.query[k] as string) : '')
const entryCode = computed(() => qs('entry'))
const topic = computed(() => qs('topic'))
const kind = computed(() => qs('kind') as KmsKind | '')
const query = computed(() => qs('q'))
const part = computed<KmsPart>(() => (qs('part') === 'terms' ? 'terms' : qs('part') === 'drafts' && !query.value ? 'drafts'
  : qs('part') === 'criteria' && !query.value ? 'criteria'
  : topic.value || kind.value || query.value || qs('part') === 'list' ? 'list' : 'home'))
// 고치기 — 실제 라이브러리를 이 Mac 의 주소로 열었을 때만(서버가 다시 본다)
const editable = computed(() => !!ix.value?.editable && !sample.value)
const editCode = computed(() => (editable.value ? qs('edit') : ''))

function nav(patch: Record<string, string | undefined>, push = false) {
  const next: Record<string, string> = {}
  for (const [k, v] of Object.entries({ ...route.query, ...patch })) if (typeof v === 'string' && v) next[k] = v
  void (push ? router.push({ query: next }) : router.replace({ query: next }))
}
const goHome = () => nav({ part: undefined, topic: undefined, kind: undefined, q: undefined, entry: undefined, edit: undefined, crit: undefined })
const goAll = () => nav({ part: 'list', topic: undefined, kind: undefined, q: undefined, entry: undefined, edit: undefined, crit: undefined })
const goTerms = () => nav({ part: 'terms', topic: undefined, kind: undefined, q: undefined, entry: undefined, edit: undefined, crit: undefined })
const goDrafts = () => nav({ part: 'drafts', topic: undefined, kind: undefined, q: undefined, entry: undefined, edit: undefined, crit: undefined })
const goCriteria = () => nav({ part: 'criteria', topic: undefined, kind: undefined, q: undefined, entry: undefined, edit: undefined, crit: undefined })
const goTopic = (code: string) => nav({ part: undefined, topic: code, kind: undefined, entry: undefined, edit: undefined, crit: undefined })
const goKind = (k: string) => nav({ part: undefined, topic: undefined, kind: k, q: undefined, entry: undefined, edit: undefined, crit: undefined })
const setKind = (k: string) => nav({ kind: k || undefined })
const openEntry = (code: string) => nav({ entry: code, edit: undefined }, true)
const closeEntry = () => nav({ entry: undefined })

// ── 왼쪽 주제 트리 ──────────────────────────────────────────────────────────────────────────────────────
const open = ref(new Set<string>())
function toggle(code: string) { const s = new Set(open.value); if (s.has(code)) s.delete(code); else s.add(code); open.value = s }
function pickGroup(code: string, hasKids: boolean) { if (hasKids && !open.value.has(code)) toggle(code); goTopic(code) }
watch([topic, topics], () => {
  const g = topics.value.find((t) => t.code === topic.value || t.children.some((c) => c.code === topic.value))
  if (g && !open.value.has(g.code)) toggle(g.code)
}, { immediate: true })

// ── 찾기(본문까지 — 서버) ─────────────────────────────────────────────────────────────────────────────────
const qInput = ref('')
const found = ref<KmsSearch | null>(null)
const searching = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined
let seq = 0
watch(query, (v) => { if (v !== qInput.value.trim()) qInput.value = v }, { immediate: true })
function onType() {
  clearTimeout(timer)
  timer = setTimeout(() => {
    const v = qInput.value.trim()
    if ((part.value === 'terms' || part.value === 'criteria') && !entryCode.value && !editCode.value) return   // 용어집 · 판정 기준은 이 자리에서 바로 거른다
    nav({ q: v || undefined, entry: undefined, edit: undefined })
  }, 250)
}
function clearQ() { qInput.value = ''; if (query.value) nav({ q: undefined }) }
// 용어집 · 판정 기준에서 거르던 말은 다른 보기로 넘어가면 지운다(주소에 없는 말이라 따라가지 않는다)
watch(part, () => { if (!query.value) qInput.value = '' })
watch([query, sample, ix], async () => {
  const v = query.value
  if (!ix.value?.connected || v.length < 2) { found.value = null; return }
  const my = ++seq
  searching.value = true
  try { const r = await searchKms(v, sample.value); if (my === seq) found.value = r } catch (e) { if (my === seq) { found.value = null; error.value = errorMessage(e) } } finally { if (my === seq) searching.value = false }
}, { immediate: true })

// ── 목록 ───────────────────────────────────────────────────────────────────────────────────────────────
const inTopic = (e: KmsEntryMeta) => !topic.value || e.topic === topic.value || e.group === topic.value
const base = computed<KmsEntryMeta[]>(() => (query.value.length >= 2 ? found.value?.entries ?? []
  : part.value === 'drafts' ? entries.value.filter((e) => e.draft) : entries.value))
const scoped = computed(() => base.value.filter(inTopic))
const kindCount = computed(() => { const m: Record<string, number> = {}; for (const e of scoped.value) m[e.kind] = (m[e.kind] ?? 0) + 1; return m })
const list = computed(() => scoped.value.filter((e) => !kind.value || e.kind === kind.value))
const PAGE = 120
const shown = ref(PAGE)
watch([topic, kind, query], () => { shown.value = PAGE })
const listTitle = computed(() => (query.value ? `"${query.value}" 찾은 결과`
  : part.value === 'drafts' ? '초안 — 정리할 항목'
  : topic.value ? topicName.value.get(topic.value) ?? topic.value
  : kind.value ? `${kind.value} 모음 — 모든 주제` : '전체 항목'))

// 단축키 — `/` 찾기 · `n` 빠른 추가 · `e` 이 항목 고치기 (다른 입력 칸에 있을 때 · 다른 화면일 때는 무시. 페이지가 KeepAlive 라 화면을 떠나도 듣고 있다)
const findInput = ref<HTMLInputElement | null>(null)
function onKey(e: KeyboardEvent) {
  if (!here.value || e.metaKey || e.ctrlKey || e.altKey || quickOpen.value) return
  const t = e.target as HTMLElement | null
  if (t && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName))) return
  if (e.key === '/') { e.preventDefault(); findInput.value?.focus() } else if (e.key === 'n' && editable.value && !editCode.value) { e.preventDefault(); quickOpen.value = true } else if (e.key === 'e' && editable.value && !editCode.value && doc.value && doc.value.code === entryCode.value) { e.preventDefault(); editEntry(doc.value.code) }
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
const foundTerms = computed(() => (query.value.length >= 2 && !topic.value && !kind.value ? found.value?.terms ?? [] : []))

// ── 용어집 ─────────────────────────────────────────────────────────────────────────────────────────────
const termList = computed(() => {
  const k = qInput.value.trim().toLowerCase()
  return k ? terms.value.filter((t) => [t.term, ...t.aliases, t.def].some((s) => s.toLowerCase().includes(k))) : terms.value
})

// ── 항목 한 건 ──────────────────────────────────────────────────────────────────────────────────────────
const doc = ref<KmsEntry | null>(null)
const docLoading = ref(false)
const docError = ref<string | null>(null)
const recent = ref<string[]>(recentCodes())
watch([entryCode, ix, sample], async () => {
  const code = entryCode.value
  if (!code || !ix.value?.connected) { doc.value = null; docError.value = null; return }
  if (doc.value?.code === code) return
  docLoading.value = true; docError.value = null
  try {
    const d = await getKmsEntry(code, sample.value)
    if (entryCode.value !== code) return
    doc.value = d
    if (!sample.value) recent.value = pushRecent(code)
    window.scrollTo({ top: 0 })
  } catch (e) { doc.value = null; docError.value = errorMessage(e, '항목을 읽지 못했습니다.') } finally { docLoading.value = false }
}, { immediate: true })
const recentEntries = computed(() => recent.value.map((c) => byCode.value.get(c)).filter((e): e is KmsEntryMeta => !!e).slice(0, 8))

// ── 쓰고 고치기 ────────────────────────────────────────────────────────────────────────────────────────
const quickOpen = ref(false)
const leafTopic = computed(() => (topics.value.some((t) => t.children.some((c) => c.code === topic.value) || (!t.children.length && t.code === topic.value)) ? topic.value : ''))
const newEntry = () => nav({ edit: 'new' }, true)
const editEntry = (code: string) => nav({ edit: code }, true)
const cancelEdit = () => nav({ edit: undefined })
async function refresh() { doc.value = null; await load(false) }
async function onSaved(code: string) { await refresh(); nav({ edit: undefined, entry: code, part: undefined, q: undefined }) }
async function onDeleted(topicCode: string) { await refresh(); nav({ edit: undefined, entry: undefined, q: undefined, part: undefined, topic: topicCode || undefined }) }
async function onQuickSaved(code: string) { quickOpen.value = false; await refresh(); nav({ edit: undefined, entry: code }, true) }
const termEdit = ref<string | null>(null)     // 고치는 용어 이름 · '+' = 새 용어
async function onTermDone() { termEdit.value = null; await load(false) }
</script>

<template>
  <div class="flex flex-col gap-4">
    <LoadingBlock v-if="loading && !ix" label="지식 라이브러리를 읽는 중…" />
    <div v-else-if="error && !ix" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ error }}</div>

    <Card v-else-if="ix && !ix.connected && part !== 'criteria'" title="이 서버에는 지식 라이브러리가 연결되어 있지 않습니다" :icon="Lock">
      <p class="text-sm m-0" style="color: var(--text-secondary); line-height: 1.6;">
        {{ ix.reason }}
        <span style="color: var(--text-muted);">라이브러리의 글은 공개 저장소 밖 폴더에 있고, 그 폴더를 가리키는 설정(<span class="font-mono">KMS_DIR</span>)이 있는 곳에서 읽습니다. 네트워크가 없어도 열립니다.</span>
      </p>
      <div class="mt-3 flex gap-2 flex-wrap">
        <Button variant="secondary" size="sm" :busy="loading" @click="load(true)"><FlaskConical :size="14" class="mr-1 inline" />표본으로 화면 보기</Button>
        <Button variant="secondary" size="sm" title="2.진단결과의 규칙이 쓰는 선 — 이 서버는 코드의 기본으로 판정한다" @click="goCriteria"><Scale :size="14" class="mr-1 inline" />판정 기준 보기</Button>
      </div>
    </Card>

    <!-- 라이브러리가 없는 서버의 판정 기준 = 코드의 기본(읽기만) -->
    <template v-else-if="ix && !ix.connected">
      <div><Button variant="ghost" size="sm" @click="goHome"><ChevronLeft :size="14" />지식 라이브러리 안내로</Button></div>
      <KmsCriteria :entries="[]" />
    </template>

    <template v-else-if="ix">
      <div v-if="sample" class="flex items-center gap-2 flex-wrap text-sm">
        <Badge tone="warm">표본</Badge><span style="color: var(--text-secondary);">화면을 보기 위한 몇 건입니다. 실제 라이브러리는 Mac 에서 띄운 앱에서 열립니다.</span>
        <Button variant="ghost" size="sm" @click="load(false)">표본 닫기</Button>
      </div>

      <div class="kms">
        <!-- 왼쪽: 보기 + 주제 트리 -->
        <aside class="side">
          <nav class="flex flex-col gap-0.5">
            <button type="button" class="row" :class="{ on: part === 'home' && !entryCode }" @click="goHome"><Library :size="15" /><span class="grow">주제별</span></button>
            <button type="button" class="row" :class="{ on: part === 'list' && !topic && !kind && !query && !entryCode }" @click="goAll"><LayoutList :size="15" /><span class="grow">전체 항목</span><span class="n">{{ ix.summary?.entries ?? 0 }}</span></button>
            <button type="button" class="row" :class="{ on: part === 'terms' && !entryCode }" @click="goTerms"><BookA :size="15" /><span class="grow">용어집</span><span class="n">{{ ix.summary?.terms ?? 0 }}</span></button>
            <button v-if="ix.summary?.drafts" type="button" class="row" :class="{ on: part === 'drafts' && !entryCode && !editCode }" title="빠른 추가로 넣고 아직 정리하지 않은 항목" @click="goDrafts"><PencilLine :size="15" /><span class="grow">초안</span><span class="n">{{ ix.summary.drafts }}</span></button>
            <button type="button" class="row" :class="{ on: part === 'criteria' && !entryCode && !editCode }" title="2.진단결과의 규칙이 쓰는 선 — 받은 자료에서 온 기준은 여기에 둔다" @click="goCriteria"><Scale :size="15" /><span class="grow">판정 기준</span><span v-if="critStore.view" class="n">{{ critStore.view.counts.rules }}</span></button>
          </nav>
          <div class="sep">유형</div>
          <nav class="flex flex-col gap-0.5">
            <button v-for="k in ix.kinds" :key="k.name" type="button" class="row" :class="{ on: kind === k.name && !topic && !query && !entryCode, dim: !k.count }" :title="KIND_HINT[k.name]" @click="goKind(k.name)">
              <span class="dot" :data-tone="KIND_TONE[k.name]" /><span class="grow">{{ k.name }}</span><span class="n">{{ k.count }}</span>
            </button>
          </nav>
          <div class="sep">주제</div>
          <nav class="flex flex-col gap-0.5">
            <template v-for="t in topics" :key="t.code">
              <div class="row" :class="{ on: topic === t.code, dim: !t.count }">
                <button v-if="t.children.length" type="button" class="tw" :title="open.has(t.code) ? '접기' : '펼치기'" @click="toggle(t.code)"><component :is="open.has(t.code) ? ChevronDown : ChevronRight" :size="14" /></button>
                <span v-else class="tw" />
                <button type="button" class="grow text-left truncate" @click="pickGroup(t.code, t.children.length > 0)">{{ t.name }}</button>
                <span class="n">{{ t.count }}</span>
              </div>
              <template v-if="open.has(t.code)">
                <button v-for="c in t.children" :key="c.code" type="button" class="row sub" :class="{ on: topic === c.code, dim: !c.count }" :title="c.desc" @click="goTopic(c.code)">
                  <span class="grow text-left truncate">{{ c.name }}</span><span class="n">{{ c.count }}</span>
                </button>
              </template>
            </template>
          </nav>
        </aside>

        <!-- 오른쪽 -->
        <div class="flex flex-col gap-4 min-w-0">
          <div class="flex items-center gap-2">
          <label class="find grow">
            <Search :size="16" style="color: var(--text-muted);" />
            <input ref="findInput" v-model="qInput" type="search" :placeholder="part === 'terms' && !entryCode ? '용어 찾기 — 이름 · 다른 이름 · 뜻' : part === 'criteria' && !entryCode ? '판정 기준 찾기 — 규칙 이름 · 잰 것 · 이벤트 이름' : '찾기 — 이벤트 이름 · 뷰 · ORA 번호 · 낱말 (본문까지 찾는다. 띄어 쓰면 모두 들어 있는 것)'" @input="onType" @keydown.enter="onType" />
            <button v-if="qInput" type="button" title="지우기" @click="clearQ"><X :size="15" style="color: var(--text-muted);" /></button>
            <kbd v-else class="key" title="어디서나 / 를 누르면 여기로 온다">/</kbd>
          </label>
          <template v-if="editable">
            <Button variant="secondary" size="sm" title="붙여 넣고 바로 초안으로 (n)" @click="quickOpen = true"><Zap :size="14" />빠른 추가</Button>
            <Button variant="secondary" size="sm" title="새 항목 쓰기" @click="newEntry"><Plus :size="14" />새 항목</Button>
          </template>
          </div>

          <!-- 항목 쓰기 · 고치기 -->
          <Card v-if="editCode">
            <KmsEntryEditor :code="editCode === 'new' ? '' : editCode" :ix="ix" :preset-topic="leafTopic" :preset-kind="kind" @saved="onSaved" @deleted="onDeleted" @cancel="cancelEdit" />
          </Card>

          <!-- 항목 한 건 -->
          <template v-else-if="entryCode">
            <LoadingBlock v-if="docLoading && !doc" label="항목을 읽는 중…" compact />
            <div v-else-if="docError" class="flex flex-col gap-2 items-start">
              <div class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ docError }}</div>
              <Button variant="secondary" size="sm" @click="closeEntry">목록으로</Button>
            </div>
            <Card v-else-if="doc"><KmsEntryView :entry="doc" :editable="editable" @back="closeEntry" @open="openEntry" @topic="goTopic" @edit="editEntry(doc.code)" /></Card>
          </template>

          <!-- 용어집 -->
          <Card v-else-if="part === 'terms'" title="용어집" :subtitle="`${termList.length}개` + (qInput.trim() ? ` / ${terms.length}` : '')" :icon="BookA">
            <template v-if="editable" #actions>
              <Button variant="secondary" size="sm" :disabled="termEdit === '+'" @click="termEdit = '+'"><Plus :size="14" />용어 더하기</Button>
            </template>
            <KmsTermEditor v-if="termEdit === '+'" :term="null" :ix="ix" class="mb-3" @saved="onTermDone" @stale="onTermDone" @cancel="termEdit = null" />
            <EmptyState v-if="!termList.length" :icon="BookA" title="맞는 용어가 없습니다" compact />
            <dl v-else class="m-0 flex flex-col">
              <div v-for="(t, i) in termList" :key="t.term" class="py-2.5 term" :style="{ borderTop: i ? '1px solid var(--border-default)' : 'none' }">
                <KmsTermEditor v-if="termEdit === t.term" :term="t" :ix="ix" @saved="onTermDone" @deleted="onTermDone" @stale="onTermDone" @cancel="termEdit = null" />
                <template v-else>
                <dt class="flex items-center gap-2 flex-wrap">
                  <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ t.term }}</span>
                  <span v-for="a in t.aliases" :key="a" class="alias">{{ a }}</span>
                  <span class="grow" />
                  <button v-if="t.topic" type="button" class="text-xs lnk" @click="goTopic(t.topic)">{{ t.topic_name }}</button>
                  <button v-if="editable" type="button" class="tedit" title="이 용어 고치기" @click="termEdit = t.term"><Pencil :size="13" /></button>
                </dt>
                <dd class="m-0 mt-1 text-sm" style="color: var(--text-secondary); line-height: 1.6;">
                  {{ t.def }}
                  <button v-for="c in t.see" :key="c" type="button" class="see" @click="openEntry(c)">{{ byCode.get(c)?.title ?? c }} →</button>
                </dd>
                </template>
              </div>
            </dl>
          </Card>

          <!-- 판정 기준 -->
          <KmsCriteria v-else-if="part === 'criteria'" :entries="entries" :q="qInput" :locked="sample" @open="openEntry" />

          <!-- 주제별(처음 화면) -->
          <template v-else-if="part === 'home'">
            <div class="grid gap-2 grid-cols-2 md:grid-cols-3 xl:grid-cols-6">
              <button v-for="k in ix.kinds" :key="k.name" type="button" class="ktile" :class="{ dim: !k.count }" @click="goKind(k.name)">
                <div class="flex items-center justify-between gap-2"><Badge :tone="KIND_TONE[k.name]">{{ k.name }}</Badge><span class="text-lg font-semibold tabular-nums" style="color: var(--text-primary);">{{ k.count }}</span></div>
                <div class="text-xs mt-1.5" style="color: var(--text-muted); line-height: 1.45;">{{ KIND_HINT[k.name] }}</div>
              </button>
            </div>
            <Card v-if="recentEntries.length" title="최근 본 항목" :icon="History" compact>
              <div class="flex flex-wrap gap-1.5">
                <button v-for="e in recentEntries" :key="e.code" type="button" class="recent" @click="openEntry(e.code)"><span class="kcode">{{ e.code }}</span>{{ e.title }}</button>
              </div>
            </Card>
            <div class="grid gap-3 md:grid-cols-2">
              <section v-for="t in topics" :key="t.code" class="grp">
                <button type="button" class="grp-h" @click="pickGroup(t.code, t.children.length > 0)">
                  <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ t.name }}</span><span class="n">{{ t.count }}</span>
                </button>
                <p class="m-0 text-xs" style="color: var(--text-muted); line-height: 1.5;">{{ t.desc }}</p>
                <div class="flex flex-wrap gap-1 mt-2">
                  <button v-for="c in t.children" :key="c.code" type="button" class="leaf" :class="{ dim: !c.count }" :title="c.desc" @click="goTopic(c.code)">{{ c.name }}<span class="n">{{ c.count }}</span></button>
                </div>
              </section>
            </div>
            <p class="m-0 text-xs" style="color: var(--text-muted);">항목 {{ ix.summary?.entries }} · 용어 {{ ix.summary?.terms }} · 마지막으로 고친 날 {{ ix.summary?.updated || '—' }}</p>
          </template>

          <!-- 목록 -->
          <template v-else>
            <div class="flex items-center gap-1.5 flex-wrap">
              <span class="text-sm font-semibold mr-1" style="color: var(--text-primary);">{{ listTitle }}</span>
              <span class="text-xs mr-2" style="color: var(--text-muted);">{{ searching ? '찾는 중…' : `${list.length}건` }}</span>
              <button type="button" class="kind" :class="{ on: !kind }" @click="setKind('')">전체</button>
              <button v-for="k in ix.kinds" :key="k.name" type="button" class="kind" :class="{ on: kind === k.name, dim: !kindCount[k.name] }" :title="KIND_HINT[k.name]" @click="setKind(kind === k.name ? '' : k.name)">
                {{ k.name }}<span class="n">{{ kindCount[k.name] ?? 0 }}</span>
              </button>
              <span class="grow" />
              <button v-if="topic && query" type="button" class="text-xs lnk" @click="nav({ topic: undefined })">모든 주제에서 찾기</button>
            </div>

            <p v-if="query && query.length < 2" class="m-0 text-sm" style="color: var(--text-muted);">두 글자 이상 넣으면 본문까지 찾습니다.</p>

            <div v-if="foundTerms.length" class="tbox">
              <div class="text-xs font-semibold mb-1" style="color: var(--text-muted);">용어</div>
              <div v-for="t in foundTerms.slice(0, 5)" :key="t.term" class="text-sm" style="line-height: 1.6;">
                <span class="font-semibold" style="color: var(--text-primary);">{{ t.term }}</span>
                <span v-if="t.aliases.length" class="text-xs ml-1" style="color: var(--text-muted);">({{ t.aliases.join(' · ') }})</span>
                <span style="color: var(--text-secondary);"> — {{ t.def }}</span>
              </div>
            </div>

            <EmptyState v-if="!list.length && !searching" :icon="Search" :title="query ? '찾은 항목이 없습니다' : part === 'drafts' ? '정리할 초안이 없습니다' : '이 주제에는 아직 항목이 없습니다'" :desc="query ? '낱말을 줄이거나 영어 이름(이벤트 · 뷰)으로 찾아 보세요.' : ''" compact />
            <ul v-else class="m-0 p-0 list-none flex flex-col items">
              <li v-for="e in list.slice(0, shown)" :key="e.code">
                <button type="button" class="item" @click="openEntry(e.code)">
                  <div class="flex items-center gap-2 flex-wrap">
                    <span class="kcode">{{ e.code }}</span>
                    <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ e.title }}</span>
                    <Badge v-if="e.draft" tone="warm">초안</Badge>
                    <Badge :tone="KIND_TONE[e.kind]">{{ e.kind }}</Badge>
                    <span class="grow" />
                    <span v-if="!topic || topic === e.group" class="text-xs" style="color: var(--text-muted);">{{ topic ? e.topic_name : `${e.group_name} › ${e.topic_name}` }}</span>
                  </div>
                  <p v-if="e.summary" class="m-0 mt-1 text-sm sum">{{ e.summary }}</p>
                  <p v-else-if="e.draft" class="m-0 mt-1 text-xs" style="color: var(--text-muted);">정리 전 — 요약 · 기준 버전을 채우고 초안을 끄면 정식 항목이 됩니다</p>
                  <p v-if="e.snippet" class="m-0 mt-1 text-xs snip">{{ e.snippet }}</p>
                </button>
              </li>
            </ul>
            <div v-if="list.length > shown"><Button variant="secondary" size="sm" @click="shown += PAGE">더 보기 ({{ list.length - shown }}건 남음)</Button></div>
          </template>
        </div>
      </div>

      <KmsQuickAdd v-if="editable" :open="quickOpen" :ix="ix" :topic="leafTopic" @close="quickOpen = false" @saved="onQuickSaved" />

      <details v-if="ix.problems?.length" class="text-sm px-3 py-2 rounded-md" style="background: var(--accent-warm-soft); color: var(--text-primary);">
        <summary class="cursor-pointer">라이브러리 파일에 어긋난 것이 {{ ix.problems.length }}건 있습니다 — 그 항목은 빠졌거나 연결이 끊겨 있습니다</summary>
        <ul class="m-0 mt-1 pl-5"><li v-for="p in ix.problems" :key="p">{{ p }}</li></ul>
      </details>
    </template>
  </div>
</template>

<style scoped>
.kms { display: grid; grid-template-columns: 248px minmax(0, 1fr); gap: 20px; align-items: start; }
@media (max-width: 900px) { .kms { grid-template-columns: 1fr; } }
.side { position: sticky; top: 72px; max-height: calc(100vh - 92px); overflow-y: auto; padding: 10px; border-radius: 10px; background: var(--bg-card); border: 1px solid var(--border-default); }
@media (max-width: 900px) { .side { position: static; max-height: 260px; } }
.row { display: flex; align-items: center; gap: 6px; width: 100%; padding: 5px 8px; border-radius: 6px; font-size: 13px; color: var(--text-secondary); text-align: left; }
.row:hover { background: var(--bg-surface); color: var(--text-primary); }
.row.on { background: var(--accent-primary-soft); color: var(--accent-primary); font-weight: 600; }
.row.sub { padding-left: 30px; font-size: 12.5px; }
.row.dim { opacity: 0.55; }
.tw { width: 16px; height: 16px; display: inline-flex; align-items: center; justify-content: center; flex: none; color: var(--text-muted); }
.n { font-size: 11px; font-variant-numeric: tabular-nums; color: var(--text-muted); margin-left: 4px; }
.row.on .n { color: var(--accent-primary); }
.sep { margin: 10px 8px 4px; font-size: 11px; font-weight: 600; color: var(--text-muted); letter-spacing: 0.04em; }
.find { display: flex; align-items: center; gap: 8px; padding: 9px 12px; border-radius: 8px; background: var(--bg-card); border: 1px solid var(--border-strong, var(--border-default)); }
.find:focus-within { border-color: var(--accent-primary); }
.find input { flex: 1; min-width: 0; background: transparent; border: 0; outline: none; font-size: 14px; color: var(--text-primary); }
.find input::-webkit-search-cancel-button { display: none; }
.kcode { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 11px; font-weight: 500; padding: 2px 6px; border-radius: 4px; background: var(--accent-primary-soft); color: var(--accent-primary); white-space: nowrap; }
.kind { display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px; font-size: 12px; color: var(--text-secondary); background: var(--bg-card); border: 1px solid var(--border-default); }
.kind:hover { color: var(--text-primary); }
.kind.on { background: var(--accent-primary-soft); color: var(--accent-primary); border-color: transparent; font-weight: 600; }
.kind.dim { opacity: 0.5; }
.kind.on .n { color: var(--accent-primary); }
.items { background: var(--bg-card); border: 1px solid var(--border-default); border-radius: 10px; overflow: hidden; }
.items li + li { border-top: 1px solid var(--border-default); }
.item { display: block; width: 100%; text-align: left; padding: 11px 14px; }
.item:hover { background: var(--bg-surface); }
.sum { color: var(--text-secondary); line-height: 1.55; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.snip { color: var(--text-muted); font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); line-height: 1.5; word-break: break-all; }
.tbox { padding: 10px 14px; border-radius: 8px; background: var(--bg-surface); border: 1px solid var(--border-default); }
.grp { padding: 12px 14px; border-radius: 10px; background: var(--bg-card); border: 1px solid var(--border-default); }
.grp-h { display: flex; align-items: baseline; gap: 4px; margin-bottom: 2px; }
.grp-h:hover span:first-child { color: var(--accent-primary) !important; }
.leaf { display: inline-flex; align-items: center; padding: 3px 8px; border-radius: 6px; font-size: 12px; color: var(--text-secondary); background: var(--bg-surface); }
.leaf:hover { color: var(--accent-primary); }
.leaf.dim { opacity: 0.5; }
.recent { display: inline-flex; align-items: center; gap: 6px; padding: 4px 8px; border-radius: 6px; font-size: 13px; color: var(--text-primary); background: var(--bg-surface); max-width: 100%; }
.recent:hover { color: var(--accent-primary); }
.alias { font-size: 11px; padding: 1px 6px; border-radius: 4px; background: var(--bg-surface); color: var(--text-muted); }
.lnk { color: var(--text-muted); }
.lnk:hover { color: var(--accent-primary); text-decoration: underline; }
.see { margin-left: 8px; font-size: 12px; color: var(--accent-primary); }
.tedit { display: inline-flex; padding: 3px; border-radius: 4px; color: var(--text-muted); opacity: 0; }
.term:hover .tedit, .tedit:focus-visible { opacity: 1; }
.tedit:hover { color: var(--accent-primary); background: var(--bg-surface); }
.see:hover { text-decoration: underline; }
.ktile { text-align: left; padding: 10px 12px; border-radius: 10px; background: var(--bg-card); border: 1px solid var(--border-default); }
.ktile:hover { border-color: var(--accent-primary); }
.ktile.dim { opacity: 0.55; }
.dot { width: 8px; height: 8px; border-radius: 999px; flex: none; margin: 0 4px 0 4px; background: var(--text-muted); }
.dot[data-tone='primary'] { background: var(--accent-primary); }
.dot[data-tone='info'] { background: var(--accent-info); }
.dot[data-tone='positive'] { background: var(--accent-positive); }
.dot[data-tone='warm'] { background: var(--accent-warm); }
.dot[data-tone='code'] { background: var(--text-secondary); }
.key { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 11px; line-height: 1; padding: 3px 6px; border-radius: 4px; color: var(--text-muted); border: 1px solid var(--border-default); background: var(--bg-surface); }
</style>
