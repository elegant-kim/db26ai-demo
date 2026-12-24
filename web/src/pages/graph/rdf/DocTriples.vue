<script setup lang="ts">
/** RDF › 트리플(문서 온톨로지) — 그래프 하나를 술어 · 검색어로 거른다. 실행한 SQL 을 함께 보인다. */
import { computed, ref, watch } from 'vue'
import { Rows3, Search } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Pagination from '@/components/ui/Pagination.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { errorMessage } from '@/lib/api'
import { fmtMs, fmtNum } from '@/lib/format'
import { getTriples, type GraphState, type Triples } from '@/lib/docimpact'

const props = defineProps<{ space: string; state: GraphState }>()
const SIZE = 25
const layer = ref('REL')
const pred = ref('')
const q = ref('')
const page = ref(1)
const data = ref<Triples | null>(null)
const preds = ref<Triples['predicates']>([])
const error = ref('')
const loading = ref(false)
let seq = 0
async function load() {
  const my = ++seq
  loading.value = true
  try {
    const d = await getTriples(props.space, { layer: layer.value, q: q.value.trim() || undefined, pred: pred.value || undefined, page: page.value, size: SIZE })
    if (my !== seq) return
    data.value = d; error.value = ''
    if (!pred.value) preds.value = d.predicates
  } catch (e) { if (my === seq) { data.value = null; error.value = errorMessage(e, '트리플을 조회하지 못했습니다.') } }
  if (my === seq) loading.value = false
}
watch(layer, () => { pred.value = ''; page.value = 1; void load() }, { immediate: true })
watch(pred, () => { page.value = 1; void load() })
watch(page, load)
watch(() => props.state.built_at, load)                // 동기화한 뒤의 트리플
let timer: ReturnType<typeof setTimeout> | undefined
watch(q, () => { clearTimeout(timer); timer = setTimeout(() => { page.value = 1; void load() }, 300) })
const layers = computed(() => props.state.layers.map((l) => ({ value: l.key, label: l.label })))
const options = computed(() => [{ value: '', label: '술어 전체' }, ...preds.value.map((p) => ({ value: p.p, label: `${p.label} ${fmtNum(p.count)}`, sub: p.p }))])
</script>

<template>
  <Card title="트리플 조회" :icon="Rows3">
    <template #actions><Badge v-if="data">{{ fmtNum(data.total) }}건</Badge><Badge v-if="data" tone="code">{{ fmtMs(data.elapsed_ms) }}</Badge></template>
    <div class="flex flex-wrap items-center gap-3">
      <div style="width: 190px;"><SearchableSelect v-model="layer" :options="layers" :searchable="false" /></div>
      <div style="width: 240px;"><SearchableSelect v-model="pred" :options="options" /></div>
      <label class="search"><Search :size="14" :stroke-width="1.75" /><input v-model="q" type="search" placeholder="주어, 목적어 검색" maxlength="80" /></label>
    </div>
    <p v-if="error" class="mt-3 mb-0 text-sm" style="color: var(--accent-negative);">{{ error }}</p>
    <LoadingBlock v-else-if="!data" compact label="조회 중" />
    <template v-else>
      <div class="overflow-x-auto mt-3" :style="{ opacity: loading ? 0.6 : 1 }">
        <table>
          <thead><tr><th>주어</th><th>술어</th><th>목적어</th></tr></thead>
          <tbody>
            <tr v-for="(r, i) in data.rows" :key="i"><td><code>{{ r.s }}</code><span v-if="data.names?.[r.s]" class="nm">{{ data.names[r.s] }}</span></td><td><code>{{ r.p }}</code><span v-if="r.p_label && r.p_label !== r.p" class="lab">{{ r.p_label }}</span></td><td><span v-if="r.literal">{{ r.o }}</span><template v-else><code>{{ r.o }}</code><span v-if="data.names?.[r.o]" class="nm">{{ data.names[r.o] }}</span></template></td></tr>
            <tr v-if="!data.rows.length"><td colspan="3" class="none">리턴 결과 없음</td></tr>
          </tbody>
        </table>
      </div>
      <div class="mt-3"><Pagination :total="data.total" :page="page" :page-size="SIZE" @update:page="(p: number) => (page = p)" /></div>
      <div class="mt-3"><SqlBlock :code="data.sql" label="실행 쿼리 — SQL" max-height="240px" /></div>
    </template>
  </Card>
</template>

<style scoped>
.search { display: inline-flex; align-items: center; gap: 6px; padding: 7px 10px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-muted); }
.search input { width: 200px; border: none; outline: none; background: transparent; color: var(--text-primary); font-size: 13px; }
.search:focus-within { border-color: var(--accent-primary); }
table { width: 100%; min-width: 760px; border-collapse: collapse; table-layout: fixed; font-size: 13px; }
th:nth-child(2) { width: 24%; }
th { padding: 6px 10px; text-align: left; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); border-bottom: 1px solid var(--border-strong); }
td { padding: 5px 10px; border-bottom: 1px solid var(--border-default); color: var(--text-primary); overflow-wrap: anywhere; }
code { font-family: var(--font-mono); font-size: 12.5px; }
.lab { margin-left: 8px; font-size: 12px; color: var(--text-muted); }
.nm { display: block; font-size: 12.5px; line-height: 1.5; color: var(--text-secondary); }
.none { text-align: center; color: var(--text-muted); padding: 18px; }
</style>
