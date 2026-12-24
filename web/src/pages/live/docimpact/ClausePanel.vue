<script setup lang="ts">
/** 조항 상세 — 세 화면이 함께 쓰는 옆 창. 본문(개정 전후), 요건, 참조 관계와 그 근거, 용어. 안에서 다른 조항으로 옮겨 가면 뒤로 돌아올 수 있다. */
import { computed, onBeforeUnmount, onDeactivated, onMounted, ref, watch } from 'vue'
import { ArrowLeft, X as XIcon } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { BASIS_LABEL, BASIS_TONE, CHANGE_TONE, METHOD_IDS, PICK_TONE, type Relation } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import { useDialogFocus } from '@/composables/useDialogFocus'
import PathChain from './PathChain.vue'

const props = defineProps<{ store: DocImpactStore; methods?: boolean }>()
const s = props.store
const node = computed(() => s.trail[s.trail.length - 1] ?? '')
const c = computed(() => s.clause)
const all = ref<{ out: boolean; in: boolean }>({ out: false, in: false })
const LIMIT = 8
watch(node, () => { all.value = { out: false, in: false } })
const panel = ref<HTMLElement | null>(null)
const body = ref<HTMLElement | null>(null)
useDialogFocus(() => !!node.value, panel)
watch(c, () => { if (body.value) body.value.scrollTop = 0 }, { flush: 'post' })      // 안에서 다른 조항으로 옮겨 가면 처음부터
const cut = (list: Line[], side: 'out' | 'in') => (all.value[side] || list.length <= LIMIT + 2 ? list : list.slice(0, LIMIT))

/** 처리방식 비교에서 연 조항 — 방식마다 이 조를 어떻게 처리했나 */
const results = computed(() => {
  if (!props.methods || !c.value?.internal) return []                                 // 방식이 고르는 것은 내규 조항이다
  const top = c.value.node
  return METHOD_IDS.flatMap((m) => (s.runs[m].result?.answers ?? []).map((a) => ({ m, a, pick: a.picks.find((p) => p.node === top), found: a.found.find((f) => f.node === top) })))
})
const several = computed(() => new Set(results.value.map((r) => r.a.card)).size > 1)
function said(r: (typeof results.value)[number]): string {
  if (r.pick) return r.pick.why
  if (!r.found) return r.m === 'ontology' ? '관계 없음' : '미조회'
  if (r.m === 'nlp') return `SQL 리턴 ${r.found.rows}건 (검색어 ${r.found.terms.join(', ')}), 미선정`
  if (r.m === 'vector') return `유사도 ${r.found.rank}위 (${r.found.similarity?.toFixed(3)}), ${r.found.given ? '미선정' : 'LLM 입력 제외'}`
  return r.found.note || '영향 범위 포함, 조치 없음'
}
/** 같은 관계로 같은 조항에 이어진 것은 한 줄로 묶는다 — units = 이 조의 어느 항 · 호에서 이어졌나, texts = 근거 문장 · 요건, terms = 이어 준 용어 */
interface Line { key: string; rel_name: string; other: string; other_name: string; basis: Relation['basis']; units: string[]; texts: string[]; terms: string[] }
function lines(list: Relation[], side: 'out' | 'in'): Line[] {
  const bare = (name: string) => name.replace(/^「[^」]*」 /, '')
  const top = bare(c.value?.name ?? '')
  const inner = (name: string) => { const n = bare(name); return n === top ? '' : top.startsWith('제') && n.startsWith(top) ? n.slice(top.length) : n }
  const add = (xs: string[], x: string) => { if (x && !xs.includes(x)) xs.push(x) }
  const out = new Map<string, Line>()
  for (const r of list) {
    const key = [r.rel_name, r.other, r.basis].join('|')
    const at = out.get(key) ?? { key, rel_name: r.rel_name, other: r.other, other_name: r.other_name, basis: r.basis, units: [], texts: [], terms: [] }
    out.set(key, at)
    add(at.units, inner(side === 'out' ? r.from_name : r.to_name))
    add(at.texts, r.sentence ?? '')
    for (const x of r.requirements ?? []) add(at.texts, `${x.mine.label || x.mine.text} → ${x.theirs.label || x.theirs.text}`)
    for (const t of r.terms ?? []) add(at.terms, `「${t.used}」${t.used === t.defined ? '' : ` → 「${t.defined}」`}`)
  }
  return [...out.values()]
}
const related = computed(() => (c.value ? [
  { side: 'out' as const, title: '참조 관계', list: lines(c.value.out, 'out') }, { side: 'in' as const, title: '피참조 관계', list: lines(c.value.in, 'in') },
] : []))
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && node.value) { e.stopPropagation(); s.hide() } }
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
onDeactivated(() => s.hide())                         // 페이지가 KeepAlive 라 다른 메뉴로 가도 body 에 띄운 창은 남는다
</script>

