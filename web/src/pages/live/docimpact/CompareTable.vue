<script setup lang="ts">
/**
 * 결과 비교 — 행 = 방식이 고른 내규 조항의 합집합, 열 = 방식. 개정 대상을 먼저, 그 가운데 방식마다 결과가 다른 조항부터 보이고 연동 확인은 접어 둔다.
 * 결과가 다르다 = 고른 방식이 다르거나(선정 상이), 개정 후 수치가 다르다(기준 수치 상이). 「정답 대조」 를 켜면 정답표와 비교해 검출 · 누락 · 오검출을 표시한다.
 */
import { computed, ref } from 'vue'
import { Check, ChevronDown, ChevronRight, Minus, X as XIcon } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Toggle from '@/components/ui/Toggle.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import { METHOD_IDS, amountsDiffer, basisOf, newAmount, type Answer, type MethodId, type Pick } from '@/lib/docimpact'
import type { DocImpactStore } from '@/stores/docimpact'
import StepHead from './StepHead.vue'

const props = defineProps<{ store: DocImpactStore }>()
const emit = defineEmits<{ open: [node: string] }>()
const s = props.store
const truth = ref(false)

type Mark = '' | 'hit' | 'miss' | 'wrong' | 'allowed'
interface CellView { state: 'idle' | 'fix' | 'check' | 'seen' | 'unseen'; pick?: Pick; rank: number; rows: number; given: boolean; note: string; mark: Mark; basis: string }
/** differs = 방식마다 무엇이 다른가, odd = 나머지 둘과 결과가 다른 방식 하나 */
interface Row { node: string; name: string; title: string; cells: Record<MethodId, CellView>; want: '' | 'fix' | 'check'; differs: '' | 'amount' | 'pick'; odd: MethodId | '' }
interface Group { card: string; name: string; title: string; main: Row[]; rest: Row[] }

const answers = (card: string) => Object.fromEntries(METHOD_IDS.map((m) => [m, s.runs[m].result?.answers.find((a) => a.card === card) ?? null])) as Record<MethodId, Answer | null>
const scored = computed(() => METHOD_IDS.some((m) => s.runs[m].result?.answers.some((a) => a.score)))

const groups = computed<Group[]>(() => {
  const ids = [...new Set(METHOD_IDS.flatMap((m) => s.runs[m].result?.cards ?? []))]
  return ids.map((card) => {
    const by = answers(card)
    const names = new Map<string, { name: string; title: string }>()
    for (const m of METHOD_IDS) for (const x of [...(by[m]?.found ?? []), ...(by[m]?.picks ?? [])]) names.set(x.node, { name: x.name, title: x.title })
    for (const m of METHOD_IDS) for (const [n, v] of Object.entries(s.runs[m].result?.names ?? {})) if (!names.has(n)) names.set(n, v)
    const nodes = new Set(METHOD_IDS.flatMap((m) => by[m]?.picks.map((p) => p.node) ?? []))
    const want = new Map<string, 'fix' | 'check'>()
    for (const m of METHOD_IDS) {
      const sc = by[m]?.score
      if (!sc) continue
      for (const n of [...sc.fix, ...sc.missed_fix]) want.set(n, 'fix')
      for (const n of [...sc.check, ...sc.missed_check]) if (!want.has(n)) want.set(n, 'check')
    }
    if (truth.value) for (const n of want.keys()) nodes.add(n)
    const rows = [...nodes].map((node): Row => {
      const cells = Object.fromEntries(METHOD_IDS.map((m) => [m, cell(by[m], node, want.get(node) ?? '')])) as Record<MethodId, CellView>
      return { node, name: names.get(node)?.name ?? node, title: names.get(node)?.title ?? '', want: want.get(node) ?? '', cells, ...compare(cells) }
    })
    const first = (r: Row) => METHOD_IDS.some((m) => r.cells[m].state === 'fix') || (truth.value && r.want === 'fix')
    const weight = (r: Row) => (r.differs === 'amount' ? 0 : r.differs ? 1 : 2)
    const votes = (r: Row) => METHOD_IDS.filter((m) => chosen(r.cells[m])).length
    rows.sort((a, b) => weight(a) - weight(b) || votes(b) - votes(a) || a.name.localeCompare(b.name, 'ko', { numeric: true }))
    const c = s.cardOf(card)
    const main = rows.filter(first)
    return { card, name: c?.name ?? '', title: c?.title ?? '', main: main.length ? main : rows, rest: main.length ? rows.filter((r) => !first(r)) : [] }
  })
})

