<script setup lang="ts">
/**
 * 「참고-KMS」 — 받은 참고 자료가 앱의 어디에 쓰이는지와 지식 문서(2026-12-04).
 * 안쪽 나눔 `?part=use|materials|docs`: 자료 쓰임(앱의 자리마다 어느 자료에서 무엇을 가져왔나) · 자료 목록(자료마다 어디에 쓰이나) · 지식 문서(`&doc=`).
 * 콘텐츠는 저장소 밖 폴더에 있다 — 연결되지 않은 서버(운영)는 안내와 지어낸 표본만 보여 준다. 정본 app/perf_kms.py.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, BookOpen, ChevronDown, ChevronRight, FileText, FlaskConical, Files, Lock, Search, Waypoints } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Segmented from '@/components/demo/Segmented.vue'
import { useSubTab } from '@/composables/useSubTab'
import { errorMessage } from '@/lib/api'
import { renderMarkdown } from '@/lib/markdown'
import { PERF_TABS } from '@/lib/perf'
import {
  getKms, getKmsDoc, STATE_HINT, STATE_ORDER, STATE_TONE, verifiedTone,
  type KmsDoc, type KmsIndex, type KmsMaterial, type KmsPart, type KmsState, type KmsUse,
} from '@/lib/perfKms'
import PerfPlanned from './PerfPlanned.vue'

const route = useRoute()
const router = useRouter()
const { sub: part, set: setPart } = useSubTab<KmsPart>(['use', 'materials', 'docs'], 'use', 'part')
const PARTS = [
  { value: 'use', label: '자료 쓰임', hint: '앱의 자리마다 — 어느 자료에서 무엇을 가져왔나' },
  { value: 'materials', label: '자료 목록', hint: '자료마다 — 어디에 쓰이나, 안 쓰면 왜' },
  { value: 'docs', label: '지식 문서', hint: '자료에서 뽑아 정리한 글 — 출처 · 기준 버전 · 검증 상태' },
]

const ix = ref<KmsIndex | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const sample = ref(false)

async function load(asSample: boolean) {
  loading.value = true; error.value = null
  try {
    const d = await getKms(asSample)
    if (!d.success) throw new Error(d.error || '색인을 읽지 못했습니다.')
    ix.value = d; sample.value = asSample
  } catch (e) { error.value = errorMessage(e) } finally { loading.value = false }
}
onMounted(() => { void load(false) })

const uses = computed(() => ix.value?.uses ?? [])
const materials = computed(() => ix.value?.materials ?? [])
const docs = computed(() => ix.value?.docs ?? [])
const matBy = computed(() => new Map(materials.value.map((m) => [m.id, m])))
const useBy = computed(() => new Map(uses.value.map((u) => [u.id, u])))
const docBy = computed(() => new Map(docs.value.map((d) => [d.id, d])))
const byState = computed(() => ix.value?.summary?.by_state)
const stateLabel = (s: KmsState) => ({ done: '반영됨', next: '다음 단계', plan: '예정', later: '미룸', none: '쓰지 않음' })[s]

// ── 자료 쓰임: 서브탭(앱의 영역)마다 묶는다 ─────────────────────────────────────────────────────────────────
const areas = computed(() => PERF_TABS.map((t) => ({ tab: t, uses: uses.value.filter((u) => u.area === t.id) })).filter((a) => a.uses.length))
const open = ref<Set<string>>(new Set())
function toggle(id: string) { const s = new Set(open.value); if (s.has(id)) s.delete(id); else s.add(id); open.value = s }
const useMaterials = (u: KmsUse) => u.materials.map((x) => ({ m: matBy.value.get(x.id)!, what: x.what })).filter((x) => x.m)
function go(link: string) { void router.push(link) }

// ── 자료 목록: 상태 · 묶음 · 찾기 ────────────────────────────────────────────────────────────────────────
const fState = ref<KmsState | 'all'>('all')
const fGroup = ref('all')
const q = ref('')
const stateOptions = computed(() => [
  { value: 'all', label: `전체 ${materials.value.length}` },
  ...STATE_ORDER.map((s) => ({ value: s, label: `${stateLabel(s)} ${byState.value?.[s] ?? 0}` })),
])
const groups = computed(() => Object.entries(ix.value?.summary?.groups ?? {}).sort((a, b) => b[1] - a[1]))
const shown = computed(() => {
  const needle = q.value.trim().toLowerCase()
  return materials.value.filter((m) =>
    (fState.value === 'all' || m.state === fState.value)
    && (fGroup.value === 'all' || m.group.split('/')[0] === fGroup.value)
    && (!needle || `${m.name} ${m.group} ${m.note} ${m.basis}`.toLowerCase().includes(needle)))
})
function showState(s: KmsState) { fState.value = s; fGroup.value = 'all'; q.value = ''; setPart('materials') }
const useName = (id: string) => useBy.value.get(id)?.name ?? id
const useState = (id: string) => useBy.value.get(id)?.state ?? 'plan'

// ── 지식 문서 ───────────────────────────────────────────────────────────────────────────────────────────
const docId = ref('')
const doc = ref<KmsDoc | null>(null)
const docLoading = ref(false)
const docError = ref<string | null>(null)
async function openDoc(id: string) {
  docId.value = id
  if (part.value !== 'docs') setPart('docs')
  void router.replace({ query: { ...route.query, part: 'docs', doc: id } })
  docLoading.value = true; docError.value = null
  try {
    const d = await getKmsDoc(id, sample.value)
    if (!d.success) throw new Error(d.error || '문서를 찾을 수 없습니다.')
    doc.value = d
  } catch (e) { docError.value = errorMessage(e); doc.value = null } finally { docLoading.value = false }
}
// 색인이 온 뒤 — 주소의 문서(`&doc=`) 또는 첫 문서를 연다
watch([docs, part], () => {
  if (part.value !== 'docs' || !docs.value.length) return
  const want = String(route.query.doc ?? '')
  const id = docBy.value.has(want) ? want : docBy.value.has(docId.value) ? docId.value : docs.value[0].id
  if (id !== doc.value?.id) void openDoc(id)
}, { immediate: true })
const sourceNames = (ids: string[]) => ids.map((i) => matBy.value.get(i)?.name ?? i)
/** 본문 첫 줄의 제목(# …)은 카드 제목과 겹쳐 뺀다 */
const body = computed(() => (doc.value?.content ?? '').replace(/^\s*# [^\n]*\n+/, ''))
</script>

<template>
  <div class="flex flex-col gap-5">
    <LoadingBlock v-if="loading && !ix" label="KMS 색인을 읽는 중…" />
    <div v-else-if="error" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ error }}</div>

    <!-- 콘텐츠가 연결되지 않은 서버 -->
    <Card v-else-if="ix && !ix.connected" title="KMS 콘텐츠가 연결되지 않았습니다" :icon="Lock">
      <p class="text-sm m-0" style="color: var(--text-secondary); line-height: 1.6;">
        {{ ix.reason }}
        <span style="color: var(--text-muted);">참고 자료와 지식 문서는 공개 저장소 밖 폴더에 있고, 그 폴더를 가리키는 설정(<span class="font-mono">KMS_DIR</span>)이 있는 곳에서만 읽습니다.</span>
      </p>
      <div class="mt-3"><Button variant="secondary" size="sm" :busy="loading" @click="load(true)"><FlaskConical :size="14" class="mr-1 inline" />표본으로 화면 보기</Button></div>
    </Card>

    <template v-else-if="ix">
      <div class="flex items-center gap-2 flex-wrap">
        <Segmented :options="PARTS" :model-value="part" @update:model-value="(v: string) => setPart(v as KmsPart)" />
        <span class="grow" />
        <Badge v-if="ix.sample" tone="warm">표본 — 지어낸 목록</Badge>
        <span v-else-if="ix.generated" class="text-xs" style="color: var(--text-muted);">색인 {{ ix.generated }}</span>
        <Button v-if="ix.sample" variant="ghost" size="sm" @click="load(false)">표본 닫기</Button>
      </div>

      <div v-if="ix.problems?.length" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
        <b>콘텐츠에서 어긋난 곳 {{ ix.problems.length }}건</b>
        <ul class="m-0 mt-1 pl-5"><li v-for="p in ix.problems" :key="p">{{ p }}</li></ul>
      </div>

      <!-- 상태별 자료 수 — 누르면 자료 목록이 그 상태로 걸러진다 -->
      <div v-if="part !== 'docs'" class="grid gap-3 grid-cols-2 md:grid-cols-5">
        <button v-for="s in STATE_ORDER" :key="s" type="button" class="tile text-left" :class="{ on: part === 'materials' && fState === s }" @click="showState(s)">
          <div class="flex items-center gap-2"><Badge :tone="STATE_TONE[s]">{{ stateLabel(s) }}</Badge></div>
          <div class="text-2xl font-semibold tabular-nums mt-1.5" style="color: var(--text-primary);">{{ byState?.[s] ?? 0 }}<span class="text-sm font-normal ml-1" style="color: var(--text-muted);">/ {{ materials.length }}</span></div>
          <div class="text-xs mt-0.5" style="color: var(--text-muted); line-height: 1.45;">{{ STATE_HINT[s] }}</div>
        </button>
      </div>

      <!-- ① 자료 쓰임 -->
      <template v-if="part === 'use'">
        <p class="text-sm m-0" style="color: var(--text-secondary); line-height: 1.6;">
          앱의 자리마다 어느 자료에서 무엇을 가져왔는지입니다. <b>반영됨</b>은 그 자리가 지금 동작한다는 뜻이고, 자료의 숫자 · 고객 이름은 앱에 들어 있지 않습니다 — 가져온 것은 항목 · 순서 · 모양입니다.
          <span v-if="ix.note" style="color: var(--text-muted);">{{ ix.note }}</span>
        </p>
        <Card v-for="a in areas" :key="a.tab.id" :title="a.tab.label" :icon="a.tab.icon">
          <template #actions><span class="text-xs" style="color: var(--text-muted);">자리 {{ a.uses.length }} · 반영됨 {{ a.uses.filter((u) => u.state === 'done').length }}</span></template>
          <ul class="m-0 p-0 list-none flex flex-col">
            <li v-for="(u, i) in a.uses" :key="u.id" class="py-3" :style="{ borderTop: i ? '1px solid var(--border-default)' : 'none' }">
              <div class="flex items-center gap-2 flex-wrap">
                <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ u.name }}</span>
                <Badge :tone="STATE_TONE[u.state]">{{ u.state_label }}</Badge>
                <Badge v-if="u.verified" :tone="verifiedTone(u.verified)">{{ u.verified }}</Badge>
                <span v-if="u.basis" class="text-xs" style="color: var(--text-muted);">기준 {{ u.basis }}</span>
                <span class="grow" />
                <Button v-if="u.link" variant="ghost" size="sm" @click="go(u.link)">열기<ArrowRight :size="13" class="ml-1 inline" /></Button>
              </div>
              <p class="text-sm m-0 mt-1" style="color: var(--text-secondary); line-height: 1.55;">{{ u.how }}</p>
              <div class="flex items-center gap-2 flex-wrap mt-1.5">
                <button type="button" class="more" :disabled="!u.materials.length" @click="toggle(u.id)">
                  <component :is="open.has(u.id) ? ChevronDown : ChevronRight" :size="14" />자료 {{ u.materials.length }}건
                </button>
                <button v-for="d in u.docs" :key="d" type="button" class="kchip" @click="openDoc(d)"><BookOpen :size="12" />{{ docBy.get(d)?.title ?? d }}</button>
              </div>
              <ul v-if="open.has(u.id)" class="m-0 mt-2 p-0 list-none flex flex-col gap-1.5 srcs">
                <li v-for="x in useMaterials(u)" :key="x.m.id" class="text-sm" style="line-height: 1.5;">
                  <span class="font-medium" style="color: var(--text-primary);">{{ x.m.name }}</span>
                  <span v-if="x.m.basis" class="text-xs ml-1.5" style="color: var(--text-muted);">{{ x.m.basis }}</span>
                  <Badge v-for="k in x.m.marks" :key="k" tone="default" class="ml-1.5">{{ k }}</Badge>
                  <div style="color: var(--text-secondary);">→ {{ x.what || '(무엇을 가져오는지 적히지 않음)' }}</div>
                </li>
              </ul>
            </li>
          </ul>
        </Card>
      </template>

      <!-- ② 자료 목록 -->
      <Card v-else-if="part === 'materials'" title="자료 목록" :icon="Files" :subtitle="`받은 자료 ${materials.length}건 — 어디에 쓰이나, 쓰지 않으면 왜`">
        <div class="flex items-center gap-2 flex-wrap mb-3">
          <Segmented size="sm" :options="stateOptions" :model-value="fState" @update:model-value="(v: string) => (fState = v as KmsState | 'all')" />
        </div>
        <div class="flex items-center gap-2 flex-wrap mb-3">
          <select v-model="fGroup" class="inp">
            <option value="all">묶음 전체</option>
            <option v-for="[g, n] in groups" :key="g" :value="g">{{ g }} ({{ n }})</option>
          </select>
          <label class="inp flex items-center gap-1.5 grow" style="max-width: 22rem;">
            <Search :size="14" style="color: var(--text-muted);" />
            <input v-model="q" type="search" placeholder="이름 · 메모로 찾기" class="grow bg-transparent outline-none text-sm" style="color: var(--text-primary);" />
          </label>
          <span class="text-xs" style="color: var(--text-muted);">{{ shown.length }}건</span>
        </div>
        <EmptyState v-if="!shown.length" :icon="Files" title="조건에 맞는 자료가 없습니다" compact />
        <div v-else class="overflow-auto" style="max-height: 68vh; border: 1px solid var(--border-default); border-radius: 8px;">
          <table class="w-full text-sm mt">
            <thead><tr><th style="width: 34%;">자료</th><th style="width: 13%;">기준</th><th style="width: 12%;">자료 상태</th><th>앱에서의 쓰임</th></tr></thead>
            <tbody>
              <tr v-for="m in shown as KmsMaterial[]" :key="m.id">
                <td>
                  <div class="font-medium" style="color: var(--text-primary); word-break: break-all;">{{ m.name }}</div>
                  <div class="text-xs mt-0.5" style="color: var(--text-muted);">{{ m.group }}<Badge v-for="k in m.marks" :key="k" tone="default" class="ml-1.5">{{ k }}</Badge></div>
                  <div v-if="m.note" class="text-xs mt-0.5" style="color: var(--text-secondary); line-height: 1.45;">{{ m.note }}</div>
                </td>
                <td style="color: var(--text-secondary);">{{ m.basis || '—' }}</td>
                <td style="color: var(--text-secondary);">{{ m.status || '—' }}</td>
                <td>
                  <Badge :tone="STATE_TONE[m.state]">{{ m.state_label }}</Badge>
                  <ul v-if="m.uses.length" class="m-0 mt-1 p-0 list-none flex flex-col gap-1">
                    <li v-for="x in m.uses" :key="x.use" style="line-height: 1.45;">
                      <span class="dot" :style="{ background: `var(--accent-${STATE_TONE[useState(x.use)] === 'default' ? 'primary' : STATE_TONE[useState(x.use)]})` }" />
                      <span style="color: var(--text-primary);">{{ useName(x.use) }}</span>
                      <span v-if="x.what" style="color: var(--text-muted);"> — {{ x.what }}</span>
                    </li>
                  </ul>
                  <div v-else class="mt-1" style="color: var(--text-muted); line-height: 1.45;">{{ m.unused || '쓰임이 정해지지 않았다' }}</div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </Card>

      <!-- ③ 지식 문서 -->
      <template v-else>
        <EmptyState v-if="!docs.length" :icon="FileText" title="아직 지식 문서가 없습니다" desc="콘텐츠 폴더의 docs/ 에 Markdown 문서를 두면 여기에 나옵니다." />
        <div v-else class="grid grid-cols-1 lg:grid-cols-[270px_minmax(0,1fr)] gap-4 items-start">
          <div class="rounded-md overflow-hidden lg:sticky lg:top-4" style="border: 1px solid var(--border-default);">
            <button v-for="d in docs" :key="d.id" class="item w-full text-left px-3 py-2.5"
              :style="{ background: d.id === docId ? 'var(--accent-primary-soft)' : 'var(--bg-elevated)' }" @click="openDoc(d.id)">
              <div class="text-xs" style="color: var(--text-muted);">{{ d.kind }}</div>
              <div class="text-sm font-medium" :style="{ color: d.id === docId ? 'var(--accent-primary)' : 'var(--text-primary)' }">{{ d.title }}</div>
              <div v-if="d.summary" class="text-xs mt-0.5" style="color: var(--text-muted); line-height: 1.45;">{{ d.summary }}</div>
            </button>
          </div>
          <Card :title="doc?.title" :subtitle="doc?.summary" :icon="FileText">
            <LoadingBlock v-if="docLoading" compact label="문서를 읽는 중…" />
            <div v-else-if="docError" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ docError }}</div>
            <template v-else-if="doc">
              <dl class="meta m-0 mb-4">
                <div><dt>검증 상태</dt><dd><Badge :tone="verifiedTone(doc.verified)">{{ doc.verified }}</Badge></dd></div>
                <div><dt>기준 버전</dt><dd>{{ doc.basis || '—' }}</dd></div>
                <div><dt>출처</dt><dd>
                  <span v-if="!doc.sources.length">—</span>
                  <ul v-else class="m-0 p-0 list-none"><li v-for="s in sourceNames(doc.sources)" :key="s" style="word-break: break-all;">{{ s }}</li></ul>
                </dd></div>
              </dl>
              <div class="md-body text-sm doc-body" style="color: var(--text-primary);" v-html="renderMarkdown(body)" />
            </template>
          </Card>
        </div>
      </template>

      <PerfPlanned v-if="part === 'use'" tab="kms" title="앞으로 더해질 것" :phase="5" />
      <p v-if="part === 'use'" class="text-xs m-0 flex items-center gap-1.5" style="color: var(--text-muted);">
        <Waypoints :size="13" />자리의 상태가 바뀌면(예정 → 반영됨) 콘텐츠 폴더의 색인을 다시 만듭니다 — 화면은 그 색인을 그대로 보여 줍니다.
      </p>
    </template>
  </div>
