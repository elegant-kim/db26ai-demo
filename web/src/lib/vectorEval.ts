import { api } from './api'
import { postSse, type SseHandler } from '@/composables/useSse'

/** 「정확도 측정」(② Vector Search) — 정본 app/vector_eval.py. */
export type EvalMode = 'vector' | 'keyword' | 'hybrid' | 'hvi'
export const MODE_LABEL: Record<EvalMode, string> = { vector: '의미 검색', keyword: '키워드 검색', hybrid: '수동 하이브리드', hvi: '하이브리드 인덱스' }
export const MODES = Object.keys(MODE_LABEL) as EvalMode[]

export interface EvalItem { question: string; doc: string; page?: string; expect?: string }
export interface EvalRow extends EvalItem { row: number; error: string | null }
export interface EvalLimits { questions: number; repeats: number; searches: number; modes: number; top_k: number }
export interface EvalQuestion { index: number; docs: number; error?: string }
export interface EvalChunk { rank: number; file: string | null; page: number | null; text: string; hit: boolean }
export interface EvalStep { index: number; mode: EvalMode; run: number; rank: number | null; ms: number; chunks: EvalChunk[]; rewritten?: string; error?: string; rewrite_error?: string; rerank_error?: string }
export interface EvalDone { searches: number; elapsed_ms: number }
export interface EvalOptions { modes: EvalMode[]; rewrite: boolean; rerank: boolean; repeats: number }

export const getEvalMeta = () => api.get<{ success: boolean; limits: EvalLimits; sample: EvalItem[] }>('/api/vector/eval/meta').then((r) => r.data)
export const parseEvalFile = (file: File) => {
  const fd = new FormData()
  fd.append('file', file)
  return api.post<{ success: boolean; filename: string; rows: EvalRow[]; error?: string }>('/api/vector/eval/parse', fd).then((r) => r.data)
}
export const runEval = (items: EvalItem[], o: EvalOptions, onEvent: SseHandler, signal?: AbortSignal) =>
  postSse('/api/vector/eval/run', { items, ...o }, onEvent, signal)

/** 끝난 검색으로 센 방식별 요약 — 오류는 분모에서 빼고 따로 센다. 서버 app/vector_eval.py 의 metrics 와 같은 식. */
export function modeSummary(steps: EvalStep[], mode: EvalMode) {
  const mine = steps.filter((s) => s.mode === mode)
  const ok = mine.filter((s) => !s.error)
  const within = (k: number) => ok.filter((s) => s.rank != null && s.rank <= k).length
  return {
    total: ok.length, hit1: within(1), hit3: within(3), hit10: within(10),
    mrr: ok.length ? ok.reduce((a, s) => a + (s.rank ? 1 / s.rank : 0), 0) / ok.length : null,
    errors: mine.length - ok.length,
    llmFailed: mine.filter((s) => s.rewrite_error || s.rerank_error).length,
  }
}

/** 한 칸(질문 × 방식) — 회차 차례. */
export const cellOf = (steps: EvalStep[], index: number, mode: EvalMode) =>
  steps.filter((s) => s.index === index && s.mode === mode).sort((a, b) => a.run - b.run)
export const rankText = (s: EvalStep) => (s.error ? '오류' : s.rank == null ? '없음' : `${s.rank}위`)

// 표 계산 프로그램이 수식으로 읽지 않게
const csvCell = (v: unknown) => {
  let s = v == null ? '' : String(v)
  if (/^[=+\-@]/.test(s)) s = `'${s}`
  return `"${s.replace(/"/g, '""')}"`
}
const csvText = (lines: unknown[][]) => '\uFEFF' + lines.map((l) => l.map(csvCell).join(',')).join('\r\n')

export const templateCsv = () => csvText([['question', 'doc', 'page', 'expect'], ['질문', '파일 이름 일부', '12-14', '표현1|표현2']])

export function toCsv(items: EvalItem[], steps: EvalStep[]): string {
  const sorted = [...steps].sort((a, b) => a.index - b.index || a.mode.localeCompare(b.mode) || a.run - b.run)
  return csvText([
    ['질문', 'doc', 'page', 'expect', '검색 방식', '회차', '정답 순위', '소요 시간(ms)', '재작성한 질의', '오류'],
    ...sorted.map((s) => {
      const it = items[s.index]
      return [it?.question, it?.doc, it?.page, it?.expect, MODE_LABEL[s.mode], s.run, s.error ? '' : (s.rank ?? '없음'), s.ms, s.rewritten, s.error || s.rewrite_error || s.rerank_error]
    }),
  ])
}

const md = (v: unknown) => String(v ?? '').replace(/\|/g, '\\|').replace(/\s+/g, ' ')
export function toMarkdown(items: EvalItem[], o: EvalOptions, steps: EvalStep[], topK: number, at: string): string {
  const out = ['# AI Vector Search 정확도 측정', '', `- 측정 일시: ${at}`,
    `- 질문 ${items.length}개 · 반복 ${o.repeats}회 · 검색 ${steps.length}회 · top_k ${topK}`,
    `- 질의 재작성 ${o.rewrite ? '켬' : '끔'} · 재정렬 ${o.rerank ? '켬' : '끔'}`, '',
    '| 검색 방식 | 1위 안 | 3위 안 | 10위 안 | MRR | 검색 오류 | LLM 실패 |', '|---|---|---|---|---|---|---|']
  for (const m of o.modes) {
    const s = modeSummary(steps, m)
    out.push(`| ${MODE_LABEL[m]} | ${s.hit1} / ${s.total} | ${s.hit3} / ${s.total} | ${s.hit10} / ${s.total} | ${s.mrr == null ? '—' : s.mrr.toFixed(3)} | ${s.errors} | ${s.llmFailed} |`)
  }
  out.push('', `| # | 질문 | ${o.modes.map((m) => MODE_LABEL[m]).join(' | ')} |`, `|---|---|${o.modes.map(() => '---|').join('')}`)
  items.forEach((it, i) => {
    out.push(`| ${i + 1} | ${md(it.question)} | ${o.modes.map((m) => cellOf(steps, i, m).map(rankText).join(' · ') || '—').join(' | ')} |`)
  })
  return out.join('\n') + '\n'
}
