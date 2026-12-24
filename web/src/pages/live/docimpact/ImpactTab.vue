<script setup lang="ts">
/** 영향도 분석 — 개정을 골라 실행하고 정비 목록 · 변경 내역 · 미반영 의무 · 정비 순서 · 내규 간 불일치를 본다. 안쪽 나눔은 `&part=`, 고른 조항은 `&node=`. */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AlertTriangle, Check, Download, FileSearch, FileText, Play } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Segmented from '@/components/demo/Segmented.vue'
import { useSubTab } from '@/composables/useSubTab'
import { fmtDateTime, fmtMs, fmtNum } from '@/lib/format'
import { IMPACT_PARTS, spaceUrl, type ImpactPart } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import ImpactItems from './ImpactItems.vue'
import ImpactChanges from './ImpactChanges.vue'
import ImpactGaps from './ImpactGaps.vue'
import ImpactOrder from './ImpactOrder.vue'
import ImpactConflicts from './ImpactConflicts.vue'

const props = defineProps<{ store: DocImpactStore }>()
const s = props.store
const route = useRoute()
const router = useRouter()
const { sub: part, set: setPart } = useSubTab<ImpactPart>(IMPACT_PARTS.map((p) => p.id), 'items', 'part', '/live')

const chosen = ref<string[]>([])
watch(() => s.info?.revisions, (v) => { if (v && !chosen.value.length) chosen.value = v.map((r) => r.key) }, { immediate: true })
function toggle(k: string) { chosen.value = chosen.value.includes(k) ? chosen.value.filter((x) => x !== k) : [...chosen.value, k] }
onMounted(async () => { await s.loadImpact(); if (route.query.run && route.query.sub === 'impact' && !s.impact?.view) void run() })
async function run() { const all = s.info?.revisions.length === chosen.value.length; await s.analyze(all ? [] : chosen.value) }

const v = computed(() => s.impact?.view ?? null)
const head = computed(() => s.impact?.run ?? null)
const stats = computed(() => {
  if (!v.value) return []
  const x = v.value
  return [
    { label: '변경 이벤트', value: x.changes.length, hint: `개정 ${x.revisions.length}건`, part: 'changes' },
    { label: '영향 조항', value: x.summary.reached, hint: `내규 ${x.items.length}개 조`, part: 'items' },
    { label: '정비 대상', value: x.summary.todo, hint: `문서 ${x.summary.documents}건 — ${Object.entries(x.summary.owners).map(([o, n]) => `${o} ${n}`).join(', ')}`, part: 'items', main: true },
    { label: '미반영 의무', value: x.gaps.length, hint: '', part: 'gaps' },
    { label: '내규 간 불일치', value: x.conflicts.length, hint: '', part: 'conflicts' },
  ]
})
const counts = computed((): Record<ImpactPart, number> => ({
  items: v.value?.items.length ?? 0, changes: v.value?.changes.length ?? 0, gaps: v.value?.gaps.length ?? 0, order: v.value?.phases.length ?? 0, conflicts: v.value?.conflicts.length ?? 0,
}))

