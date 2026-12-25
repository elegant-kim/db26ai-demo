<script setup lang="ts">
/**
 * Property Graph › 정의 — 그래프의 상태 + 생성 SQL(DDL). RDF › 정의(RdfDefine)와 같은 짜임.
 * 그래프 생성 · 삭제는 샘플 환경에서만 — 실제 환경의 그래프는 데이터 쪽 소유라 읽기만 한다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Hammer, CheckCircle2 } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Stat from '@/components/ui/Stat.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { ddlTables } from '@/lib/graph'
import { fmtNum } from '@/lib/format'
import { useGraphStore } from '@/stores/graph'

const g = useGraphStore()
const confirmDrop = ref(false)
function load(force = false) { void g.loadPgq(force); void g.loadStats() }
onMounted(() => load())
watch(() => [g.source, g.mask], () => load(true))

const tables = computed(() => ddlTables(g.graphDef?.ddl ?? ''))
const vertexTables = computed(() => tables.value.filter((t) => t.role === 'vertex'))
const edgeTables = computed(() => tables.value.filter((t) => t.role === 'edge'))
const names = (list: { table: string; alias: string | null }[]) => list.map((t) => t.alias ?? t.table).join(' · ')
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="그래프 상태" :subtitle="g.sourceInfo ? `${g.sourceInfo.label} — ${g.sourceInfo.desc}` : undefined" :icon="Hammer">
      <template #actions>
        <Badge v-if="g.graphDef" :tone="g.graphDef.exists ? 'positive' : 'warm'">{{ g.graphDef.exists ? 'ENV_GRAPH 있음' : '그래프 없음' }}</Badge>
      </template>
      <ErrorBox class="mb-3" :message="g.lastError"><Button size="sm" variant="ghost" @click="load(true)">다시 조회</Button></ErrorBox>
      <LoadingBlock v-if="!g.graphDef && !g.lastError" compact label="조회 중" />
      <template v-if="g.graphDef">
        <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Stat label="노드 테이블" :value="fmtNum(vertexTables.length)" :hint="names(vertexTables)" />
          <Stat label="간선 테이블" :value="fmtNum(edgeTables.length)" :hint="names(edgeTables)" />
          <Stat label="노드" :value="g.stats ? fmtNum(g.stats.nodes) : '—'" :hint="g.stats ? `리소스 ${fmtNum(g.stats.resources)} · 프로젝트 ${fmtNum(g.stats.projects)}` : '테이블 기준'" />
          <Stat label="간선" :value="g.stats ? fmtNum(g.stats.edges) : '—'" :hint="g.stats ? `관계 ${fmtNum(g.stats.relations)} · 소속 ${fmtNum(g.stats.memberships)}` : '테이블 기준'" />
        </div>
        <div class="mt-4 flex flex-wrap items-center gap-2">
          <template v-if="g.graphDef.writable">
            <Button size="sm" :busy="g.busy === 'create'" :disabled="g.busy !== '' && g.busy !== 'create'" @click="g.manageGraph('create')">그래프 생성</Button>
            <Button size="sm" variant="danger" :busy="g.busy === 'drop'" :disabled="g.busy !== '' && g.busy !== 'drop'" @click="confirmDrop = true">그래프 삭제</Button>
            <span class="text-xs" style="color: var(--text-muted);">정의만 생성 · 삭제 — 테이블 데이터는 유지</span>
          </template>
          <span v-else-if="g.graphDef.note" class="text-xs" style="color: var(--text-muted);">{{ g.graphDef.note }}</span>
        </div>
        <ErrorBox class="mt-3" mono :message="g.statsError" />
        <ErrorBox class="mt-3" mono :message="g.manageResult?.error" />
        <ErrorBox v-if="!g.graphDef.exists" class="mt-3" mono :message="g.graphDef.reason" />
        <div v-if="g.manageResult?.message && !g.manageResult.error" class="mt-3 flex items-center gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-positive-soft); border-left: 3px solid var(--accent-positive); color: var(--text-primary);">
          <CheckCircle2 :size="16" :stroke-width="1.75" style="color: var(--accent-positive);" />{{ g.manageResult.message }}
        </div>
      </template>
    </Card>

    <Card v-if="g.graphDef" title="생성 SQL" subtitle="CREATE PROPERTY GRAPH — 기존 테이블 위의 정의" :icon="Hammer">
      <div class="flex flex-col gap-4">
        <div v-if="tables.length" class="overflow-x-auto">
          <table class="w-full text-xs">
            <thead>
              <tr style="color: var(--text-muted); border-bottom: 1px solid var(--border-default);">
                <th class="text-left font-semibold py-1.5 pr-3">테이블</th>
                <th class="text-left font-semibold py-1.5 pr-3">역할</th>
                <th class="text-left font-semibold py-1.5 pr-3">키</th>
                <th class="text-left font-semibold py-1.5 pr-3">라벨</th>
                <th class="text-left font-semibold py-1.5">연결</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="t in tables" :key="`${t.role}-${t.table}-${t.label}`" style="border-bottom: 1px solid var(--border-default); color: var(--text-primary);">
                <td class="py-1.5 pr-3 font-mono">{{ t.table }}<span v-if="t.alias" style="color: var(--text-muted);"> AS {{ t.alias }}</span></td>
                <td class="py-1.5 pr-3">{{ t.role === 'vertex' ? '노드' : '간선' }}</td>
                <td class="py-1.5 pr-3 font-mono">{{ t.key }}</td>
                <td class="py-1.5 pr-3 font-mono">{{ t.label }}</td>
                <td class="py-1.5 font-mono">{{ t.source ? `${t.source} → ${t.destination}` : '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <SqlBlock :code="g.graphDef.ddl" label="DDL" line-numbers max-height="360px" />
      </div>
    </Card>

    <ConfirmModal :open="confirmDrop" title="샘플 그래프 정의를 삭제할까요?" danger confirm-label="삭제" :busy="g.busy === 'drop'"
      @confirm="confirmDrop = false; g.manageGraph('drop')" @cancel="confirmDrop = false">
      테이블 데이터는 유지됩니다. 삭제한 동안 「그래프 탐색」 과 SQL/PGQ 비교는 실패합니다. 복구: [그래프 생성].
    </ConfirmModal>
  </div>
</template>
