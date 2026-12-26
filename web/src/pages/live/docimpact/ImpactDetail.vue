<script setup lang="ts">
/** 고른 내규의 조(오른쪽 열) — 개정 조항에서 여기까지의 영향 경로와 판정, 개정안(신·구조문대비표), 연동 조항. */
import { computed, ref, watch } from 'vue'
import { ChevronDown, ChevronRight, FilePen, RotateCcw } from 'lucide-vue-next'
import Panel from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import { fmtDateTime } from '@/lib/format'
import { ACTION_TONE, TO_DO, type Finding, type ImpactView, type Target } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import DraftView from './DraftView.vue'
import ImpactChain from './ImpactChain.vue'

const props = defineProps<{ store: DocImpactStore; view: ImpactView | null; target: Target | null }>()
const emit = defineEmits<{ open: [node: string] }>()
const s = props.store
const item = computed(() => props.target?.item ?? null)
const todo = computed(() => !!props.target && TO_DO.includes(props.target.action))
/** 다른 개정 조항 때문에 만든 개정안은 여기서 보이지 않는다 — 지금 고른 개정과 관계가 없다. 연동 개정(ripple)은 보인다 */
const draft = computed(() => { const d = item.value ? s.impact?.advice?.items[item.value.node] : null; return d && (todo.value || d.ripple) ? d : null })
const making = computed(() => s.progress.find((p) => p.node === item.value?.node)?.state ?? '')
const gapOf = (f: Finding) => (f.kind === 'gap' ? props.view?.gaps.find((g) => f.changes.includes(g.change)) ?? null : null)
/** 바뀐 외부 조항마다 무엇이 바뀌었나 — 경로의 첫 줄에 붙인다 */
const heads = computed(() => Object.fromEntries((s.info?.cards ?? []).flatMap((c) => c.rows.map((r) => [r.unit, r.heads.map((h) => h.text).join(', ')]))))
const headOf = (f: Finding) => heads.value[f.path[f.path.length - 1]?.to] ?? ''
const more = ref(false)
const linked = ref(false)
watch(() => [item.value?.node, props.target?.findings.length], () => { more.value = false; linked.value = false })
</script>

<template>
  <Panel title="개정안" :icon="FilePen">
    <p v-if="!target || !item" class="blank">{{ view ? '내규 조항 미선택' : '분석 전' }}</p>
    <div v-else :key="item.node" class="scroll reveal">
      <div class="flex flex-wrap items-start gap-x-3 gap-y-1">
        <button type="button" class="title" @click="emit('open', item.node)">{{ item.name }}<span>{{ item.title }}</span></button>
        <Badge :tone="ACTION_TONE[target.action]">{{ target.action_label }}</Badge>
      </div>
      <div class="meta"><span v-if="item.owner_name">소관 {{ item.owner_name }}</span><span v-if="item.approval_label">승인권자 {{ item.approval_label }}</span><span v-if="item.effective">시행 {{ item.effective }}</span></div>

      <h4>영향 경로</h4>
      <div v-for="(f, i) in more ? target.findings : target.findings.slice(0, 1)" :key="i" class="cause">
        <ImpactChain :finding="f" :gap="gapOf(f)" :article="item" :head="headOf(f)" @open="(n: string) => emit('open', n)" />
        <p v-if="!gapOf(f)" class="why"><b>{{ f.kind_label }}</b>{{ f.why }}</p>
      </div>
      <button v-if="target.findings.length > 1" type="button" class="toggle" :aria-expanded="more" @click="more = !more"><component :is="more ? ChevronDown : ChevronRight" :size="13" :stroke-width="2" />{{ more ? '접기' : `그 외 사유 ${target.findings.length - 1}` }}</button>

      <template v-if="draft || todo">
        <div class="bar">
          <h4>{{ draft && !draft.table.length ? '검토 결과' : '신·구조문대비표' }}</h4>
          <Badge v-if="draft" :tone="draft.by_label.includes('LLM') ? 'warm' : 'info'">{{ draft.by_label }}</Badge>
          <Badge v-if="draft?.ripple">{{ draft.rows.length ? '연동 개정' : '현행 유지 가능' }}</Badge>
          <Badge v-if="draft && s.impact?.advice_run?.outdated" tone="warm">재생성 필요</Badge>
          <span class="flex-1"></span>
          <span class="text-xs" style="color: var(--text-muted);">{{ s.impactBusy === 'advice' && making ? making : draft?.made_at ? `생성 ${fmtDateTime(draft.made_at)}` : '' }}</span>
          <Button size="sm" variant="secondary" :disabled="!!s.impactBusy" @click="s.draft([item.node])"><RotateCcw :size="12" :stroke-width="2" /> {{ draft ? '재생성' : '생성' }}</Button>
        </div>
        <DraftView v-if="draft" :draft="draft" @open="(n: string) => emit('open', n)" />
        <p v-else class="m-0 text-sm" style="color: var(--text-muted);">미생성</p>
      </template>

      <template v-if="todo && item.followers.length">
        <button type="button" class="toggle mt-5" :aria-expanded="linked" @click="linked = !linked"><component :is="linked ? ChevronDown : ChevronRight" :size="13" :stroke-width="2" />연동 조항 {{ item.followers.length }}건</button>
        <ul v-if="linked"><li v-for="x in item.followers" :key="x.node"><i>{{ x.rel_name }}</i><button type="button" @click="emit('open', x.node)">{{ x.name }}</button></li></ul>
      </template>
    </div>
  </Panel>