const chosen = (c: CellView) => c.state === 'fix' || c.state === 'check'
const alike = (a: CellView, b: CellView) => (chosen(a) ? a.state === b.state && !(a.state === 'fix' && amountsDiffer(a.pick!.change, b.pick!.change)) : !chosen(b))
/** 실행한 방식끼리 견준다. 셋 가운데 둘이 같고 하나만 다르면 그 하나를 표시한다 */
function compare(cells: Record<MethodId, CellView>): globalThis.Pick<Row, 'differs' | 'odd'> {
  const ran = METHOD_IDS.filter((m) => cells[m].state !== 'idle')
  const pairs = ran.flatMap((a, i) => ran.slice(i + 1).map((b) => [a, b] as const)).filter(([a, b]) => !alike(cells[a], cells[b]))
  if (!pairs.length) return { differs: '', odd: '' }
  return { differs: ran.every((m) => cells[m].state === 'fix') ? 'amount' : 'pick', odd: ran.length === 3 && pairs.length === 2 ? ran.find((m) => pairs.every((p) => p.includes(m))) ?? '' : '' }
}
const opened = ref<Record<string, boolean>>({})

function cell(a: Answer | null, node: string, want: '' | 'fix' | 'check'): CellView {
  if (!a) return { state: 'idle', rank: 0, rows: 0, given: false, note: '', mark: '', basis: '' }
  const pick = a.picks.find((p) => p.node === node)
  const found = a.found.find((f) => f.node === node)
  const state = pick ? pick.action : found ? 'seen' : 'unseen'
  let mark: Mark = ''
  if (a.score) {
    if (pick) mark = a.score.wrong.includes(node) ? 'wrong' : a.score.allowed.includes(node) ? 'allowed' : 'hit'
    else if (want) mark = 'miss'
  }
  return { state, pick, rank: found?.rank ?? 0, rows: found?.rows ?? 0, given: !!found?.given, note: found?.note ?? '', mark, basis: pick?.action === 'fix' ? basisOf(a, node) : '' }
}

const totals = computed(() => Object.fromEntries(METHOD_IDS.map((m) => {
  const r = s.runs[m].result
  if (!r) return [m, null]
  const uniq = (xs: string[]) => new Set(xs).size
  const sum = (f: (a: Answer) => number) => r.answers.reduce((n, a) => n + f(a), 0)
  const sc = r.answers.filter((a) => a.score)
  const picked = r.answers.flatMap((a) => a.picks)
  const fix = new Set(picked.filter((p) => p.action === 'fix').map((p) => p.node))
  return [m, {
    found: uniq(r.answers.flatMap((a) => a.found.filter((f) => m !== 'vector' || f.given).map((f) => f.node))), fix: fix.size,
    check: uniq(picked.filter((p) => !fix.has(p.node)).map((p) => p.node)), calls: r.calls, ms: r.elapsed_ms,
    score: sc.length ? { fix: sum((a) => a.score?.fix.length ?? 0), want: sum((a) => a.score?.want_fix ?? 0), right: sum((a) => a.score?.right.length ?? 0), check: sum((a) => a.score?.check.length ?? 0), wantCheck: sum((a) => a.score?.want_check ?? 0), wrong: sum((a) => a.score?.wrong.length ?? 0) } : null,
  }]
})) as Record<MethodId, { found: number; fix: number; check: number; calls: number; ms: number; score: { fix: number; want: number; right: number; check: number; wantCheck: number; wrong: number } | null } | null>)

const SEEN: Record<MethodId, (c: CellView) => string> = {
  nlp: (c) => `조회됨 (${c.rows}건), 미선정`,
  vector: (c) => (c.given ? `조회됨 (${c.rank}위), 미선정` : `${c.rank}위, LLM 입력 제외`),
  ontology: (c) => c.note || '영향 범위 포함, 조치 없음',
}
const note = (p: Pick) => p.change || p.why || (p.via_name ? `선행 개정 조항과 연결 — ${p.via_name}` : '')
/** 개정 후 수치를 굵게 — 기준 수치가 다른 행에서만 */
function parts(text: string, on: boolean): { t: string; b: boolean }[] {
  const v = on ? newAmount(text) : ''
  const at = v ? new RegExp(`(${[...v].map((c) => c.replace(/[.%]/g, '\\$&')).join('[\\s,]*')})(?!.*\\1)`, 's').exec(text) : null
  return at ? [{ t: text.slice(0, at.index), b: false }, { t: at[1], b: true }, { t: text.slice(at.index + at[1].length), b: false }] : [{ t: text, b: false }]
}
const DIFFERS = { amount: '기준 수치 상이', pick: '선정 상이' }
const UNSEEN: Record<MethodId, string> = { nlp: '미조회', vector: '미조회', ontology: '관계 없음' }
</script>

