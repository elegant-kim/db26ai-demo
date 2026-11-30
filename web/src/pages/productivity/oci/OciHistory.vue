<script setup lang="ts">
/**
 * OCI 환경 모니터링 › 변경 이력 — 수집 회차마다 생김·바뀜·지워짐(ENV_CHANGE). 요청서 화면 4 (2026-11-30 — 같은 날 Property Graph 에서 옮김).
 * 위: 회차 표(누르면 그 회차만) · 아래: 변경 내역(바뀜은 항목마다 전 → 후). 지금 있는 리소스는 [그래프] 로 탐색에서 연다.
 * 0행이어도 깨지지 않는다 — 실제 환경은 주 1회 수집이라 두 번째 수집부터 쌓인다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { History, ListTree, Orbit, X } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import { fmtDateTime, fmtNum } from '@/lib/format'
import { CHANGE_LABEL, CHANGE_TONE, type ChangeType } from '@/lib/graph'
import { typeLabel } from '@/lib/graphMap'
import { useOciMonStore } from '@/stores/ocimon'

const emit = defineEmits<{ explore: [string] }>()
const o = useOciMonStore()
onMounted(() => { void o.loadChanges() })
watch(() => [o.source, o.mask], () => { runSel.value = null; void o.loadChanges(true) })

const d = computed(() => o.changes)
const runSel = ref<number | null>(null)
const kind = ref<'' | ChangeType>('')
const inRun = computed(() => (d.value?.items ?? []).filter((i) => runSel.value == null || i.run_id === runSel.value))
const items = computed(() => inRun.value.filter((i) => !kind.value || i.change_type === kind.value))
const count = (k: ChangeType) => inRun.value.filter((i) => i.change_type === k).length
const kindOptions = computed(() => [
  { value: '', label: `전체 ${inRun.value.length}` },
  ...(['CREATED', 'UPDATED', 'DELETED'] as ChangeType[]).map((k) => ({ value: k, label: `${CHANGE_LABEL[k]} ${count(k)}` })),
])
const latestRun = computed(() => d.value?.runs[0]?.run_id ?? null)

function show(v: unknown): string {
  if (v == null || v === '') return '—'
  if (Array.isArray(v)) return v.length ? v.map((x) => (typeof x === 'object' ? JSON.stringify(x) : String(x))).join(', ') : '(없음)'
  if (typeof v === 'object') return JSON.stringify(v)
  if (typeof v === 'boolean') return v ? '예' : '아니오'
  return String(v)
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <div v-if="o.lastError" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ o.lastError }}</div>
    <LoadingBlock v-if="o.busy === 'history' && !d" compact label="변경 이력을 읽는 중…" />

    <template v-if="d">
      <Card title="수집 회차" subtitle="수집할 때마다 지난 회차와 비교해 생김·바뀜·지워짐을 남깁니다 — 행을 누르면 그 회차만 봅니다" :icon="History">
        <div class="overflow-x-auto">
          <table class="w-full text-sm" style="border-collapse: collapse;">
            <thead>
              <tr class="text-xs text-left" style="color: var(--text-muted);">
                <th class="py-1.5 pr-3 font-medium">회차</th><th class="py-1.5 pr-3 font-medium">수집 시각</th><th class="py-1.5 pr-3 font-medium">범위</th>
                <th class="py-1.5 pr-3 font-medium text-right">리소스</th><th class="py-1.5 pr-3 font-medium text-right">생김</th>
                <th class="py-1.5 pr-3 font-medium text-right">바뀜</th><th class="py-1.5 pr-3 font-medium text-right">지워짐</th><th class="py-1.5 font-medium">메모</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in d.runs" :key="r.run_id" class="run" :class="{ on: runSel === r.run_id }" @click="runSel = runSel === r.run_id ? null : r.run_id">
                <td class="py-1.5 pr-3 font-mono">#{{ r.run_id }}<Badge v-if="r.run_id === latestRun" tone="info" class="ml-1.5">최근</Badge></td>
                <td class="py-1.5 pr-3 whitespace-nowrap">{{ fmtDateTime(r.collected_at) }}</td>
                <td class="py-1.5 pr-3 font-mono text-xs" style="color: var(--text-secondary);">{{ r.scope_root ?? '—' }}</td>
                <td class="py-1.5 pr-3 text-right tabular-nums">{{ r.resource_count == null ? '—' : fmtNum(r.resource_count) }}</td>
                <td class="py-1.5 pr-3 text-right tabular-nums" :style="{ color: r.created ? 'var(--accent-positive)' : 'var(--text-muted)' }">{{ r.created }}</td>
                <td class="py-1.5 pr-3 text-right tabular-nums" :style="{ color: r.updated ? 'var(--accent-warm)' : 'var(--text-muted)' }">{{ r.updated }}</td>
                <td class="py-1.5 pr-3 text-right tabular-nums" :style="{ color: r.deleted ? 'var(--accent-negative)' : 'var(--text-muted)' }">{{ r.deleted }}</td>
                <td class="py-1.5 text-xs" style="color: var(--text-secondary);">{{ r.note ?? '' }}</td>
              </tr>
            </tbody>
          </table>
          <EmptyState v-if="!d.runs.length" :icon="History" title="수집 기록이 없습니다" desc="데이터 쪽 수집이 한 번도 돌지 않았습니다." compact />
        </div>
      </Card>

      <Card title="변경 내역" :subtitle="runSel == null ? '모든 회차' : `회차 #${runSel}`" :icon="ListTree">
        <template #actions>
          <Button v-if="runSel != null" variant="ghost" size="sm" @click="runSel = null"><X :size="13" :stroke-width="1.75" /> 회차 선택 해제</Button>
        </template>
        <div v-if="d.count" class="mb-3"><Segmented size="sm" :options="kindOptions" :model-value="kind" @update:model-value="(v: string) => kind = v as '' | ChangeType" /></div>

        <EmptyState v-if="!d.count" :icon="History" title="아직 변경 이력이 없습니다"
          :desc="`수집은 ${d.runs.length}번 돌았고, 지난 회차와 달라진 리소스가 없었습니다. 실제 환경은 주 1회 수집이라 다음 수집부터 쌓입니다.`" compact />
        <EmptyState v-else-if="!items.length" :icon="ListTree" title="조건에 맞는 변경이 없습니다" compact />

        <div v-else class="flex flex-col">
          <div v-for="(i, n) in items" :key="`${i.run_id}-${i.change_type}-${n}`" class="row">
            <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
              <Badge :tone="CHANGE_TONE[i.change_type]">{{ CHANGE_LABEL[i.change_type] }}</Badge>
              <span class="font-medium" style="color: var(--text-primary);">{{ i.name }}</span>
              <span class="text-xs" style="color: var(--text-secondary);">{{ typeLabel(i.type) }}</span>
              <span v-if="i.project_name" class="text-xs" style="color: var(--text-muted);">· {{ i.project_name }}</span>
              <span class="text-xs font-mono" style="color: var(--text-muted);">· #{{ i.run_id }}</span>
              <span class="flex-1"></span>
              <Button v-if="i.node_id" variant="ghost" size="sm" title="Property Graph 의 그래프 탐색에서 이 리소스를 펼칩니다" @click="emit('explore', i.node_id)"><Orbit :size="13" :stroke-width="1.75" /> 그래프</Button>
              <span v-else-if="i.change_type === 'DELETED'" class="text-xs" style="color: var(--text-muted);">지금은 없는 리소스</span>
            </div>
            <div v-if="i.fields.length" class="mt-1.5 flex flex-col gap-0.5 text-xs">
              <div v-for="f in i.fields" :key="f.field" class="flex flex-wrap items-baseline gap-x-2">
                <span class="font-mono" style="color: var(--text-secondary);">{{ f.field }}</span>
                <span class="break-all" style="color: var(--text-muted); text-decoration: line-through;">{{ show(f.before) }}</span>
                <span style="color: var(--text-muted);">→</span>
                <span class="break-all" style="color: var(--text-primary);">{{ show(f.after) }}</span>
              </div>
            </div>
            <div v-else-if="i.change_type === 'UPDATED'" class="mt-1 text-xs" style="color: var(--text-muted);">바뀐 항목 정보 없음</div>
          </div>
        </div>

        <div class="mt-4"><SqlBlock :code="d.sql_executed" label="변경 내역 SQL" :elapsed-ms="d.elapsed_ms" max-height="200px" /></div>
      </Card>
    </template>
  </div>
</template>

<style scoped>
.run { cursor: pointer; border-top: 1px solid var(--border-default); }
.run:hover { background: var(--bg-hover); }
.run.on { background: var(--accent-primary-soft); }
.row { padding: 10px 0; border-top: 1px solid var(--border-default); }
.row:first-child { border-top: 0; padding-top: 0; }
</style>
