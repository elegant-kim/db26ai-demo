<script setup lang="ts">
/** 테이블 모델 — 관계형 테이블의 도식과 고른 테이블의 컬럼. 26ai 기능을 고르면 그 기능이 읽는 테이블만 남긴다. 컬럼과 키, 행 수는 DB 에서 읽는다. */
import { computed, ref, watch } from 'vue'
import { Database, Table2 } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import { errorMessage } from '@/lib/api'
import { fmtNum } from '@/lib/format'
import { getTables, type TableModel } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import TableDiagram from './TableDiagram.vue'

const props = defineProps<{ store: DocImpactStore }>()
const model = ref<TableModel | null>(null)
const error = ref('')
watch(() => props.store.space, async (space) => {
  model.value = null
  try { model.value = await getTables(space); error.value = '' } catch (e) { error.value = errorMessage(e, '테이블 모델을 조회하지 못했습니다.') }
}, { immediate: true })

const selected = ref('DIA_CLAUSE')
const use = ref('')
const table = computed(() => model.value?.tables.find((t) => t.name === selected.value) ?? model.value?.tables[0] ?? null)
const uses = computed(() => [{ value: '', label: '전체' }, ...Object.entries(model.value?.uses ?? {}).map(([value, label]) => ({ value, label }))])
function pickUse(v: string) {
  use.value = v
  if (v && !table.value?.uses.includes(v)) selected.value = [...(model.value?.tables ?? [])].reverse().find((t) => t.uses.includes(v))?.name ?? selected.value
}
</script>

<template>
  <Card v-if="error"><p class="m-0 text-sm" style="color: var(--accent-negative);">{{ error }}</p></Card>
  <Card v-else-if="!model || !table"><LoadingBlock label="테이블 모델 조회 중" /></Card>
  <div v-else class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
    <Card class="lg:col-span-7 min-w-0" title="테이블과 참조 관계" :icon="Database">
      <div class="top">
        <span class="lab">사용 기능</span><Segmented size="sm" :options="uses" :model-value="use" @update:model-value="pickUse" />
        <span class="flex-1"></span>
        <span class="key"><i class="solid"></i>외래키</span><span class="key"><i class="dash"></i>참조</span>
      </div>
      <TableDiagram :model="model" :selected="table.name" :use="use" @select="(v: string) => (selected = v)" />
      <p class="foot">주요 테이블 {{ model.tables.length }}개(DIA_ 테이블은 전체 {{ model.total }}개)</p>
    </Card>

    <Card class="lg:col-span-5 min-w-0" :title="table.name" :icon="Table2">
      <template #actions><Badge v-for="u in table.uses" :key="u" :tone="u === use ? 'primary' : 'default'">{{ model.uses[u] }}</Badge></template>
      <p class="desc"><b>{{ table.label }}</b>{{ table.desc }}</p>
      <p class="meta">{{ model.groups[table.group] }}, 컬럼 {{ table.columns.length }}개, {{ fmtNum(table.rows) }}행</p>
      <div class="scroll">
        <table>
          <thead><tr><th>컬럼</th><th>설명</th></tr></thead>
          <tbody>
            <tr v-for="c in table.columns" :key="c.name">
              <td><span class="col">{{ c.name }}</span><span v-if="c.pk" class="k">PK</span><span v-if="c.fk" class="k fk">FK</span><span class="type">{{ c.type }}</span></td>
              <td>{{ c.desc }}<span v-if="c.ref" class="to">→ {{ c.ref }}</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </Card>
  </div>
</template>

<style scoped>
.top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; margin-bottom: 14px; }
.lab { font-size: 12px; font-weight: 600; color: var(--text-muted); }
.key { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-muted); }
.key i { width: 22px; border-top: 1.6px solid var(--border-strong); }
.key i.dash { border-top-style: dashed; }
.foot { margin: 8px 0 0; font-size: 12px; color: var(--text-muted); }
.desc { margin: 0; font-size: 13.5px; line-height: 1.6; color: var(--text-secondary); }
.desc b { margin-right: 8px; color: var(--text-primary); }
.meta { margin: 4px 0 12px; font-size: 12px; color: var(--text-muted); }
.scroll { max-height: 520px; overflow: auto; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
th { position: sticky; top: 0; z-index: 1; padding: 6px 10px; text-align: left; font-size: 11.5px; font-weight: 600; color: var(--text-secondary); background: var(--bg-surface); box-shadow: inset 0 -1px 0 var(--border-default); }
td { padding: 6px 10px; border-bottom: 1px solid var(--border-default); color: var(--text-secondary); vertical-align: top; line-height: 1.5; }
tr:last-child td { border-bottom: none; }
td:first-child { width: 46%; }
.col { font-family: var(--font-mono); font-size: 12px; font-weight: 500; color: var(--text-primary); overflow-wrap: anywhere; }
.type { display: block; font-family: var(--font-mono); font-size: 11px; color: var(--text-muted); }
.k { margin-left: 5px; padding: 0 5px; border-radius: 3px; background: var(--accent-primary-soft); color: var(--accent-primary); font-size: 10.5px; font-weight: 600; }
.k.fk { background: var(--accent-info-soft); color: var(--accent-info); }
.to { margin-left: 6px; font-family: var(--font-mono); font-size: 11.5px; color: var(--accent-info); white-space: nowrap; }
</style>