<template>
  <Card>
    <template #header><StepHead :no="3" title="결과 비교" /></template>
    <template #actions><Toggle v-if="scored" v-model="truth" label="정답 대조" /></template>
    <div class="wrap">
      <table>
        <thead>
          <tr><th class="first">내규 조항</th><th v-for="m in METHOD_IDS" :key="m" :class="{ off: !totals[m] }">{{ s.info?.methods[m] }}</th></tr>
        </thead>
        <tbody class="sum">
          <tr><td>조회된 조항</td><td v-for="m in METHOD_IDS" :key="m">{{ totals[m] ? `${fmtNum(totals[m]!.found)}개 조` : '—' }}</td></tr>
          <tr><td>개정 대상</td><td v-for="m in METHOD_IDS" :key="m"><b v-if="totals[m]">{{ totals[m]!.fix }}</b><template v-else>—</template></td></tr>
          <tr><td>연동 확인</td><td v-for="m in METHOD_IDS" :key="m"><b v-if="totals[m]">{{ totals[m]!.check }}</b><template v-else>—</template></td></tr>
          <template v-if="truth">
            <tr><td>개정 대상 검출</td><td v-for="m in METHOD_IDS" :key="m"><template v-if="totals[m]?.score"><b>{{ totals[m]!.score!.fix }}</b> / {{ totals[m]!.score!.want }}</template><template v-else>—</template></td></tr>
            <tr><td>개정 내용 일치</td><td v-for="m in METHOD_IDS" :key="m"><template v-if="totals[m]?.score"><b>{{ totals[m]!.score!.right }}</b> / {{ totals[m]!.score!.want }}</template><template v-else>—</template></td></tr>
            <tr><td>연동 확인 검출</td><td v-for="m in METHOD_IDS" :key="m"><template v-if="totals[m]?.score"><b>{{ totals[m]!.score!.check }}</b> / {{ totals[m]!.score!.wantCheck }}</template><template v-else>—</template></td></tr>
            <tr><td>오검출</td><td v-for="m in METHOD_IDS" :key="m"><template v-if="totals[m]?.score"><b :style="{ color: totals[m]!.score!.wrong ? 'var(--accent-negative)' : undefined }">{{ totals[m]!.score!.wrong }}</b></template><template v-else>—</template></td></tr>
          </template>
          <tr><td>방식별 LLM 호출</td><td v-for="m in METHOD_IDS" :key="m">{{ totals[m] ? `${totals[m]!.calls}회` : '—' }}</td></tr>
          <tr><td>응답 시간</td><td v-for="m in METHOD_IDS" :key="m">{{ totals[m] ? fmtMs(totals[m]!.ms) : '—' }}</td></tr>
          <tr><td>질의 분석</td><td>없음, 질문 원문</td><td colspan="2">공통<template v-if="s.asked?.calls">, LLM 호출 {{ s.asked.calls }}회, {{ fmtMs(s.asked.ms) }}</template></td></tr>
        </tbody>
        <tbody v-for="g in groups" :key="g.card">
          <tr v-if="groups.length > 1"><td colspan="4" class="group">{{ g.name }}<span>{{ g.title }}</span></td></tr>
          <tr v-for="r in opened[g.card] ? [...g.main, ...g.rest] : g.main" :key="r.node" class="row" @click="emit('open', r.node)">
            <td class="first"><button type="button" class="ref">{{ r.name }}</button><span v-if="r.title && !r.name.includes(r.title)" class="title">{{ r.title }}</span>
              <Badge v-if="truth && r.want" :tone="r.want === 'fix' ? 'negative' : 'info'" class="ml-1.5">정답 {{ r.want === 'fix' ? '개정 대상' : '연동 확인' }}</Badge>
              <Badge v-if="r.differs" tone="warm" class="ml-1.5">{{ DIFFERS[r.differs] }}</Badge>
            </td>
            <td v-for="m in METHOD_IDS" :key="m" :class="['cell', truth ? r.cells[m].mark : r.odd === m ? 'odd' : '']">
              <template v-if="r.cells[m].state === 'idle'"><Minus :size="14" :stroke-width="1.75" style="color: var(--text-muted);" /></template>
              <template v-else-if="r.cells[m].pick">
                <span class="tag" :class="r.cells[m].state"><component :is="truth && r.cells[m].mark === 'wrong' ? XIcon : Check" :size="12" :stroke-width="2.5" />{{ r.cells[m].pick!.action_label }}</span>
                <span v-if="truth && r.cells[m].mark === 'wrong'" class="flag">오검출</span>
                <p v-if="note(r.cells[m].pick!)" class="note"><template v-for="(p, k) in parts(note(r.cells[m].pick!), r.differs === 'amount' || r.odd === m)" :key="k"><strong v-if="p.b">{{ p.t }}</strong><template v-else>{{ p.t }}</template></template></p>
                <p v-if="r.cells[m].basis" class="basis">{{ r.cells[m].basis }}</p>
              </template>
              <template v-else><span class="gone">{{ r.cells[m].state === 'seen' ? SEEN[m](r.cells[m]) : UNSEEN[m] }}</span><span v-if="truth && r.cells[m].mark === 'miss'" class="flag">누락</span></template>
            </td>
          </tr>
          <tr v-if="!g.main.length"><td colspan="4" class="empty">선정된 내규 조항 없음</td></tr>
          <tr v-if="g.rest.length"><td colspan="4" class="fold"><button type="button" :aria-expanded="!!opened[g.card]" @click="opened[g.card] = !opened[g.card]"><component :is="opened[g.card] ? ChevronDown : ChevronRight" :size="14" :stroke-width="2" />연동 확인 조항 {{ g.rest.length }}건</button></td></tr>
        </tbody>
      </table>
    </div>
  </Card>
