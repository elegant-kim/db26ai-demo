<script setup lang="ts">
/**
 * OCI 환경 모니터링 › 현황 — "무엇이 켜져 있나 · 무엇이 남았나" (요청서 화면 1). 옛 Property Graph 「현황」 의 윗부분 (2026-12-01).
 * 요약 카드 → 프로젝트별 → 점검 결과. 프로젝트 행을 누르면 그 프로젝트로 걸러 「리소스」 로, 점검 항목의 [그래프] 는 Property Graph 로 넘어간다.
 */
import { computed, onMounted, watch } from 'vue'
import { Boxes, Power, Wrench, ShieldAlert, History, Share2, Orbit, RefreshCw } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Stat from '@/components/ui/Stat.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { fmtDateTime, fmtNum } from '@/lib/format'
import { RULE_LABEL, projectColorVar } from '@/lib/graph'
import { useOciMonStore } from '@/stores/ocimon'

const emit = defineEmits<{ explore: [string]; part: [string] }>()
const o = useOciMonStore()
onMounted(() => { void o.loadStatus() })
watch(() => [o.source, o.mask], () => { void o.loadStatus() })

const ov = computed(() => o.overview)
const changeText = computed(() => {
  const c = ov.value?.changes ?? {}
  const n = (c.CREATED ?? 0) + (c.UPDATED ?? 0) + (c.DELETED ?? 0)
  return { n, hint: n ? `생김 ${c.CREATED ?? 0} · 바뀜 ${c.UPDATED ?? 0} · 지워짐 ${c.DELETED ?? 0}` : (ov.value?.run && ov.value.run.runs < 2 ? '수집이 한 번뿐입니다' : '변경 없음') }
})
const color = (key: string) => `var(${projectColorVar(o.projectKeys, key)})`
function showProject(key: string) {
  Object.assign(o.filter, { project: key, type: '', managed: '', state: '', text: '' })
  emit('part', 'resources')
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <div v-if="o.lastError" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ o.lastError }}</div>
    <LoadingBlock v-if="!ov && o.busy === 'status'" label="환경 현황을 읽는 중…" />

    <template v-if="ov">
      <!-- 마지막 수집 -->
      <div class="flex flex-wrap items-center gap-2 text-sm" style="color: var(--text-secondary);">
        <template v-if="ov.run">
          <span>마지막 수집 <strong style="color: var(--text-primary);">{{ fmtDateTime(ov.run.collected_at) }}</strong> · 회차 {{ ov.run.run_id }} · 범위 <span class="font-mono text-xs">{{ ov.run.scope_root }}</span></span>
          <span v-if="ov.run.note" style="color: var(--text-muted);">— {{ ov.run.note }}</span>
        </template>
        <span v-else>수집 기록이 없습니다.</span>
        <Badge v-if="ov.masked" tone="info">가림 켜짐</Badge>
        <span class="flex-1"></span>
        <Button variant="ghost" size="sm" :busy="o.busy === 'status'" @click="o.loadStatus(true)"><RefreshCw :size="13" :stroke-width="1.75" /> 다시 읽기</Button>
      </div>

      <!-- 요약 -->
      <div class="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
        <Stat label="리소스" :value="fmtNum(ov.totals.resources)" :hint="`${ov.totals.types}종 · 프로젝트 ${ov.projects.length}`" :icon="Boxes" />
        <Stat label="켜져 있음" :value="fmtNum(ov.totals.running)" :hint="`VM ${ov.totals.running_vm} · DB ${ov.totals.running_db}`" :tone="ov.totals.running ? 'warm' : 'default'" :icon="Power" />
        <Stat label="코드 밖(수작업)" :value="fmtNum(ov.totals.unmanaged)" :hint="`자동 생성 ${ov.totals.auto_created}개는 따로`" :tone="ov.totals.unmanaged ? 'warm' : 'positive'" :icon="Wrench" />
        <Stat label="점검 결과" :value="fmtNum(ov.findings.total)" :hint="`주의 ${ov.findings.warn} · 참고 ${ov.findings.total - ov.findings.warn}`" :tone="ov.findings.warn ? 'negative' : 'positive'" :icon="ShieldAlert" />
        <Stat label="지난 수집 대비 변경" :value="fmtNum(changeText.n)" :hint="changeText.hint" :icon="History" />
        <Stat label="관계" :value="fmtNum(ov.relations.total)" :hint="`${ov.relations.by_type.length}종 — Property Graph 의 간선`" :icon="Share2" />
      </div>

      <div class="grid grid-cols-1 xl:grid-cols-5 gap-5">
        <!-- 프로젝트별 -->
        <Card title="프로젝트별" subtitle="누가 무엇을 얼마나 쓰나 — 행을 누르면 그 프로젝트의 리소스" class="xl:col-span-2">
          <table class="w-full text-sm" style="border-collapse: collapse;">
            <thead><tr class="text-xs text-left" style="color: var(--text-muted);"><th class="py-1.5 font-medium">프로젝트</th><th class="py-1.5 font-medium text-right">리소스</th><th class="py-1.5 font-medium text-right">켜짐</th><th class="py-1.5 font-medium text-right">수작업</th></tr></thead>
            <tbody>
              <tr v-for="p in ov.projects" :key="p.project_key" class="cursor-pointer prow" style="border-top: 1px solid var(--border-default);" :title="p.description ?? ''" @click="showProject(p.project_key)">
                <td class="py-1.5"><span class="inline-block w-2.5 h-2.5 rounded-full mr-2 align-middle" :style="{ background: color(p.project_key) }"></span><span style="color: var(--text-primary);">{{ p.name }}</span>
                  <span class="ml-1.5 font-mono text-xs" style="color: var(--text-muted);">{{ p.project_key }}</span></td>
                <td class="py-1.5 text-right tabular-nums">{{ p.resources }}</td>
                <td class="py-1.5 text-right tabular-nums" :style="{ color: p.running ? 'var(--accent-warm)' : 'var(--text-muted)' }">{{ p.running }}</td>
                <td class="py-1.5 text-right tabular-nums" :style="{ color: p.unmanaged ? 'var(--accent-warm)' : 'var(--text-muted)' }">{{ p.unmanaged }}</td>
              </tr>
            </tbody>
          </table>
          <div class="mt-3"><SqlBlock :code="ov.sql_executed" label="이 표의 SQL" max-height="150px" :elapsed-ms="ov.elapsed_ms" /></div>
        </Card>

        <!-- 점검 결과 -->
        <Card title="점검 결과" :subtitle="`수집할 때마다 다시 계산 — 주의 ${ov.findings.warn}건이 먼저`" :icon="ShieldAlert" class="xl:col-span-3">
          <EmptyState v-if="!ov.findings.items.length" title="걸린 것이 없습니다" compact />
          <ul v-else class="m-0 p-0 list-none flex flex-col" style="max-height: 330px; overflow: auto;">
            <li v-for="(f, i) in ov.findings.items" :key="i" class="flex items-start gap-2 py-2 text-sm" :style="{ borderTop: i ? '1px solid var(--border-default)' : 'none' }">
              <Badge :tone="f.severity === 'WARN' ? 'negative' : 'default'">{{ RULE_LABEL[f.rule_key] ?? f.rule_key }}</Badge>
              <div class="min-w-0 flex-1">
                <div><strong style="color: var(--text-primary);">{{ f.name }}</strong> <span class="text-xs" style="color: var(--text-muted);">{{ f.type }} · {{ f.project }}</span></div>
                <div style="color: var(--text-secondary);">{{ f.message }}</div>
              </div>
              <Button variant="ghost" size="sm" title="Property Graph 에서 이 리소스의 관계를 본다" @click="emit('explore', f.node_id)"><Orbit :size="13" :stroke-width="1.75" /> 그래프</Button>
            </li>
          </ul>
        </Card>
      </div>
    </template>
  </div>
</template>

<style scoped>
.prow:hover { background: var(--bg-hover); }
</style>