<template>
  <Teleport to="body">
    <div v-if="node" class="fixed inset-0 z-[55]" style="background: rgba(0,0,0,0.35);" @click.self="s.hide()">
      <aside ref="panel" role="dialog" aria-modal="true" aria-label="조항 상세" tabindex="-1" class="absolute right-0 top-0 bottom-0 w-full max-w-[760px] flex flex-col outline-none" style="background: var(--bg-base); box-shadow: var(--shadow-elevated);">
        <header class="flex items-center gap-2 px-5 shrink-0" style="height: 60px; border-bottom: 1px solid var(--border-default);">
          <button v-if="s.trail.length > 1" class="icon" title="이전 조항" @click="s.back()"><ArrowLeft :size="18" :stroke-width="1.75" /></button>
          <div class="min-w-0 flex-1">
            <div class="font-semibold text-base truncate" style="color: var(--text-primary);">{{ c?.name ?? '' }} <span class="font-normal" style="color: var(--text-muted);">{{ c?.title }}</span></div>
            <div v-if="c" class="text-xs truncate" style="color: var(--text-muted);">{{ c.kind_label }} · {{ c.doc_title }} · {{ c.owner ? `${c.owner} · ` : '' }}버전 {{ c.version }}{{ c.revised ? ` → ${c.revised}` : '' }}</div>
          </div>
          <button class="icon" title="닫기 (ESC)" @click="s.hide()"><XIcon :size="18" :stroke-width="1.75" /></button>
        </header>

        <div ref="body" class="flex-1 overflow-auto px-5 py-4">
          <p v-if="s.clauseError" class="m-0 text-sm" style="color: var(--accent-negative);">{{ s.clauseError }}</p>
          <LoadingBlock v-else-if="!c" compact />
          <template v-else>
            <section v-if="results.length" class="sec">
              <h4>방식별 결과</h4>
              <div v-for="(r, i) in results" :key="i" class="said">
                <div class="flex items-center gap-2"><b>{{ s.info?.methods[r.m] }}</b><Badge v-if="r.pick" :tone="PICK_TONE[r.pick.action]">{{ r.pick.action_label }}</Badge><span v-if="r.a.card_name && several" class="mut">{{ r.a.card_name }}</span></div>
                <p>{{ said(r) }}</p>
                <PathChain v-if="r.pick?.path.length" :path="r.pick.path" class="mt-2" @open="(n: string) => s.show(n)" />
              </div>
            </section>

            <section class="sec">
              <h4>본문</h4>
              <div v-for="u in c.units" :key="u.node" class="unit" :class="{ focus: u.node === c.focus && c.focus !== c.node, added: u.added }" :style="{ paddingLeft: `${10 + u.depth * 16}px` }">
                <span class="marker">{{ u.marker || u.label }}</span>
                <Badge v-for="k in u.changes" :key="k" :tone="CHANGE_TONE[k] ?? 'default'" class="mr-1.5">{{ k }}{{ u.new_label && k === '번호 변경' ? ` → ${u.new_label}` : '' }}</Badge>
                <template v-if="u.new_text"><del>{{ u.text }}</del><ins>{{ u.new_text }}</ins></template>
                <span v-else :class="{ gone: u.changes.includes('삭제') }">{{ u.text }}</span>
              </div>
            </section>

            <section v-if="c.requirements.length" class="sec">
              <h4>요건</h4>
              <table>
                <thead><tr><th>조항</th><th>요건</th><th>유형</th><th>기준 수치</th><th>이행 대상</th></tr></thead>
                <tbody>
                  <tr v-for="q in c.requirements" :key="q.node">
                    <td class="nw">{{ q.unit_name.replace(/^「[^」]*」 /, '') }}</td><td>{{ q.label }}</td><td class="nw">{{ q.kind }}</td><td class="nw">{{ q.amount ? `${q.amount} ${q.direction}` : '—' }}</td>
                    <td><div v-for="f in q.follows" :key="f.node"><button type="button" class="ref" @click="s.show(f.node)">{{ f.name }}</button><span class="mut mx-1.5">{{ f.amount || f.label }}</span><Badge :tone="f.ai ? 'warm' : 'positive'">{{ f.ai ? 'LLM 추출' : '규칙 추출' }}</Badge></div><span v-if="!q.follows.length" class="mut">—</span></td>
                  </tr>
                </tbody>
              </table>
            </section>

            <section v-for="{ side, title, list } in related" :key="side" class="sec">
              <h4>{{ title }} <span>{{ list.length }}</span></h4>
              <p v-if="!list.length" class="mut m-0 text-sm">없음</p>
              <div v-for="r in cut(list, side)" :key="r.key" class="rel">
                <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span class="rel-name">{{ r.rel_name }}</span>
                  <button type="button" class="ref" @click="s.show(r.other)">{{ r.other_name }}</button>
                  <Badge :tone="BASIS_TONE[r.basis]">{{ BASIS_LABEL[r.basis] }}</Badge>
                  <span v-if="r.units.length" class="mut">{{ side === 'in' ? '대상 ' : '' }}{{ r.units.join(', ') }}</span>
                </div>
                <p v-for="t in r.texts" :key="t">{{ t }}</p>
                <p v-if="r.terms.length">용어 {{ r.terms.join(', ') }}</p>
              </div>
              <button v-if="list.length > LIMIT + 2 && !all[side]" type="button" class="more" @click="all[side] = true">{{ list.length - LIMIT }}건 더 보기</button>
            </section>

            <section v-if="c.defines.length" class="sec">
              <h4>정의한 용어</h4>
              <div v-for="t in c.defines" :key="t.label" class="rel">
                <b>{{ t.label }}</b>
                <p v-for="m in t.matches" :key="m.node">대응 용어 <button type="button" class="ref" @click="s.show(m.node)">「{{ m.label }}」 {{ m.name }}</button></p>
                <p v-if="t.uses.length">정의에 사용한 용어 <button v-for="m in t.uses" :key="m.label" type="button" class="ref mr-1.5" :title="m.name" @click="s.show(m.node)">「{{ m.label }}」</button></p>
              </div>
            </section>
            <section v-if="c.terms.length" class="sec">
              <h4>사용한 용어 <span>{{ c.terms.length }}</span></h4>
              <div class="flex flex-wrap gap-1.5"><button v-for="t in c.terms" :key="t.label + t.node" type="button" class="term" :title="t.name" @click="s.show(t.node)">{{ t.label }}</button></div>
            </section>
          </template>
        </div>
      </aside>
    </div>
  </Teleport>