// 고른 조항 — 주소에 남긴다(링크 하나로 그 조항까지 열린다)
const node = computed(() => (typeof route.query.node === 'string' ? `d:${route.query.node.replace(/^d:/, '')}` : ''))
function select(n: string) { void router.replace({ query: { ...route.query, part: 'items', node: n.replace(/^d:/, '') } }); part.value = 'items' }
const open = (n: string) => { void s.show(n) }
const busyText = computed(() => { const done = s.progress.filter((p) => p.state === '완료').length; return s.progress.length ? `${done} / ${s.progress.length}` : '' })
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card>
      <div class="flex flex-wrap items-center gap-x-4 gap-y-3">
        <span class="lab">개정</span>
        <div class="flex-1 min-w-0 flex flex-wrap gap-2">
          <button v-for="r in s.info?.revisions ?? []" :key="r.key" type="button" class="rev" :class="{ on: chosen.includes(r.key) }" :aria-pressed="chosen.includes(r.key)" :title="r.doc_title" @click="toggle(r.key)">
            <Check v-if="chosen.includes(r.key)" :size="13" :stroke-width="2.25" /><span class="font-medium">{{ r.label || r.doc_short }}</span><span class="d">시행 {{ r.effective || '미정' }} · 변경 {{ r.changes }}건</span>
          </button>
        </div>
        <Button :busy="s.impactBusy === 'run'" :disabled="!chosen.length || !!s.impactBusy" @click="run"><Play :size="14" :stroke-width="2" /> 분석 실행</Button>
      </div>
      <div v-if="head" class="mt-3 pt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs" style="border-top: 1px solid var(--border-default); color: var(--text-muted);">
        <span>분석 일시 <b>{{ fmtDateTime(head.created_at) }}</b></span>
        <span>응답 시간 <b>{{ fmtMs(head.elapsed_ms) }}</b></span>
        <span v-if="v?.queries">SPARQL <b>{{ v.queries.length }}건, {{ fmtNum(v.queries.reduce((n, q) => n + q.count, 0)) }}행</b></span>
        <Badge v-if="s.impact?.outdated" tone="warm">그래프 변경됨</Badge>
        <span class="flex-1"></span>
        <Button size="sm" variant="secondary" :busy="s.impactBusy === 'advice'" :disabled="!!s.impactBusy" @click="s.draft()"><FileText :size="13" :stroke-width="1.75" /> 개정안 {{ s.impact?.advice ? '재생성' : '생성' }}<template v-if="s.impactBusy === 'advice'"> {{ busyText }}</template></Button>
        <a class="dl" :href="spaceUrl(s.space, '/report')" download><Download :size="13" :stroke-width="1.75" /> 보고서</a>
      </div>
    </Card>

    <div v-if="s.impactError" class="err"><AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" />{{ s.impactError }}</div>
    <Card v-if="s.impactBusy === 'load' || (s.impactBusy === 'run' && !v)"><LoadingBlock :label="s.impactBusy === 'run' ? '영향도 분석 실행 중' : '조회 중'" /></Card>
    <Card v-else-if="!v"><EmptyState :icon="FileSearch" title="영향도 분석 결과 없음" /></Card>
    <template v-else>
      <div class="stats">
        <button v-for="x in stats" :key="x.label" type="button" class="stat" :class="{ main: x.main }" @click="setPart(x.part as ImpactPart)">
          <span class="l">{{ x.label }}</span><span class="n">{{ fmtNum(x.value) }}</span><span class="h">{{ x.hint }}</span>
        </button>
      </div>
      <Segmented :options="IMPACT_PARTS.map((p) => ({ value: p.id, label: `${p.label} ${counts[p.id]}` }))" :model-value="part" @update:model-value="(x: string) => setPart(x as ImpactPart)" />
      <ImpactItems v-if="part === 'items'" :store="s" :view="v" :node="node" @select="select" @open="open" />
      <ImpactChanges v-else-if="part === 'changes'" :view="v" @open="open" />
      <ImpactGaps v-else-if="part === 'gaps'" :view="v" @open="open" @select="select" />
      <ImpactOrder v-else-if="part === 'order'" :view="v" @select="select" />
      <ImpactConflicts v-else :view="v" @open="open" />
    </template>
  </div>
</template>

<style scoped>
.lab { font-size: 12px; color: var(--text-muted); }
.rev { display: inline-flex; align-items: center; gap: 7px; padding: 6px 12px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-secondary); font-size: 13px; }
.rev:hover { border-color: var(--accent-primary); }
.rev.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
.rev .d { font-size: 12px; opacity: 0.8; }
b { font-weight: 500; color: var(--text-secondary); }
.dl { display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: var(--radius-control); background: var(--bg-surface); color: var(--text-primary); font-size: 12px; font-weight: 500; box-shadow: inset 0 0 0 1px var(--border-strong); }
.err { display: flex; gap: 8px; padding: 10px 12px; border-left: 3px solid var(--accent-negative); border-radius: var(--radius-control); background: var(--accent-negative-soft); color: var(--text-primary); font-size: 13px; }
.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }
.stat { display: grid; grid-template-columns: 1fr auto; align-items: baseline; gap: 2px 8px; padding: 14px 18px; border: 1px solid var(--border-default); border-radius: var(--radius-card); background: var(--bg-elevated); box-shadow: var(--shadow-card); text-align: left; }
.stat:hover { border-color: var(--border-strong); }
.stat .l { font-size: 13px; color: var(--text-secondary); }
.stat .n { font-size: 24px; font-weight: 600; line-height: 1.2; color: var(--text-primary); font-variant-numeric: tabular-nums; }
.stat.main .n { color: var(--accent-primary); }
.stat .h { grid-column: 1 / -1; min-height: 18px; font-size: 12px; color: var(--text-muted); }
</style>