</template>

<style scoped>
.wrap { overflow-x: auto; }
table { width: 100%; min-width: 860px; border-collapse: collapse; table-layout: fixed; font-size: 13px; }
th { padding: 8px 12px; text-align: left; font-size: 13px; font-weight: 600; color: var(--text-primary); border-bottom: 1px solid var(--border-strong); }
th.off { color: var(--text-muted); font-weight: 500; }
.first { width: 28%; }
td { padding: 8px 12px; border-bottom: 1px solid var(--border-default); vertical-align: top; color: var(--text-primary); line-height: 1.55; }
.sum td { padding: 5px 12px; font-variant-numeric: tabular-nums; border-bottom-color: transparent; }
.sum td:first-child { color: var(--text-secondary); font-size: 12.5px; }
.sum tr:last-child td { padding-bottom: 10px; border-bottom: 1px solid var(--border-strong); }
.sum b { font-size: 15px; }
.group { padding-top: 14px; font-weight: 600; background: var(--bg-surface); }
.group span { margin-left: 6px; font-weight: 400; color: var(--text-muted); }
.row { cursor: pointer; }
.row:hover td { background: var(--bg-hover); }
.ref { padding: 0; border: none; background: transparent; color: var(--text-primary); font-weight: 500; text-align: left; }
.row:hover .ref { color: var(--accent-primary); }
.title { margin-left: 6px; color: var(--text-muted); font-size: 12.5px; }
.tag { display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; border-radius: var(--radius-pill); font-size: 12px; font-weight: 500; white-space: nowrap; }
.tag.fix { background: var(--accent-negative-soft); color: var(--accent-negative); }
.tag.check { background: var(--accent-info-soft); color: var(--accent-info); }
.note { margin: 4px 0 0; font-size: 12px; line-height: 1.5; color: var(--text-secondary); display: -webkit-box; -webkit-line-clamp: 3; line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.gone { font-size: 12.5px; color: var(--text-muted); }
.flag { margin-left: 6px; font-size: 12px; font-weight: 600; color: var(--accent-negative); }
.note strong { font-weight: 700; white-space: nowrap; color: var(--accent-primary); }
.basis { margin: 2px 0 0; font-size: 12px; color: var(--text-muted); }
.cell.odd { background: var(--accent-primary-soft); }
.fold { padding: 0; }
.fold button { display: flex; align-items: center; gap: 6px; width: 100%; padding: 9px 12px; border: none; background: transparent; font-size: 12.5px; color: var(--text-secondary); }
.fold button:hover { color: var(--accent-primary); }
.cell.miss, .cell.wrong { background: var(--accent-negative-soft); }
.cell.hit { background: var(--accent-positive-soft); }
.empty { text-align: center; color: var(--text-muted); padding: 16px; }
</style>
