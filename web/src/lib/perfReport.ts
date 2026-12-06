// ⑥ DB성능관리 › 3.보고서 — 1.분석의 화면 정의와 2.진단결과에서 사람이 정한 것으로 서버(app/perf_report.py)가 보고서 초안을 만든다.
// 서버는 남기지 않는다 — 만들 때마다 보낸다. 표본은 이름(과 두 구간), 넣은 자료는 화면 정의 중 보고서가 쓰는 것(key 가 붙은 패널 · 진단결과)만.
// 설정(종류 · 제목 · 메모 · 이름 바꾸기 …)은 2.진단결과와 같은 자리 — 이 브라우저, 자료의 지문마다(stores/perfFindings 의 report).
import { api, errorMessage } from './api'
import type { BundleView, SampleKind, SlotRange } from './perfBundle'
import type { Decision, FindingBook } from './perfFindings'

export type ReportType = 'hc' | 'urgent'
export const REPORT_TYPES: { value: ReportType; label: string; hint: string }[] = [
  { value: 'hc', label: '정기 점검 결과서', hint: '요약 → 점검 개요 → 시스템 자원 → DB 관점 → 구성 점검(EXAchk) → 진단결과 정리와 권고 → 부록' },
  { value: 'urgent', label: '급한 분석 보고', hint: '요약(증상 · 원인 후보) → 분석 구간 → 원인 좁히기(부하 → 대기 → SQL → 설정) → 그 밖의 진단결과 → 권고' },
]
/** adopted = 채택한 것만 · pending = 정하지 않은 문제 · 주의도(「확인 전」 표시) */
export type ReportInclude = 'adopted' | 'pending'

/** 보고서 설정 — 자료 한 벌마다 이 브라우저에 남는다. 별칭은 사람이 고친 것만(aliases: 원래 이름 → 별칭) */
export interface ReportPrefs {
  type?: ReportType
  include?: ReportInclude
  alias?: boolean
  aliases?: Record<string, string>
  /** 더 바꿀 말 — [원래 말, 바꿀 말(비우면 ***)]. 다른 글자에 붙어 있어도 바꾼다 */
  extra?: [string, string][]
  sql_text?: boolean
  title?: string
  memo?: string
  /** YYYY-MM-DD — 비우면 오늘 */
  date?: string
}

export interface ReportName { name: string; kind: string; kind_label: string; alias: string; default: string; count: number }
export interface ReportLeftover { name: string; kind_label: string; count: number; where: string[] }
export interface ReportResult {
  success: boolean; error?: string
  title: string; type: ReportType; date: string; md: string; html: string
  charts: { file: string; title: string }[]
  names: ReportName[]; leftover: ReportLeftover[]
  counts: { findings: number; charts: number; exachk: number; na: number; pending: number }
  elapsed_ms: number
}

/** 보낼 것 — 표본은 이름과 지금 견주는 두 구간(서버가 그 구간으로 다시 계산), 넣은 자료는 보고서가 쓰는 패널(key)과 진단결과만 */
export function reportBody(view: BundleView, sampleKind: SampleKind | undefined, book: FindingBook, prefs: ReportPrefs) {
  const cmp = view.screens.find((s) => s.id === 'compare')?.compare
  const src: Record<string, unknown> = sampleKind
    ? { sample: sampleKind, ...(cmp ? { a: cmp.a, b: cmp.b } : {}) }
    : {
        view: {
          meta: view.meta,
          findings: view.findings,
          screens: view.screens
            .map((s) => ({ id: s.id, label: s.label, compare: s.compare, panels: s.panels.filter((p) => p.key) }))
            .filter((s) => s.panels.length || s.id === 'compare'),
        },
      }
  return {
    ...src,
    decisions: flatDecisions(book, view.findings?.narrow ?? null),
    manual: book.manual,
    exachk: book.exachk,
    options: {
      type: prefs.type, include: prefs.include ?? 'adopted', alias: prefs.alias !== false, aliases: prefs.aliases ?? {},
      extra: (prefs.extra ?? []).filter(([from]) => from.trim()), sql_text: prefs.sql_text === true,
      title: prefs.title ?? '', memo: prefs.memo ?? '', date: prefs.date ?? '',
    },
  }
}

/** 2.진단결과의 결정을 서버가 읽는 모양으로 — 좁히기의 결정은 `id@a/b`(구간마다)로 남아 있어 지금 구간의 것만 골라 id 로 푼다 */
export function flatDecisions(book: FindingBook, narrow: { a: SlotRange; b: SlotRange } | null): Record<string, Decision> {
  const out: Record<string, Decision> = {}
  const suffix = narrow ? `@${narrow.a.join('-')}/${narrow.b.join('-')}` : null
  for (const [k, v] of Object.entries(book.decisions)) {
    if (!k.includes('@')) out[k] = v
    else if (suffix && k.endsWith(suffix)) out[k.slice(0, -suffix.length)] = v
  }
  return out
}

/** 채택한 것 · 정하지 않은 문제 · 주의의 수 — 「아무것도 채택하지 않았다」 를 화면이 먼저 알린다.
 *  보고서 종류가 담는 것만 센다 — 정기 점검 결과서에는 두 구간 좁히기 항목이 들어가지 않는다(서버 build_report 와 같게) */
export function adoptedCount(view: BundleView, book: FindingBook, type: ReportType): { adopted: number; undecided: number } {
  const f = view.findings
  if (!f) return { adopted: 0, undecided: 0 }
  const d = flatDecisions(book, f.narrow)
  const all = [...f.rules, ...(type === 'urgent' ? f.narrow?.items ?? [] : [])]
  return {
    adopted: all.filter((x) => d[x.id] === 'adopt' && x.verdict !== 'na').length + book.manual.filter((m) => d[m.id] === 'adopt').length,
    undecided: all.filter((x) => (x.verdict === 'bad' || x.verdict === 'warn') && !d[x.id]).length,
  }
}

export const buildReport = (body: ReturnType<typeof reportBody>) =>
  api.post<ReportResult>('/api/perf/report', body, { timeout: 120_000 }).then((r) => r.data)

/** Markdown + 차트 SVG + HTML 을 묶은 zip — 실패하면 서버가 보낸 JSON 의 error 를 꺼내 던진다(응답이 Blob 으로 온다) */
export async function reportZip(body: ReturnType<typeof reportBody>): Promise<Blob> {
  try {
    const r = await api.post<Blob>('/api/perf/report', body, { params: { format: 'zip' }, responseType: 'blob', timeout: 120_000 })
    return r.data
  } catch (e) {
    const data = (e as { response?: { data?: unknown } })?.response?.data
    if (data instanceof Blob) {
      let msg = ''
      try { msg = JSON.parse(await data.text())?.error ?? '' } catch { /* 본문이 JSON 이 아니다 — 아래의 일반 문구로 */ }
      throw new Error(msg || 'zip 을 만들지 못했습니다.')
    }
    throw new Error(errorMessage(e, 'zip 을 만들지 못했습니다.'))
  }
}

/** 미리 보기 — 받은 HTML 그대로 두되, 목차의 `#s1` 이 앱 주소로 넘어가지 않게 기준 주소만 이 문서로 둔다(내려받는 HTML 은 손대지 않는다) */
export const previewDoc = (html: string) => html.replace('<head>', '<head><base href="about:srcdoc">')

/** 파일 이름 — 보고서 제목에서 파일 이름에 못 쓰는 글자를 걷는다 */
export const reportFileName = (title: string, date: string, ext: string) =>
  `${(title || '보고서').replace(/[\\/:*?"<>|\s]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 80)}_${date}.${ext}`

export function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}
