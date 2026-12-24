<script setup lang="ts">
/** 문서 목록 — 버전마다 조항 · 관계 · 용어 · 요건 · 청크 수. 문서를 고르면 조 목록이, 조를 고르면 조항 상세 창이 열린다. 고른 문서는 `&doc=`. */
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Files, ListTree } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import { errorMessage } from '@/lib/api'
import { fmtNum } from '@/lib/format'
import { CHANGE_TONE, getDoc, getDocs, type DocDetail, type DocRow } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'

const props = defineProps<{ store: DocImpactStore }>()
const s = props.store
const route = useRoute()
const router = useRouter()
const docs = ref<DocRow[] | null>(null)
const error = ref('')
const detail = ref<DocDetail | null>(null)
const detailError = ref('')
const code = computed(() => (route.path === '/live' && typeof route.query.doc === 'string' ? route.query.doc : ''))

watch(() => s.info?.graph.built_at, async () => {
  try { docs.value = await getDocs(s.space); error.value = '' } catch (e) { error.value = errorMessage(e, '문서 목록을 조회하지 못했습니다.') }
}, { immediate: true })
const picked = computed(() => code.value || docs.value?.find((d) => d.internal)?.code || docs.value?.[0]?.code || '')
watch([picked, () => s.info?.graph.built_at], async ([c]) => {
  if (!c) return
  detail.value = null; detailError.value = ''
  try { const got = await getDoc(s.space, c); if (picked.value === c) detail.value = got } catch (e) { if (picked.value === c) detailError.value = errorMessage(e, '조 목록을 조회하지 못했습니다.') }
}, { immediate: true })
function pick(c: string) { void router.replace({ query: { ...route.query, doc: c } }) }
const groups = computed(() => [{ label: '외부 규정', rows: docs.value?.filter((d) => !d.internal) ?? [] }, { label: '내규', rows: docs.value?.filter((d) => d.internal) ?? [] }].filter((g) => g.rows.length))
const ROLE: Record<string, string> = { BASE: '기준 버전', CHANGE: '개정 버전' }
const n = (v: number) => (v ? fmtNum(v) : '—')
</script>

<template>
  <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
    <Card class="lg:col-span-8 min-w-0" title="문서 목록" :icon="Files">
      <p v-if="error" class="m-0 text-sm" style="color: var(--accent-negative);">{{ error }}</p>
      <LoadingBlock v-else-if="!docs" compact label="조회 중" />
      <EmptyState v-else-if="!docs.length" :icon="Files" title="등록된 문서 없음" compact />
      <div v-else class="overflow-x-auto">
        <table>
          <thead>
            <tr><th rowspan="2">문서</th><th rowspan="2">버전</th><th rowspan="2" class="num">조항</th><th colspan="2" class="mid">추출 관계</th><th rowspan="2" class="num">용어</th><th rowspan="2" class="num">요건</th><th rowspan="2" class="num">벡터 청크</th></tr>
            <tr><th class="num sub">규칙</th><th class="num sub">LLM</th></tr>
          </thead>
          <tbody v-for="g in groups" :key="g.label">
            <tr><td colspan="8" class="group">{{ g.label }}</td></tr>
            <template v-for="d in g.rows" :key="d.code">
              <tr v-for="(v, i) in d.versions" :key="v.version" class="row" :class="{ on: picked === d.code }" @click="pick(d.code)">
                <td><template v-if="i === 0"><button type="button" class="title">{{ d.title }}</button><span class="kind">{{ d.kind_label }}{{ d.owner ? `, ${d.owner}` : '' }}{{ d.partial ? ', 발췌' : '' }}</span></template></td>
                <td class="nw">{{ v.version }}<span v-if="d.versions.length > 1" class="kind">{{ ROLE[v.role] ?? '' }}</span></td>
                <td class="num">{{ n(v.clauses) }}</td><td class="num">{{ n(v.links) }}</td><td class="num">{{ n(v.links_llm) }}</td><td class="num">{{ n(v.terms) }}</td><td class="num">{{ n(v.reqs) }}</td><td class="num">{{ n(v.chunks) }}</td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </Card>

    <Card class="lg:col-span-4 min-w-0" :title="detail?.title ?? '조 목록'" :subtitle="detail ? `${detail.kind_label}, ${detail.articles.length}개 조` : ''" :icon="ListTree">
      <p v-if="detailError" class="m-0 text-sm" style="color: var(--text-secondary);">{{ detailError }}</p>
      <LoadingBlock v-else-if="!detail" compact label="조회 중" />
      <div v-else class="list">
        <table>
          <thead><tr><th>조</th><th class="num">참조</th><th class="num">피참조</th></tr></thead>
          <tbody>
            <tr v-for="a in detail.articles" :key="a.node" class="row" @click="s.show(a.node)">
              <td><button type="button" class="title">{{ a.label }}</button><span class="art">{{ a.title }}</span><Badge v-for="c in a.changes" :key="c" :tone="CHANGE_TONE[c.replace(/ \d+$/, '')] ?? 'default'" class="ml-1.5">{{ c }}</Badge></td>
              <td class="num">{{ n(a.out) }}</td><td class="num">{{ n(a.in) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </Card>
  </div>
</template>

<style scoped>
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
th { padding: 5px 8px; text-align: left; vertical-align: bottom; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); border-bottom: 1px solid var(--border-strong); white-space: nowrap; }
th.mid { text-align: center; border-bottom: none; }
th.sub { font-weight: 500; color: var(--text-muted); padding-top: 0; }
td { padding: 7px 8px; border-bottom: 1px solid var(--border-default); vertical-align: top; color: var(--text-primary); line-height: 1.5; }
.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.nw { white-space: nowrap; font-variant-numeric: tabular-nums; }
.group { padding-top: 12px; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); background: var(--bg-surface); }
.row { cursor: pointer; }
.row:hover td { background: var(--bg-hover); }
.row.on td { background: var(--accent-primary-soft); }
.title { padding: 0; border: none; background: transparent; font-size: 13.5px; font-weight: 500; color: var(--text-primary); text-align: left; }
.row:hover .title { color: var(--accent-primary); }
.kind { display: block; font-size: 12px; color: var(--text-muted); }
.art { margin-left: 6px; color: var(--text-secondary); font-size: 13px; }
.list { max-height: 720px; overflow-y: auto; margin: 0 -4px; }
.list th { position: sticky; top: 0; background: var(--bg-elevated); }
</style>