</template>

<style scoped>
.scroll { flex: 1; min-height: 0; margin: 0 -8px; padding: 0 8px 2px; overflow-y: auto; }
.blank { display: flex; align-items: center; justify-content: center; flex: 1; min-height: 200px; margin: 0; border: 1px dashed var(--border-strong); border-radius: var(--radius-control); font-size: 13px; color: var(--text-muted); }
.title { flex: 1; min-width: 0; padding: 0; border: none; background: transparent; font-size: 16px; font-weight: 600; line-height: 1.45; color: var(--text-primary); text-align: left; }
.title span { margin-left: 8px; font-size: 14px; font-weight: 400; color: var(--text-secondary); }
.title:hover { color: var(--accent-primary); }
.meta { display: flex; flex-wrap: wrap; gap: 2px 14px; margin-top: 3px; font-size: 12.5px; color: var(--text-secondary); }
h4 { margin: 18px 0 8px; font-size: 13.5px; font-weight: 600; color: var(--text-primary); }
.cause + .cause { margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--border-default); }
.why { margin: 8px 0 0; font-size: 13.5px; line-height: 1.6; color: var(--text-primary); }
.why b { margin-right: 8px; padding: 1px 7px; border-radius: 4px; background: var(--bg-surface); font-size: 12px; font-weight: 500; color: var(--text-secondary); }
.toggle { display: inline-flex; align-items: center; gap: 3px; margin-top: 8px; padding: 0; border: none; background: transparent; font-size: 12.5px; color: var(--text-secondary); }
.toggle:hover { color: var(--text-primary); }
.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 18px 0 8px; }
.bar h4 { margin: 0; }
ul { margin: 6px 0 0; padding: 0; list-style: none; }
li { display: flex; gap: 8px; }
li i { flex-shrink: 0; min-width: 52px; font-size: 12px; font-style: normal; line-height: 1.9; color: var(--accent-info); }
li button { padding: 0; border: none; background: transparent; font-size: 13px; line-height: 1.75; color: var(--text-primary); text-align: left; }
li button:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.reveal { animation: reveal 0.28s ease-out; }
@keyframes reveal { from { opacity: 0; transform: translateX(-8px); } }
@media (prefers-reduced-motion: reduce) { .reveal { animation: none; } }
</style>
