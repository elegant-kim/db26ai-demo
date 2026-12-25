<script setup lang="ts">
/** 예제 세트의 정의 — 그래프 상태 + 생성 SQL + 예제 생성 · 다시 생성 · 삭제(RDF › 정의와 같은 짜임). */
import { computed, onMounted, ref } from 'vue'
import { CheckCircle2, Hammer, Loader2, XCircle } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Stat from '@/components/ui/Stat.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import { usePgxStore } from '@/stores/pgx'

const props = defineProps<{ setId: string }>()
const p = usePgxStore()
const confirm = ref<'' | 'recreate' | 'drop'>('')
const s = computed(() => p.setOf(props.setId))
onMounted(() => { void p.loadMeta() })

const uniq = (role: 'vertex' | 'edge') => [...new Set((s.value?.tables ?? []).filter((t) => t.role === role).map((t) => t.table.toUpperCase()))]
const vertexTables = computed(() => uniq('vertex'))
const edgeTables = computed(() => uniq('edge'))
const labelOf = (kind?: string) => s.value?.kinds.nodes.find((k) => k.kind === kind)?.label ?? kind ?? ''
const steps = computed(() => p.steps[props.setId] ?? [])
const busy = computed(() => (p.busySet === props.setId ? p.busy : ''))
const otherBusy = computed(() => !!p.busy && p.busySet !== props.setId)
const partial = computed(() => !!s.value && !s.value.exists && s.value.reason?.includes('다시 생성'))
const stepIcon = { running: Loader2, done: CheckCircle2, failed: XCircle } as const
const stepColor = { running: 'var(--accent-info)', done: 'var(--accent-positive)', failed: 'var(--accent-negative)' } as const
const stepNote = (key: string) => s.value?.statements.find((x) => x.key === key)?.note

