<script setup lang="ts">
/**
 * (자연어)질의 — 자연어 질문과 질의 분석(어느 개정 조항에 관한 질문이고, 어느 내규의 이름을 들었나).
 * 왼쪽 = 개정 조항(규정별, 식별된 것은 사용자가 바꾼다)과 대상 내규, 오른쪽 = 예시 질문(유형별) 또는 고른 조항의 변경 내역.
 */
import { computed, nextTick, ref, watch } from 'vue'
import { Check, History, Search, X as XIcon } from 'lucide-vue-next'
import Panel from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import { fmtMs } from '@/lib/format'
import { CHANGE_TONE, type Card } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import CardChanges from './CardChanges.vue'
import StepHead from './StepHead.vue'
import TabSummary from './TabSummary.vue'

const props = defineProps<{ store: DocImpactStore }>()
const emit = defineEmits<{ history: []; open: [node: string] }>()
const s = props.store
const current = computed(() => s.asked?.question === s.question.trim())
/** 관련 개정이 없다고 한 질문이라도 사용자가 개정 조항을 고르면 개정 대상을 묻는 것으로 실행한다 */
const kindLabel = computed(() => (s.asked && s.kind !== s.asked.kind ? '개정 대상' : s.asked?.kind_label ?? ''))
const none = computed(() => !!s.asked && current.value && s.kind === 'none')
const chosen = computed(() => (s.info?.cards ?? []).filter((c) => s.cards.includes(c.node)))
const changes = computed(() => chosen.value.reduce((n, c) => n + c.rows.length, 0))
const groups = computed(() => {
  const out: { doc: string; short: string; title: string; cards: Card[] }[] = []
  for (const c of s.info?.cards ?? []) {
    let g = out.find((x) => x.doc === c.doc)
    if (!g) out.push(g = { doc: c.doc, short: /^「([^」]+)」/.exec(c.name)?.[1] ?? c.doc_title, title: c.doc_title, cards: [] })
    g.cards.push(c)
  }
  return out
})
function toggle(node: string) { s.setCards(s.cards.includes(node) ? s.cards.filter((n) => n !== node) : [...s.cards, node]) }
/** 식별된 조항이 목록 밖에 있으면 그 자리로 — 질의 분석이 끝났을 때만 옮긴다(직접 고르는 동안에는 움직이지 않는다) */
const list = ref<HTMLElement | null>(null)
watch(() => s.asked, async () => {
  await nextTick()
  const area = list.value, at = area?.querySelector<HTMLElement>('.art.on')
  if (!area || !at) return
  const [a, b] = [area.getBoundingClientRect(), at.getBoundingClientRect()]
  if (b.top < a.top || b.bottom > a.bottom) area.scrollTop += b.top - a.top - 32
}, { immediate: true })
function example(q: string) { s.question = q; void s.ask() }

/** 오른쪽 칸 — 질의 분석이 끝나거나 개정 조항을 고르면 변경 내역으로 넘어간다 */
const side = ref<'examples' | 'changes'>('examples')
watch(() => [s.asked, s.cards.join()] as const, () => { side.value = chosen.value.length || none.value ? 'changes' : 'examples' }, { immediate: true })
</script>

<template>
  <Panel>
    <TabSummary tab="compare" />
    <div class="mb-3"><StepHead :no="1" title="자연어 질문" /></div>
    <form class="flex items-stretch gap-2" @submit.prevent="s.ask()">
      <label class="ask">
        <Search :size="17" :stroke-width="1.75" style="color: var(--text-muted);" class="shrink-0" />
        <input v-model="s.question" type="text" maxlength="400" placeholder="개정 내용에 대한 질문" aria-label="질문" />
      </label>
      <Button type="submit" :busy="s.asking" :disabled="!s.question.trim()">질의 분석</Button>
      <Button variant="secondary" @click="emit('history')"><History :size="15" :stroke-width="1.75" /> 실행 이력</Button>
    </form>
    <p v-if="s.askError" class="m-0 mt-2.5 text-sm" style="color: var(--accent-negative);">{{ s.askError }}</p>

    <div class="mt-4 grid grid-cols-1 lg:grid-cols-12 gap-5">
      <section class="lg:col-span-5 min-w-0">
        <header>
          <h4>개정 조항 <span>{{ s.info?.cards.length ?? 0 }}건, 벡터 검색과 RDF 추론의 입력</span></h4>
          <span class="flex-1"></span>
          <template v-if="s.asked && current">
            <Badge :tone="s.kind === 'none' ? 'default' : 'primary'">{{ kindLabel }}</Badge>
            <Badge v-if="s.asked.ms" tone="code">{{ fmtMs(s.asked.ms) }}</Badge>
          </template>
        </header>
        <div class="box">
          <div ref="list" class="body">
            <template v-for="g in groups" :key="g.doc">
              <p class="doc">{{ g.short }}<span v-if="g.title !== g.short">{{ g.title }}</span></p>
              <button v-for="c in g.cards" :key="c.node" type="button" class="art" :class="{ on: s.cards.includes(c.node) }" :aria-pressed="s.cards.includes(c.node)" :title="c.title" @click="toggle(c.node)">
                <span class="tick"><Check v-if="s.cards.includes(c.node)" :size="12" :stroke-width="3" /></span>
                <span class="no">{{ c.label }}</span><span class="tt">{{ c.title }}</span>
                <span class="types"><Badge v-for="t in c.types" :key="t" :tone="CHANGE_TONE[t] ?? 'default'">{{ t }}</Badge></span>
              </button>
            </template>
          </div>
          <div class="target">
            <span>대상 내규</span>
            <b v-if="!s.docs.length">전체</b>
            <button v-for="d in s.docs" v-else :key="d.code" type="button" :aria-label="`${d.title} 해제`" @click="s.dropDoc(d.code)">{{ d.title }}<XIcon :size="12" :stroke-width="2.25" /></button>
          </div>
        </div>
      </section>

      <section class="lg:col-span-7 min-w-0">
        <header>
          <button type="button" class="tab" :class="{ on: side === 'examples' }" :aria-pressed="side === 'examples'" @click="side = 'examples'">예시 질문</button>
          <button type="button" class="tab" :class="{ on: side === 'changes' }" :aria-pressed="side === 'changes'" @click="side = 'changes'">변경 내역<span v-if="changes">{{ changes }}건</span></button>
        </header>
        <div class="box">
          <div class="body full">
            <template v-if="side === 'examples'">
              <button v-for="(q, i) in s.info?.questions ?? []" :key="q.text" type="button" class="q" :class="{ on: s.question === q.text, same: i > 0 && q.type === s.info?.questions[i - 1].type }" :disabled="s.asking" @click="example(q.text)">
                <span class="type">{{ q.type }}</span><span>{{ q.text }}</span>
              </button>
            </template>
            <CardChanges v-else-if="chosen.length" :cards="chosen" @open="(n: string) => emit('open', n)" />
            <p v-else class="blank">{{ none ? '관련 개정 조항이 없습니다.' : '선택한 개정 조항 없음' }}</p>
          </div>
        </div>
      </section>
    </div>
  </Panel>
