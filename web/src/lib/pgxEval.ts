import { api } from './api'
import { postSse, type SseHandler } from '@/composables/useSse'
import { VERDICT_LABEL, cellOf, profileSummary, type EvalDone, type EvalItem, type EvalStep, type EvalTruth } from './nl2sqlEval'

/**
 * ③ Graph › Property Graph 「질문」 의 정확도 측정 — 정본 app/pgx_eval.py.
 * 판정 · 집계는 NL2SQL 측정과 같은 것(lib/nl2sqlEval)이고, 거기서의 「프로필」 자리에 안내문 설정(plain · hint)이 들어간다.
 */
export type HintMode = 'off' | 'on' | 'both'
export const HINT_OPTIONS = [{ value: 'off', label: '없이' }, { value: 'on', label: '함께' }, { value: 'both', label: '둘 다' }]
export const HINT_SETTINGS: Record<HintMode, string[]> = { off: ['plain'], on: ['hint'], both: ['plain', 'hint'] }
export const SETTING_LABEL: Record<string, string> = { plain: '안내문 없이', hint: '안내문 함께' }

export interface PgxEvalLimits { questions: number; repeats: number; calls: number; rows: number }
export interface PgxEvalMeta { success: boolean; set: string; limits: PgxEvalLimits; sample: EvalItem[]; profile: string; ready: boolean }
export interface PgxEvalDone extends EvalDone { llm_calls: number; retried: number }

export const getPgxEvalMeta = (set: string) => api.get<PgxEvalMeta>('/api/pgx/eval/meta', { params: { set } }).then((r) => r.data)
export const runPgxEval = (set: string, items: EvalItem[], hints: HintMode, repeats: number, onEvent: SseHandler, signal?: AbortSignal) =>
  postSse('/api/pgx/eval/run', { set, items, hints, repeats }, onEvent, signal)

// 표 계산 프로그램이 수식으로 읽지 않게
const csvCell = (v: unknown) => {
  let s = v == null ? '' : String(v)
  if (/^[=+\-@]/.test(s)) s = `'${s}`
  return `"${s.replace(/"/g, '""')}"`
}
export function toCsv(items: EvalItem[], steps: EvalStep[]): string {
  const head = ['질문', '안내문', '회차', '판정', '문장', '생성 시간(ms)', '실행 시간(ms)', '리턴 행 수', '오류']
  const lines = [...steps].sort((a, b) => a.index - b.index || a.profile.localeCompare(b.profile) || a.run - b.run)
    .map((s) => [items[s.index]?.question, SETTING_LABEL[s.profile], s.run, VERDICT_LABEL[s.verdict], s.sql, s.gen_ms, s.run_ms, s.rows, s.error].map(csvCell).join(','))
  return '\uFEFF' + [head.map(csvCell).join(','), ...lines].join('\r\n')
}

const md = (v: unknown) => String(v ?? '').replace(/\|/g, '\\|').replace(/\s+/g, ' ')
export function toMarkdown(o: { set: string; model: string; items: EvalItem[]; settings: string[]; steps: EvalStep[]; truth: EvalTruth[]; repeats: number; at: string }): string {
  const out = ['# SQL/PGQ 질문 정확도 측정', '', `- 측정 일시: ${o.at}`, `- 세트: ${md(o.set)} · 모델: ${md(o.model) || '—'}`,
    `- 질문 ${o.items.length}개 · 반복 ${o.repeats}회 · 회차 ${o.steps.length}개`, '',
    '| 안내문 | 정답률 | 정답 / 전체 | 열 초과 정답 | 오답 | 실행 오류 | 생성 실패 | 비교 불가 | 생성 시간 가운데값(ms) |', '|---|---|---|---|---|---|---|---|---|']
  for (const k of o.settings) {
    const s = profileSummary(o.steps, k)
    out.push(`| ${SETTING_LABEL[k]} | ${s.rate == null ? '—' : `${s.rate}%`} | ${s.correct} / ${s.total} | ${s.subset} | ${s.mismatch} | ${s.execError} | ${s.genError} | ${s.truncated} | ${s.genMedian ?? '—'} |`)
  }
  out.push('', `| # | 질문 | 정답 행 수 | ${o.settings.map((k) => SETTING_LABEL[k]).join(' | ')} |`, `|---|---|---|${o.settings.map(() => '---|').join('')}`)
  o.items.forEach((it, i) => {
    const t = o.truth.find((x) => x.index === i)
    const cells = o.settings.map((k) => {
      if (t?.error) return '—'
      const c = cellOf(o.steps, i, k)
      return `${c.correct}/${c.steps.length}`
    })
    out.push(`| ${i + 1} | ${md(it.question)} | ${t?.error ? '정답 문장 오류' : (t?.rows ?? '—')} | ${cells.join(' | ')} |`)
  })
  return out.join('\n') + '\n'
}
