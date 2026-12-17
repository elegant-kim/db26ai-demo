<script setup lang="ts">
/**
 * RDF › 트리플 — 주어 · 술어 · 목적어 표. 원본(넣은 것)과 추론(규칙이 만든 것)을 따로 읽는다.
 * 이 표는 SPARQL 이 아니라 SQL 로 읽는다 — 네트워크의 뷰를 값 표와 세 번 조인(실행한 SQL 을 아래에 보인다).
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Rows3, Search, AlertTriangle } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Pagination from '@/components/ui/Pagination.vue'
import Toggle from '@/components/ui/Toggle.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { errorMessage } from '@/lib/api'
import { fmtMs, fmtNum } from '@/lib/format'
import { getRdfTriples, type RdfSource, type RdfTriples } from '@/lib/rdf'
import { useRdfStore } from '@/stores/rdf'
import RdfTermTable from './RdfTermTable.vue'

const r = useRdfStore()
const source = ref<RdfSource>('asserted')
const q = ref('')
const pred = ref('')
const vocab = ref(false)
const page = ref(1)
const SIZE = 25
const data = ref<RdfTriples | null>(null)
const loading = ref(false)
const error = ref('')
let seq = 0

const SOURCES = [
  { value: 'asserted', label: '원본' },
  { value: 'RDFS', label: '추론 — RDFS' },
  { value: 'OWLPRIME', label: '추론 — OWLPRIME' },
]
const SOURCE_NOTE: Record<RdfSource, string> = {
  asserted: '넣은 사실 그대로입니다.',
  RDFS: 'RDFS 규칙(상위 종류 · 상위 관계 · 정의역 · 치역)이 만든 사실입니다 — 원본에는 없는 줄만 있습니다.',
  OWLPRIME: 'OWLPRIME 규칙(RDFS 일부 + 전이 · 대칭 · 역관계 …)이 만든 사실입니다 — 「근거한다」 를 몇 단계 건너 이은 줄이 여기 있습니다.',
}

async function load() {
  const my = ++seq
  loading.value = true
  try {
    const d = await getRdfTriples({ source: source.value, q: q.value.trim() || undefined, pred: pred.value || undefined, vocab: vocab.value || undefined, page: page.value, size: SIZE })
    if (my !== seq) return
    data.value = d; error.value = ''
  } catch (e) {
    if (my !== seq) return
    data.value = null; error.value = errorMessage(e, '트리플을 읽지 못했습니다.')
  } finally { if (my === seq) loading.value = false }
}
onMounted(load)
watch([source, vocab], () => { pred.value = ''; page.value = 1; void load() })
watch(pred, () => { page.value = 1; void load() })
watch(page, load)
watch(() => r.rev, () => { page.value = 1; void load() })
let timer: ReturnType<typeof setTimeout> | undefined
watch(q, () => { clearTimeout(timer); timer = setTimeout(() => { page.value = 1; void load() }, 300) })

const rows = computed(() => (data.value?.rows ?? []).map((t) => [t.s, t.p, t.o]))
</script>

<template>
  <Card title="트리플" subtitle="주어 · 술어 · 목적어 — 한 줄이 사실 하나입니다" :icon="Rows3">
    <template #actions>
      <Badge v-if="data" tone="default">{{ fmtNum(data.total) }}건</Badge>
      <Badge v-if="data" tone="code">{{ fmtMs(data.elapsed_ms) }}</Badge>
    </template>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      <Segmented :options="SOURCES" :model-value="source" @update:model-value="(v: string) => (source = v as RdfSource)" />
      <label class="search">
        <Search :size="14" :stroke-width="1.75" style="color: var(--text-muted);" />
        <input v-model="q" type="search" placeholder="찾는 말 (이름 · 글)" maxlength="80" />
      </label>
      <Toggle v-if="source !== 'asserted'" v-model="vocab" label="어휘 줄도 보기" hint="rdf · rdfs · owl 낱말 자체에 대한 추론(모든 것은 Resource 다 …)" />
    </div>
    <p class="text-xs m-0 mt-2" style="color: var(--text-muted);">{{ SOURCE_NOTE[source] }}</p>

    <div v-if="data?.predicates.length" class="mt-3 flex flex-wrap items-center gap-1.5 text-xs">
      <span class="mr-1" style="color: var(--text-muted);">술어</span>
      <button type="button" class="chip" :class="{ on: !pred }" @click="pred = ''">전체</button>
      <button v-for="p in data.predicates" :key="p.p" type="button" class="chip" :class="{ on: pred === p.p }" :title="p.p" @click="pred = pred === p.p ? '' : p.p">
        <span class="font-mono">{{ p.short }}</span> <span style="color: var(--text-muted);">{{ p.n }}</span>
      </button>
    </div>

    <div v-if="error" class="mt-3 flex items-start gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
      <AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-warm);" />{{ error }}
    </div>
    <LoadingBlock v-else-if="loading && !data" compact label="트리플을 읽는 중…" />
    <template v-else-if="data">
      <div class="mt-3" :style="{ opacity: loading ? 0.6 : 1 }">
        <RdfTermTable :columns="['주어', '술어', '목적어']" :rows="rows" max-height="520px" empty-text="맞는 트리플이 없습니다." />
      </div>
      <div class="mt-3"><Pagination :total="data.total" :page="page" :page-size="SIZE" @update:page="(p: number) => (page = p)" /></div>
      <details class="mt-3">
        <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">이 표를 읽은 SQL 보기 — SPARQL 없이 뷰를 조인해 읽습니다</summary>
        <div class="mt-2"><SqlBlock :code="data.sql" label="SQL" max-height="260px" /></div>
      </details>
    </template>
  </Card>
</template>

<style scoped>
.search { display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); }
.search input { border: none; outline: none; background: transparent; color: var(--text-primary); font-size: 13px; width: 180px; }
.search:focus-within { border-color: var(--accent-primary); }
.chip { padding: 2px 9px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-primary); font-size: 12px; }
.chip:hover { border-color: var(--accent-primary); }
.chip.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
</style>