</template>

<style scoped>
.ask { flex: 1; min-width: 0; display: flex; align-items: center; gap: 8px; padding: 0 12px; height: 42px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); }
.ask:focus-within { border-color: var(--accent-primary); }
.ask input { flex: 1; min-width: 0; border: none; outline: none; background: transparent; color: var(--text-primary); font-size: 15px; }
header { display: flex; align-items: center; gap: 6px; height: 30px; margin-bottom: 6px; }
h4 { margin: 0; font-size: 13.5px; font-weight: 600; color: var(--text-primary); }
h4 span { margin-left: 3px; font-weight: 400; color: var(--text-muted); }
.tab { height: 30px; padding: 0 2px; border: none; border-bottom: 2px solid transparent; background: transparent; font-size: 13.5px; font-weight: 600; color: var(--text-muted); }
.tab + .tab { margin-left: 12px; }
.tab:hover { color: var(--text-primary); }
.tab.on { border-color: var(--accent-primary); color: var(--text-primary); }
.tab span { margin-left: 5px; font-weight: 400; }
.box { display: flex; flex-direction: column; border: 1px solid var(--border-default); border-radius: var(--radius-control); overflow: hidden; }
.body { overflow-y: auto; }
@media (min-width: 1024px) { .box { height: 274px; } .body { flex: 1; min-height: 0; } }
@media (max-width: 1023.98px) { .body.full { max-height: 300px; } }
.doc { margin: 0; padding: 6px 12px; background: var(--bg-surface); font-size: 12.5px; font-weight: 600; color: var(--text-secondary); }
.doc span { margin-left: 7px; font-size: 12px; font-weight: 400; color: var(--text-muted); }
.art { display: flex; align-items: center; gap: 8px; width: 100%; height: 34px; padding: 0 12px; border: none; background: transparent; font-size: 13px; text-align: left; }
.art + .art { border-top: 1px solid var(--border-default); }
.art:hover { background: var(--bg-hover); }
.art.on { background: var(--accent-primary-soft); }
.tick { display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; width: 16px; height: 16px; border: 1px solid var(--border-strong); border-radius: 4px; color: var(--text-on-accent); }
.on .tick { border-color: var(--accent-primary); background: var(--accent-primary); }
.no { flex-shrink: 0; min-width: 84px; font-weight: 600; color: var(--text-primary); }
.tt { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-secondary); }
.types { display: flex; flex-shrink: 0; gap: 4px; }
.target { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; min-height: 36px; margin-top: auto; padding: 5px 12px; border-top: 1px solid var(--border-default); font-size: 12.5px; }
.target > span { margin-right: 4px; color: var(--text-muted); }
.target b { font-weight: 600; color: var(--text-primary); }
.target button { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border: 1px solid var(--accent-primary); border-radius: var(--radius-control); background: var(--accent-primary-soft); font-size: 12.5px; font-weight: 500; color: var(--accent-primary); }
.q { display: flex; align-items: center; width: 100%; min-height: 34px; padding: 5px 12px; border: none; border-top: 1px solid var(--border-default); background: transparent; font-size: 13.5px; line-height: 1.5; text-align: left; color: var(--text-primary); }
.q:first-child { border-top: none; }
.q .type { flex-shrink: 0; width: 124px; font-size: 12.5px; color: var(--text-muted); }
.q.same .type { visibility: hidden; }
.q:hover:not(:disabled) { background: var(--bg-hover); }
.q.on { background: var(--accent-primary-soft); color: var(--accent-primary); font-weight: 500; }
.blank { display: flex; align-items: center; justify-content: center; height: 100%; min-height: 90px; margin: 0; font-size: 13px; color: var(--text-muted); }
</style>