</template>

<style scoped>
.icon { padding: 6px; border: none; border-radius: var(--radius-control); background: transparent; color: var(--text-secondary); display: inline-flex; }
.icon:hover { background: var(--bg-hover); color: var(--text-primary); }
.sec + .sec { margin-top: 22px; }
h4 { margin: 0 0 8px; font-size: 13px; font-weight: 600; color: var(--text-secondary); }
h4 span { margin-left: 3px; font-weight: 500; color: var(--text-muted); font-variant-numeric: tabular-nums; }
.mut { color: var(--text-muted); font-size: 12.5px; }
.unit { padding: 5px 10px; font-size: 14px; line-height: 1.7; color: var(--text-primary); border-radius: 4px; }
.unit.focus { background: var(--accent-primary-soft); }
.unit.added { background: var(--accent-positive-soft); }
.marker { margin-right: 6px; font-weight: 600; }
del { margin-right: 6px; color: var(--accent-negative); text-decoration-thickness: 1px; }
ins { text-decoration: none; color: var(--accent-positive); }
.gone { color: var(--text-muted); text-decoration: line-through; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th { padding: 5px 8px; text-align: left; font-size: 12px; font-weight: 600; color: var(--text-muted); border-bottom: 1px solid var(--border-default); }
td { padding: 6px 8px; border-bottom: 1px solid var(--border-default); vertical-align: top; color: var(--text-primary); line-height: 1.6; }
.nw { white-space: nowrap; }
.ref { padding: 0; border: none; background: transparent; color: var(--text-primary); font-size: 13px; text-align: left; }
.ref:hover { color: var(--accent-primary); text-decoration: underline; text-underline-offset: 2px; }
.rel { padding: 7px 0; border-bottom: 1px solid var(--border-default); }
.rel p { margin: 3px 0 0; font-size: 12.5px; line-height: 1.6; color: var(--text-secondary); }
.rel b { font-size: 13px; font-weight: 500; color: var(--text-primary); }
.rel-name { min-width: 58px; font-size: 12px; color: var(--accent-info); }
.more { margin-top: 8px; padding: 0; border: none; background: transparent; color: var(--accent-primary); font-size: 12.5px; }
.term { padding: 2px 9px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-secondary); font-size: 12px; }
.term:hover { border-color: var(--accent-primary); color: var(--accent-primary); }
.said { padding: 9px 12px; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-elevated); font-size: 13px; }
.said + .said { margin-top: 6px; }
.said p { margin: 3px 0 0; line-height: 1.6; color: var(--text-secondary); }
</style>
