<script setup lang="ts">
/** 개정된 외부 규정(왼쪽 열) — 규정마다 바뀐 조와 변경 사항. 고른 조는 개정 전후 글까지 펼친다. 분석하면 조마다 정비 대상의 수와, 내규에 반영되지 않은 새 의무가 표시된다. */
import { computed, nextTick, ref, watch } from 'vue'
import { ScrollText } from 'lucide-vue-next'
import Panel from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import { CHANGE_TONE, type Card, type CardRow, type ImpactView } from '@/lib/docimpact'
import TextDiff from './TextDiff.vue'

const props = defineProps<{ cards: Card[]; selected: string; counts: Record<string, number> | null; view: ImpactView | null }>()
const emit = defineEmits<{ select: [node: string]; open: [node: string] }>()
const SHOWN = 3                                        // 접힌 조에 보일 변경의 수
const groups = computed(() => {
  const by = new Map<string, { short: string; title: string; cards: Card[] }>()
  for (const c of props.cards) {
    if (!by.has(c.doc)) by.set(c.doc, { short: c.name.match(/^「([^」]*)」/)?.[1] ?? c.doc_title, title: c.doc_title, cards: [] })
    by.get(c.doc)!.cards.push(c)
  }
  return [...by.values()]
})
const rowsOf = (c: Card) => [...c.rows].sort((a, b) => a.name.localeCompare(b.name, 'ko', { numeric: true }))
/** 접힌 조에 보일 줄 — 내용이 바뀐 것부터, 번호만 바뀐 것은 뒤에 */
const linesOf = (c: Card) => rowsOf(c).flatMap((r) => r.heads.map((h) => ({ ...h, unit: r.unit }))).sort((a, b) => Number(a.type === '번호 변경') - Number(b.type === '번호 변경'))
/** 분석이 그 조항에 붙인 표시 — 내규에 없는 새 의무, 적용 범위 밖의 변경 */
const marks = computed(() => ({
  ...Object.fromEntries((props.view?.changes ?? []).filter((c) => c.not_applicable).map((c) => [c.unit, { text: '당사 해당 없음', title: c.not_applicable, off: true }])),
  ...Object.fromEntries((props.view?.gaps ?? []).map((g) => [g.unit, { text: '미반영', title: g.requirement.label, off: false }])),
}) as Record<string, { text: string; title: string; off: boolean }>)
/** 조 안에서의 번호 — 제2-10조제1항 → 제1항 */
function within(r: CardRow, c: Card) { const l = r.new_label || r.old_label; return l.startsWith(c.label) ? l.slice(c.label.length) : l }
// 고른 조가 펼쳐지고 앞서 고른 조가 접히면서 자리가 밀린다 — 열 안에서만 다시 맞춘다(페이지는 움직이지 않는다)
const box = ref<HTMLElement | null>(null)
watch(() => props.selected, async (_, before) => {
  await nextTick()
  const at = box.value?.querySelector('.on')?.getBoundingClientRect()
  const area = box.value?.getBoundingClientRect()
  if (!box.value || !at || !area) return
  if (before === undefined && at.top < area.bottom - 160) return      // 처음 열었을 때는 맨 위부터 보인다 — 고른 조가 화면 밖일 때만 옮긴다
  if (at.top < area.top) box.value.scrollTop += at.top - area.top
  else if (at.bottom > area.bottom) box.value.scrollTop += Math.min(at.top - area.top, at.bottom - area.bottom)
}, { immediate: true })
</script>

