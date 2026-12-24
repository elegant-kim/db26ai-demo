<script setup lang="ts">
/** 정비 목록 — 왼쪽은 조치별 목록, 오른쪽은 고른 조의 사유 · 영향 경로 · 개정안 · 연동 조항. */
import { computed, ref, watch } from 'vue'
import { ListChecks, RotateCcw } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import { ACTION_TONE, TO_DO, type Action, type ImpactView, type Item } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import DraftView from './DraftView.vue'
import PathChain from './PathChain.vue'

const props = defineProps<{ store: DocImpactStore; view: ImpactView; node: string }>()
const emit = defineEmits<{ select: [node: string]; open: [node: string] }>()
const s = props.store
const action = ref<Action | 'todo' | ''>('todo')
const owner = ref('')
const owners = computed(() => [{ value: '', label: '소관 전체' }, ...[...new Set(props.view.items.map((i) => i.owner_name))].filter(Boolean).map((o) => ({ value: o, label: o }))])
const mine = (i: Item) => !owner.value || i.owner_name === owner.value
const rows = computed(() => props.view.items.filter((i) => mine(i) && (!action.value || (action.value === 'todo' ? TO_DO.includes(i.action) : i.action === action.value))))
const filters = computed(() => {
  const at = props.view.items.filter(mine)
  return [{ id: 'todo' as const, label: '정비 대상', n: at.filter((i) => TO_DO.includes(i.action)).length },
    ...props.view.summary.actions.map((a) => ({ id: a.action, label: a.label, n: at.filter((i) => i.action === a.action).length })), { id: '' as const, label: '전체', n: at.length }]
})
const item = computed(() => props.view.items.find((i) => i.node === props.node) ?? rows.value[0] ?? null)
// 주소로 들어온 조항이 지금 거른 목록에 없으면 거르기를 푼다
watch(() => props.node, (n) => { const i = props.view.items.find((x) => x.node === n); if (i && !rows.value.includes(i)) { owner.value = ''; action.value = TO_DO.includes(i.action) ? 'todo' : i.action } }, { immediate: true })
const draft = computed(() => (item.value ? s.impact?.advice?.items[item.value.node] ?? null : null))
const making = computed(() => s.progress.find((p) => p.node === item.value?.node)?.state ?? '')
const paths = ref<Record<string, boolean>>({})
</script>