function go(kind: 'recreate' | 'drop') {
  confirm.value = ''
  void (kind === 'drop' ? p.drop(props.setId) : p.setup(props.setId))
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="그래프 상태" :subtitle="s ? `${s.label} — ${s.desc}` : undefined" :icon="Hammer">
      <template #actions>
        <Badge v-if="s" :tone="s.exists && !s.stale ? 'positive' : 'warm'">{{ s.exists ? `${s.graph_name} 있음` : '그래프 없음' }}</Badge>
      </template>
      <ErrorBox class="mb-3" :message="p.error"><Button size="sm" variant="ghost" @click="p.loadMeta(true)">다시 조회</Button></ErrorBox>
      <LoadingBlock v-if="!s && !p.error" compact label="조회 중" />
      <template v-if="s">
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Stat label="노드 테이블" :value="fmtNum(vertexTables.length)" :hint="vertexTables.join(' · ')" />
          <Stat label="간선 테이블" :value="fmtNum(edgeTables.length)" :hint="edgeTables.join(' · ')" />
          <Stat label="노드" :value="s.exists ? fmtNum(s.counts.nodes) : '—'" :hint="s.kinds.nodes.map((k) => (s!.exists ? `${k.label} ${fmtNum(k.n)}` : k.label)).join(' · ')" />
          <Stat label="간선" :value="s.exists ? fmtNum(s.counts.edges) : '—'" :hint="s.kinds.edges.map((k) => (s!.exists ? `${k.label} ${fmtNum(k.n)}` : k.label)).join(' · ')" />
        </div>
        <p v-if="s.reason" class="text-xs m-0 mt-3" style="color: var(--accent-warm);">{{ s.reason }}</p>
        <div class="mt-4 flex flex-wrap items-center gap-2">
          <Button v-if="!s.exists && !partial" :busy="busy === 'setup'" :disabled="otherBusy" @click="p.setup(setId)">예제 생성</Button>
          <template v-else>
            <Button size="sm" variant="secondary" :busy="busy === 'setup'" :disabled="otherBusy || busy === 'drop'" @click="confirm = 'recreate'">다시 생성</Button>
            <Button size="sm" variant="danger" :busy="busy === 'drop'" :disabled="otherBusy || busy === 'setup'" @click="confirm = 'drop'">예제 삭제</Button>
          </template>
          <span class="text-xs" style="color: var(--text-muted);">테이블 · 데이터 · 그래프 정의</span>
        </div>
        <ErrorBox class="mt-3" :message="p.failures[setId]" />
        <div v-if="p.messages[setId] && !p.failures[setId]" class="mt-3 flex items-center gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-positive-soft); border-left: 3px solid var(--accent-positive); color: var(--text-primary);">
          <CheckCircle2 :size="16" :stroke-width="1.75" style="color: var(--accent-positive);" />{{ p.messages[setId] }}
        </div>
        <ul v-if="steps.length" class="mt-3 m-0 p-0 list-none flex flex-col gap-1.5">
          <li v-for="st in steps" :key="st.label" class="flex flex-wrap items-center gap-2 text-sm">
            <component :is="stepIcon[st.status]" :size="15" :stroke-width="1.75" :class="{ spin: st.status === 'running' }" :style="{ color: stepColor[st.status] }" />
            <span style="color: var(--text-primary);">{{ st.label }}</span>
            <span v-if="st.status === 'running'" class="text-xs" style="color: var(--text-muted);">실행 중</span>
            <Badge v-else-if="st.elapsed_ms != null" tone="code">{{ fmtMs(st.elapsed_ms) }}</Badge>
            <span v-if="st.error" class="text-xs font-mono break-all" style="color: var(--accent-negative);">{{ st.error }}</span>
          </li>
        </ul>
      </template>
    </Card>

    <Card v-if="s" title="생성 SQL" subtitle="테이블 → 데이터 → CREATE PROPERTY GRAPH" :icon="Hammer">
      <div class="flex flex-col gap-4">
        <div class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead>
              <tr style="color: var(--text-muted); border-bottom: 1px solid var(--border-default);">
                <th v-for="h in ['테이블', '역할', '라벨', '키', '연결']" :key="h" class="text-left font-semibold py-1.5 pr-3">{{ h }}</th>
                <th class="text-right font-semibold py-1.5">건수</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="t in s.tables" :key="`${t.role}-${t.kind}`" style="border-bottom: 1px solid var(--border-default); color: var(--text-primary);">
                <td class="py-1.5 pr-3 font-mono">{{ t.table.toUpperCase() }}</td>
                <td class="py-1.5 pr-3">{{ t.role === 'vertex' ? '노드' : '간선' }}</td>
                <td class="py-1.5 pr-3"><span class="font-mono">{{ t.kind }}</span> · {{ t.label }}</td>
                <td class="py-1.5 pr-3 font-mono">{{ t.key }}</td>
                <td class="py-1.5 pr-3">{{ t.src ? `${labelOf(t.src)} → ${labelOf(t.dst)}` : '—' }}</td>
                <td class="py-1.5 text-right tabular-nums">{{ t.rows == null ? '—' : fmtNum(t.rows) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <SqlBlock :code="s.ddl" label="DDL — CREATE PROPERTY GRAPH" line-numbers max-height="360px" />
        <details>
          <summary class="text-xs cursor-pointer" style="color: var(--text-secondary);">테이블 · 데이터 문장 {{ s.statements.length - 1 }}건</summary>
          <div class="mt-2 flex flex-col gap-3">
            <div v-for="x in s.statements.filter((y) => y.key !== 'graph')" :key="x.key">
              <div class="flex flex-wrap items-baseline gap-x-2 mb-1.5">
                <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ x.label }}</span>
                <span v-if="stepNote(x.key)" class="text-xs" style="color: var(--text-secondary);">{{ stepNote(x.key) }}</span>
              </div>
              <SqlBlock :code="x.sql" label="SQL" max-height="180px" />
            </div>
          </div>
        </details>
      </div>
    </Card>

    <ConfirmModal :open="confirm !== ''" :title="confirm === 'drop' ? '예제를 삭제할까요?' : '예제를 다시 생성할까요?'" :danger="confirm === 'drop'"
      :confirm-label="confirm === 'drop' ? '삭제' : '다시 생성'" @confirm="go(confirm as 'recreate' | 'drop')" @cancel="confirm = ''">
      <template v-if="confirm === 'drop'">그래프 정의와 테이블 {{ vertexTables.length + edgeTables.filter((t) => !vertexTables.includes(t)).length }}개 삭제. 복구: [예제 생성].</template>
      <template v-else>그래프 정의 · 테이블 삭제 후 재생성. 그동안 「그래프 탐색」 · SQL/PGQ 비교는 실패합니다.</template>
    </ConfirmModal>
  </div>
</template>

<style scoped>
.spin { animation: pgxspin 1s linear infinite; }
@keyframes pgxspin { to { transform: rotate(360deg); } }
</style>