</template>

<style scoped>
.tile { border: 1px solid var(--border-default); border-radius: var(--radius-card); background: var(--bg-elevated); padding: 12px 14px; cursor: pointer; transition: border-color 150ms; }
.tile:hover, .tile.on { border-color: var(--accent-primary); }
.more { display: inline-flex; align-items: center; gap: 2px; font-size: 0.8125rem; color: var(--text-secondary); padding: 2px 6px 2px 2px; border-radius: 6px; }
.more:hover:not(:disabled) { background: var(--bg-surface); color: var(--text-primary); }
.more:disabled { opacity: 0.5; cursor: default; }
.kchip { display: inline-flex; align-items: center; gap: 4px; font-size: 0.75rem; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--border-default); color: var(--accent-primary); background: var(--bg-elevated); }
.kchip:hover { border-color: var(--accent-primary); }
.srcs { border-left: 2px solid var(--border-default); padding-left: 12px; margin-left: 6px; }
.inp { border: 1px solid var(--border-default); border-radius: 6px; padding: 5px 9px; font-size: 0.875rem; background: var(--bg-elevated); color: var(--text-primary); }
.mt th { position: sticky; top: 0; text-align: left; font-weight: 500; font-size: 0.75rem; color: var(--text-muted); background: var(--bg-surface); padding: 8px 10px; border-bottom: 1px solid var(--border-default); }
.mt td { padding: 9px 10px; vertical-align: top; border-bottom: 1px solid var(--border-default); }
.mt tr:last-child td { border-bottom: none; }
.dot { display: inline-block; width: 6px; height: 6px; border-radius: 50%; margin-right: 6px; vertical-align: middle; }
.item + .item { border-top: 1px solid var(--border-default); }
.item:hover { background: var(--bg-surface) !important; }
.meta { display: grid; gap: 6px; padding: 10px 12px; border-radius: 8px; background: var(--bg-surface); border: 1px solid var(--border-default); font-size: 0.8125rem; }
.meta > div { display: grid; grid-template-columns: 5.5rem 1fr; gap: 8px; }
.meta dt { color: var(--text-muted); }
.meta dd { margin: 0; color: var(--text-primary); }
.doc-body :deep(h1) { font-size: 1.35em; padding-bottom: 0.3em; border-bottom: 1px solid var(--border-default); }
</style>
