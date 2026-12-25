import { api } from './api'
import { postSse, type SseHandler } from '@/composables/useSse'

/** 「정확도 측정」 — 정본 app/nl2sql_eval.py. 세트 파일은 Few-shot 일괄 등록과 같은 형식(lib/fewshot 의 parseFewshot). */
export type Verdict = 'match' | 'match_subset_cols' | 'mismatch' | 'exec_error' | 'gen_error' | 'truncated'
export interface EvalItem { question: string; sql: string }
export interface EvalLimits { questions: number; repeats: number; profiles: number; calls: number; rows: number }
/** 프로필의 설정 값 — fewshot 은 등록 건수(못 읽으면 null), extra 는 그 밖에 다른 속성, eval 은 측정용(EVAL_*). */
export interface EvalProfile { name: string; model: string; annotations: boolean; comments: boolean; fewshot: number | null; extra?: string[]; eval: boolean }
export interface EvalMeta { success: boolean; limits: EvalLimits; sample: EvalItem[]; template_url: string; profiles: EvalProfile[] | null }
export interface EvalTruth { index: number; rows: number | null; error?: string | null }
export interface EvalStep { profile: string; index: number; run: number; verdict: Verdict; gen_ms: number | null; run_ms: number | null; rows: number | null; sql: string; error?: string }
export interface EvalSample { columns: string[]; rows: unknown[][] }
export interface EvalWrong { run: number; verdict: Verdict; sql: string; error?: string | null; got_sample: EvalSample | null; truth_sample: EvalSample }
export interface EvalDone {
  profiles: { name: string; model: string }[]
  questions: { index: number; by_profile: Record<string, { first_wrong?: EvalWrong }> }[]
  elapsed_ms: number
  calls: number
}

export const VERDICT_LABEL: Record<Verdict, string> = { match: '정답', match_subset_cols: '열 초과 정답', mismatch: '오답', exec_error: '실행 오류', gen_error: '생성 실패', truncated: '비교 불가' }
export const VERDICT_COLOR: Record<Verdict, string> = { match: 'var(--accent-positive)', match_subset_cols: 'var(--accent-info)', mismatch: 'var(--accent-negative)', exec_error: 'var(--accent-warm)', gen_error: 'var(--text-muted)', truncated: 'var(--border-strong)' }
export const isCorrect = (v: Verdict) => v === 'match' || v === 'match_subset_cols'
export const annotationText = (p: EvalProfile) => (p.annotations ? '켬' : '끔')
export const fewshotText = (p: EvalProfile) => (p.fewshot == null ? '—' : `${p.fewshot}건`)
export const extraText = (p: EvalProfile) => (p.extra ?? []).join(' · ')
export const settingText = (p: EvalProfile) => [p.model || '—', `Annotation ${annotationText(p)}`, `Few-shot ${fewshotText(p)}`, ...(p.extra ?? [])].join(' · ')

export const getEvalMeta = () => api.get<EvalMeta>('/api/nl2sql/eval/meta').then((r) => r.data)
export const runEval = (items: EvalItem[], profiles: string[], repeats: number, onEvent: SseHandler, signal?: AbortSignal) =>
  postSse('/api/nl2sql/eval/run', { items, profiles, repeats }, onEvent, signal)

export function median(values: number[]): number | null {
  if (!values.length) return null
  const s = [...values].sort((a, b) => a - b)
  const m = Math.floor(s.length / 2)
  return s.length % 2 ? s[m]! : Math.round((s[m - 1]! + s[m]!) / 2)
}

/** 끝난 회차로 센 프로필별 요약 — 도는 중 · 중지한 뒤에도 같은 식이다. */
export function profileSummary(steps: EvalStep[], profile: string) {
  const mine = steps.filter((s) => s.profile === profile)
  const count = (v: Verdict) => mine.filter((s) => s.verdict === v).length
  const correct = mine.filter((s) => isCorrect(s.verdict)).length
  return {
    total: mine.length, correct, rate: mine.length ? Math.round((correct / mine.length) * 100) : null,
    subset: count('match_subset_cols'), mismatch: count('mismatch'), execError: count('exec_error'), genError: count('gen_error'), truncated: count('truncated'),
    genMedian: median(mine.filter((s) => s.gen_ms != null && s.verdict !== 'gen_error').map((s) => s.gen_ms!)),
  }
}