<template>
  <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
    <Card class="lg:col-span-5" title="정비 목록" :icon="ListChecks">
      <template #actions><div style="width: 150px;"><SearchableSelect v-model="owner" :options="owners" :searchable="false" /></div></template>
      <div class="flex flex-wrap gap-1.5 mb-3">
        <button v-for="f in filters" :key="f.id" type="button" class="f" :class="{ on: action === f.id }" @click="action = f.id">{{ f.label }}<b>{{ f.n }}</b></button>
      </div>
      <ul class="items">
        <li v-for="i in rows" :key="i.node">
          <button type="button" :class="{ on: item?.node === i.node }" @click="emit('select', i.node)">
            <span class="flex items-center gap-2"><Badge :tone="ACTION_TONE[i.action]">{{ i.action_label }}</Badge><span class="nm">{{ i.name }}</span><span class="tt">{{ i.title }}</span></span>
            <span class="why">{{ i.findings[0]?.why }}</span>
          </button>
        </li>
        <li v-if="!rows.length" class="py-6 text-center text-sm" style="color: var(--text-muted);">해당 조항 없음</li>
      </ul>
    </Card>

    <Card v-if="item" class="lg:col-span-7 min-w-0">
      <div class="flex flex-wrap items-start gap-x-3 gap-y-2">
        <div class="flex-1 min-w-0">
          <button type="button" class="title" @click="emit('open', item.node)">{{ item.name }}<span>{{ item.title }}</span></button>
          <div class="meta"><span>{{ item.doc_kind }}</span><span>소관 {{ item.owner_name || '미정' }}</span><span v-if="item.approval_label">승인권자 {{ item.approval_label }}</span><span v-if="item.effective">시행 {{ item.effective }}</span></div>
        </div>
        <Badge :tone="ACTION_TONE[item.action]">{{ item.action_label }}</Badge>
      </div>

      <h4>사유</h4>
      <div v-for="(f, i) in item.findings" :key="`${item.node}${i}`" class="finding">
        <div class="flex flex-wrap items-center gap-2"><Badge :tone="ACTION_TONE[f.action]">{{ f.kind_label }}</Badge><button type="button" class="unit" @click="emit('open', f.unit)">{{ f.name }}</button><Badge v-if="f.ai" tone="warm">LLM 추출 관계 경유</Badge></div>
        <p>{{ f.why }}</p>
        <template v-if="f.path.length">
          <button type="button" class="toggle" :aria-expanded="paths[item.node + i] ?? i === 0" @click="paths[item.node + i] = !(paths[item.node + i] ?? i === 0)">영향 경로 {{ f.path.length }}단계 {{ (paths[item.node + i] ?? i === 0) ? '접기' : '보기' }}</button>
          <PathChain v-if="paths[item.node + i] ?? i === 0" :path="f.path" class="mt-1.5" @open="(n: string) => emit('open', n)" />
        </template>
      </div>

      <template v-if="draft || TO_DO.includes(item.action)">
        <div class="flex items-center gap-2 mt-6 mb-2">
          <h4 class="!m-0">개정안</h4>
          <Badge v-if="draft" :tone="draft.by.includes('llm') || draft.by_label.includes('LLM') ? 'warm' : 'info'">{{ draft.by_label }}</Badge>
          <Badge v-if="draft?.ripple" tone="default">연동 개정</Badge>
          <Badge v-if="draft && s.impact?.advice_run?.outdated" tone="warm">재생성 필요</Badge>
          <span class="flex-1"></span>
          <span v-if="s.impactBusy === 'advice' && making" class="text-xs" style="color: var(--text-muted);">{{ making }}</span>
          <Button size="sm" variant="secondary" :disabled="!!s.impactBusy" @click="s.draft([item.node])"><RotateCcw :size="12" :stroke-width="2" /> {{ draft ? '재생성' : '생성' }}</Button>
        </div>
        <DraftView v-if="draft" :draft="draft" @open="(n: string) => emit('open', n)" />
        <p v-else class="m-0 text-sm" style="color: var(--text-muted);">미생성</p>
      </template>

      <template v-if="item.followers.length">
        <h4>연동 조항 <span>{{ item.followers.length }}</span></h4>
        <ul class="follow"><li v-for="x in item.followers" :key="x.node"><i>{{ x.rel_name }}</i><button type="button" class="unit" @click="emit('open', x.node)">{{ x.name }}</button></li></ul>
      </template>
      <template v-if="item.sources.length">
        <h4>근거 개정 조항</h4>
        <ul class="follow"><li v-for="x in item.sources" :key="x.node"><button type="button" class="unit" @click="emit('open', x.node)">{{ x.name }}</button></li></ul>
      </template>
    </Card>
  </div>
</template>

<style scoped>
.f { padding: 3px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-secondary); font-size: 12.5px; }
.f b { margin-left: 5px; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--text-muted); }
.f.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
.f.on b { color: inherit; }
.items { margin: 0 -8px; padding: 0; list-style: none; max-height: 860px; overflow-y: auto; }
.items button { display: block; width: 100%; padding: 9px 10px; border: none; border-radius: var(--radius-control); background: transparent; text-align: left; }
.items li + li { border-top: 1px solid var(--border-default); }
.items button:hover { background: var(--bg-hover); }
.items button.on { background: var(--accent-primary-soft); }
.nm { font-size: 13.5px; font-weight: 600; color: var(--text-primary); white-space: nowrap; }
.tt { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; color: var(--text-muted); }
.why { display: block; margin-top: 3px; font-size: 12.5px; line-height: 1.55; color: var(--text-secondary); }
.title { padding: 0; border: none; background: transparent; text-align: left; font-size: 17px; font-weight: 600; color: var(--text-primary); }
.title span { margin-left: 8px; font-weight: 400; color: var(--text-muted); }
.title:hover { color: var(--accent-primary); }
.meta { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 4px; font-size: 12.5px; color: var(--text-secondary); }
h4 { margin: 24px 0 8px; font-size: 13.5px; font-weight: 600; color: var(--text-primary); }
h4 span { margin-left: 4px; font-weight: 500; color: var(--text-muted); }
.finding { padding: 10px 14px; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
.finding + .finding { margin-top: 8px; }
.finding p { margin: 5px 0 0; font-size: 13.5px; line-height: 1.6; color: var(--text-primary); }
.unit { padding: 0; border: none; background: transparent; font-size: 13px; color: var(--text-primary); text-align: left; }
.unit:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.toggle { margin-top: 5px; padding: 0; border: none; background: transparent; font-size: 12px; color: var(--accent-info); }
.follow { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 4px 18px; margin: 0; padding: 0; list-style: none; }
.follow li { display: flex; gap: 8px; }
.follow i { flex-shrink: 0; min-width: 48px; font-style: normal; font-size: 12px; line-height: 1.8; color: var(--accent-info); }
</style>
