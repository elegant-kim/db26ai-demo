<script setup lang="ts">
/** 변경 내역 — 개정마다 변경 이벤트(신설 · 개정 · 삭제 · 번호 변경)와 그 앞뒤 글. */
import { computed, ref } from 'vue'
import { ChevronDown, ChevronRight, GitCompareArrows } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import { CHANGE_TONE, type ChangeEvent, type ImpactView } from '@/lib/docimpact'
import TextDiff from './TextDiff.vue'

const props = defineProps<{ view: ImpactView }>()
const emit = defineEmits<{ open: [node: string] }>()
const groups = computed(() => props.view.revisions.map((r) => ({ ...r, rows: props.view.changes.filter((c) => c.revision === r.key) })))
const shut = ref<Record<string, boolean>>({})
/** 같은 조항의 개정과 번호 변경은 글이 같다 — 번호 변경 쪽은 접어 둔다 */
const twin = (c: ChangeEvent) => c.type_label === '번호 변경' && props.view.changes.some((x) => x !== c && x.unit === c.unit)
const closed = (c: ChangeEvent) => shut.value[c.key] ?? twin(c)
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card v-for="g in groups" :key="g.key" :title="g.label || g.doc_short" :subtitle="`${g.doc_title} · 시행 ${g.effective || '미정'} · 변경 ${g.rows.length}건`" :icon="GitCompareArrows">
      <div class="rows">
        <div v-for="c in g.rows" :key="c.key" class="row">
          <button type="button" class="bar" :aria-expanded="!closed(c)" @click="shut[c.key] = !closed(c)">
            <component :is="closed(c) ? ChevronRight : ChevronDown" :size="15" :stroke-width="1.75" class="shrink-0" style="color: var(--text-muted);" />
            <Badge :tone="CHANGE_TONE[c.type_label] ?? 'default'">{{ c.type_label }}</Badge>
            <span class="nm">{{ c.name }}</span><span v-if="c.old_name && c.type_label === '번호 변경'" class="mut">← {{ c.old_name.replace(/^「[^」]*」 /, '') }}</span>
            <span class="tt">{{ c.title }}</span>
            <span class="flex-1"></span>
            <span v-for="a in c.aspects" :key="a" class="asp">{{ a }}</span>
            <span class="cnt">영향 조항 <b>{{ c.reach }}</b></span><span class="cnt">정비 목록 <b>{{ c.items }}</b></span>
          </button>
          <div v-if="!closed(c)" class="body">
            <p v-if="c.old_text || c.new_text" class="text"><TextDiff :before="c.old_text" :after="c.new_text" /></p>
            <div class="sub">
              <button type="button" class="ref" @click="emit('open', c.unit)">조항 상세</button>
              <span v-if="c.note">판정 근거: {{ c.note }} <Badge v-if="c.note_ai" tone="warm">LLM 추출</Badge></span>
              <span v-if="c.actor.length">수범자 {{ c.actor.join(', ') }}</span>
              <span v-for="e in c.effective_for" :key="e.scope">{{ e.scope }} 시행 {{ e.date }}</span>
              <span v-if="c.not_applicable" style="color: var(--accent-warm);">당사 해당 없음 — {{ c.not_applicable }}</span>
            </div>
          </div>
        </div>
      </div>
    </Card>
  </div>
</template>

<style scoped>
.row + .row { border-top: 1px solid var(--border-default); }
.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; width: 100%; padding: 10px 0; border: none; background: transparent; text-align: left; }
.nm { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.tt, .mut { font-size: 13px; color: var(--text-muted); }
.asp { padding: 1px 8px; border: 1px solid var(--border-strong); border-radius: 4px; font-size: 12px; color: var(--text-secondary); }
.cnt { min-width: 78px; font-size: 12px; color: var(--text-muted); text-align: right; }
.cnt b { color: var(--text-primary); font-variant-numeric: tabular-nums; }
.body { padding: 0 0 12px 25px; }
.text { margin: 0; padding: 10px 14px; border-radius: var(--radius-control); background: var(--bg-surface); font-size: 13.5px; line-height: 1.8; color: var(--text-primary); }
.sub { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; margin-top: 7px; font-size: 12.5px; color: var(--text-secondary); }
.ref { padding: 0; border: none; background: transparent; color: var(--accent-primary); font-size: 12.5px; }
</style>