/** 한 칸(질문 × 프로필) — 회차 차례의 판정과 서로 다른 생성 문장. */
export function cellOf(steps: EvalStep[], index: number, profile: string) {
  const mine = steps.filter((s) => s.index === index && s.profile === profile).sort((a, b) => a.run - b.run)
  const sqls = new Map<string, { sql: string; count: number; verdicts: Verdict[]; error?: string }>()
  for (const s of mine) {
    const key = s.sql.replace(/\s+/g, ' ').trim() || s.error || ''
    const hit = sqls.get(key) ?? { sql: s.sql, count: 0, verdicts: [], error: s.error }
    hit.count += 1
    hit.verdicts.push(s.verdict)
    sqls.set(key, hit)
  }
  return { steps: mine, correct: mine.filter((s) => isCorrect(s.verdict)).length, sqls: [...sqls.values()] }
}

// 표 계산 프로그램이 수식으로 읽지 않게
const csvCell = (v: unknown) => {
  let s = v == null ? '' : String(v)
  if (/^[=+\-@]/.test(s)) s = `'${s}`
  return `"${s.replace(/"/g, '""')}"`
}
export function toCsv(items: EvalItem[], steps: EvalStep[], settings: EvalProfile[] = []): string {
  const setting = (name: string) => {
    const p = settings.find((x) => x.name === name)
    return p ? [p.model, annotationText(p), fewshotText(p), extraText(p)] : ['', '', '', '']
  }
  const head = ['질문', '프로필', '모델', 'Annotation', 'Few-shot', '속성', '회차', '판정', '문장', '생성 시간(ms)', '실행 시간(ms)', '리턴 행 수', '오류']
  const lines = [...steps].sort((a, b) => a.index - b.index || a.profile.localeCompare(b.profile) || a.run - b.run)
    .map((s) => [items[s.index]?.question, s.profile, ...setting(s.profile), s.run, VERDICT_LABEL[s.verdict], s.sql, s.gen_ms, s.run_ms, s.rows, s.error].map(csvCell).join(','))
  return '\uFEFF' + [head.map(csvCell).join(','), ...lines].join('\r\n')
}

const md = (v: unknown) => String(v ?? '').replace(/\|/g, '\\|').replace(/\s+/g, ' ')
export function toMarkdown(items: EvalItem[], profiles: { name: string; model: string; setting?: EvalProfile }[], steps: EvalStep[], truth: EvalTruth[], repeats: number, at: string): string {
  const out = ['# NL2SQL 정확도 측정', '', `- 측정 일시: ${at}`, `- 질문 ${items.length}개 · 반복 ${repeats}회 · 호출 ${steps.length}회`, '',
    '| 프로필 | 모델 | Annotation | Few-shot | 속성 | 정답률 | 정답 / 전체 | 열 초과 정답 | 오답 | 실행 오류 | 생성 실패 | 생성 시간 가운데값(ms) |', '|---|---|---|---|---|---|---|---|---|---|---|---|']
  for (const p of profiles) {
    const s = profileSummary(steps, p.name)
    out.push(`| ${md(p.name)} | ${md(p.model)} | ${p.setting ? annotationText(p.setting) : '—'} | ${p.setting ? fewshotText(p.setting) : '—'} | ${p.setting ? md(extraText(p.setting)) || '—' : '—'} | ${s.rate == null ? '—' : `${s.rate}%`} | ${s.correct} / ${s.total} | ${s.subset} | ${s.mismatch} | ${s.execError} | ${s.genError} | ${s.genMedian ?? '—'} |`)
  }
  out.push('', `| # | 질문 | 정답 행 수 | ${profiles.map((p) => md(p.name)).join(' | ')} |`, `|---|---|---|${profiles.map(() => '---|').join('')}`)
  items.forEach((it, i) => {
    const t = truth.find((x) => x.index === i)
    const cells = profiles.map((p) => {
      if (t?.error) return '—'
      const c = cellOf(steps, i, p.name)
      return `${c.correct}/${c.steps.length}`
    })
    out.push(`| ${i + 1} | ${md(it.question)} | ${t?.error ? '정답 SQL 오류' : (t?.rows ?? '—')} | ${cells.join(' | ')} |`)
  })
  return out.join('\n') + '\n'
}

export function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