<template>
  <Panel title="개정된 외부 규정" :icon="ScrollText">
    <template #actions><span class="total">{{ cards.length }}<small>건</small></span></template>
    <div ref="box" class="scroll">
    <button v-if="counts" type="button" class="all" :class="{ on: !selected }" :aria-pressed="!selected" @click="emit('select', '')">전체<span class="cnt">정비 대상 <b>{{ counts[''] }}</b>건</span></button>
    <section v-for="g in groups" :key="g.title">
      <p class="doc">{{ g.short }}<span v-if="g.title !== g.short">{{ g.title }}</span></p>
      <div v-for="c in g.cards" :key="c.node" class="art" :class="{ on: c.node === selected }" @click="emit('select', c.node)">
        <button type="button" class="head" :aria-pressed="c.node === selected"><span class="no">{{ c.label }}</span><span class="tt">{{ c.title }}</span><span v-if="counts" class="cnt">정비 대상 <b>{{ counts[c.node] ?? 0 }}</b>건</span></button>
        <ul v-if="c.node !== selected">
          <li v-for="(h, i) in linesOf(c).slice(0, SHOWN)" :key="i"><Badge :tone="CHANGE_TONE[h.type] ?? 'default'">{{ h.type }}</Badge><span class="one">{{ h.text }}</span><i v-if="marks[h.unit]" :class="{ off: marks[h.unit].off }" :title="marks[h.unit].title">{{ marks[h.unit].text }}</i></li>
          <li v-if="linesOf(c).length > SHOWN" class="rest">외 {{ linesOf(c).length - SHOWN }}건</li>
        </ul>
        <ul v-else class="full">
          <li v-for="r in rowsOf(c)" :key="r.unit">
            <div v-for="(h, i) in r.heads" :key="i" class="line">
              <Badge :tone="CHANGE_TONE[h.type] ?? 'default'">{{ h.type }}</Badge>
              <span><button v-if="i === 0 && within(r, c)" type="button" class="unit" @click.stop="emit('open', r.unit)">{{ within(r, c) }}</button>{{ h.text }}</span>
              <i v-if="i === 0 && marks[r.unit]" :class="{ off: marks[r.unit].off }" :title="marks[r.unit].title">{{ marks[r.unit].text }}</i>
            </div>
            <p v-if="r.old !== r.new"><TextDiff :before="r.old" :after="r.new" /></p>
          </li>
        </ul>
      </div>
    </section>
    </div>
  </Panel>
</template>

<style scoped>
.scroll { flex: 1; min-height: 0; margin: 0 -8px; padding: 0 8px 2px; overflow-y: auto; }
.total { font-size: 20px; font-weight: 600; line-height: 1.2; font-variant-numeric: tabular-nums; color: var(--text-primary); }
.total small { margin-left: 2px; font-size: 13px; font-weight: 500; }
.all { display: flex; align-items: center; justify-content: space-between; width: 100%; padding: 7px 12px; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-elevated); font-size: 13px; font-weight: 500; color: var(--text-primary); }
.doc { margin: 14px 0 6px; font-size: 13px; font-weight: 600; color: var(--text-secondary); }
.doc span { margin-left: 6px; font-size: 12px; font-weight: 400; color: var(--text-muted); }
.art { padding: 9px 12px; border: 1px solid var(--border-default); border-radius: var(--radius-control); cursor: pointer; }
.art + .art { margin-top: 6px; }
.art:hover, .all:hover { border-color: var(--border-strong); background: var(--bg-hover); }
.art.on, .all.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.head { display: flex; align-items: baseline; gap: 7px; width: 100%; padding: 0; border: none; background: transparent; text-align: left; }
.no { flex-shrink: 0; font-size: 14px; font-weight: 600; color: var(--text-primary); }
.tt { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; color: var(--text-secondary); }
.cnt { flex-shrink: 0; font-size: 12px; font-weight: 400; color: var(--text-secondary); }
.cnt b { margin: 0 1px 0 3px; font-size: 15px; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--accent-primary); }
ul { margin: 6px 0 0; padding: 0; list-style: none; }
li { display: flex; align-items: center; gap: 7px; min-width: 0; font-size: 13px; line-height: 1.5; color: var(--text-primary); }
li + li { margin-top: 4px; }
.one { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
i { flex-shrink: 0; margin-left: auto; padding: 0 6px; border: 1px solid var(--accent-primary); border-radius: 4px; font-size: 11.5px; font-style: normal; color: var(--accent-primary); }
i.off { border-color: var(--border-strong); color: var(--text-secondary); }
.rest { padding-left: 2px; font-size: 12px; color: var(--text-muted); }
.full li { display: block; }
.full li + li { margin-top: 10px; }
.line { display: flex; align-items: flex-start; gap: 7px; }
.line + .line { margin-top: 3px; }
.unit { margin-right: 6px; padding: 0; border: none; background: transparent; font-size: 13px; font-weight: 600; color: var(--text-primary); }
.unit:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
p { margin: 5px 0 0; }
.full p { padding: 8px 11px; border-radius: var(--radius-control); background: var(--bg-elevated); font-size: 13px; line-height: 1.7; color: var(--text-primary); }
</style>
