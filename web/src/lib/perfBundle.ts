// ⑥ DB성능관리 › 1.분석 — 넣은 자료(AWR 리포트 여러 장 · sar.sh 로그 · EXAchk 결과 · AWR 수집 결과 csv.zip)의 화면 정의(패널 목록)는 서버가 만든다
// (app/perf_awrset.py · perf_sar.py · perf_exachk.py · perf_bundle.py, 종류는 app/perf_intake.py 가 알아보고 정기 점검 한 벌이면 한 정의로 모은다).
// 화면은 패널을 그리기만 한다 — 어떤 값을 어떤 제목 · 단위로 보여 줄지는 읽는 쪽 한 곳이 안다.
import { api } from './api'

export type Cell = string | number | null
export interface Series { name: string; data: (number | null)[]; color?: string | null }
/** role: summary = 자료마다의 숫자 줄(정기 점검 개요에서 자료 이름을 붙여 쌓는다) · notes = 「읽으면서 걸러 낸 것」 */
interface PanelBase { title?: string; note?: string; src?: string[]; tags?: Record<string, string>; role?: 'summary' | 'notes' }
export interface StatsPanel extends PanelBase { type: 'stats'; items: { label: string; value: string | number; hint?: string }[] }
export interface KvPanel extends PanelBase { type: 'kv'; data: Record<string, string | number> }
export interface TablePanel extends PanelBase { type: 'table'; columns: string[]; rows: Cell[][] }
export interface ChartPanel extends PanelBase { type: 'line' | 'bar'; labels: string[]; series: Series[]; unit: string; stacked: boolean; wide: boolean }
/** 글 — 머리말 붙은 단락들(EXAchk 항목의 메시지 · 상세 출력 · 조치). mono = 명령 출력처럼 줄 · 칸을 그대로 */
export interface TextPanel extends PanelBase { type: 'text'; blocks: { label: string; body: string; mono?: boolean }[] }
export type Panel = StatsPanel | KvPanel | TablePanel | ChartPanel | TextPanel

export interface Picker { key: string; label: string; options: { value: string; label: string; hint?: string }[] }
/** 정기 점검 한 벌에서 그 화면이 어느 자료의 것인지 — 화면 고르기를 자료별로 묶어 보인다 */
export type PartKind = 'awr' | 'sar' | 'exachk'
export interface Screen { id: string; label: string; pickers: Picker[]; panels: Panel[]; part?: PartKind }
export type BundleKind = 'csvzip' | 'awrhtml' | 'sar' | 'exachk' | 'hc'
export interface BundleMeta {
  /** 자료 종류 — csvzip: AWR 수집 결과 · awrhtml: AWR 리포트 여러 장 · sar: 서버 자원 로그 · exachk: EXAchk 결과 · hc: 정기 점검 한 벌(둘 이상이 섞임) */
  kind: BundleKind
  /** sar · exachk · hc 만: 머리줄 제목(AWR 이 있으면 DB 이름)과 자료마다 한 줄 */
  title?: string; parts?: { kind: PartKind; label: string }[]
  /** awrhtml 만: 읽은 리포트 수 · 걸러 낸 파일 수 · 스냅샷 간격(분) · 평균 활성 세션이 가장 높았던 구간 */
  reports?: number; skipped?: number; interval_min?: number | null; peak?: string
  db_name: string; dbid: string; begin: string; end: string; instances: string[]; version: string
  collector_version: string; collected_at: string; files: number; files_with_data: number
  exa_files: number; exa_files_with_data: number; parser_basis: string; verified_note: string; version_mismatch: boolean
}
export interface BundleView { meta: BundleMeta; screens: Screen[] }
export interface BundleResult { success: boolean; filename: string; sample: boolean; elapsed_ms: number; view: BundleView; error?: string }
export interface PerfMeta {
  upload_enabled: boolean; max_mb: number; max_files: number; max_reports: number
  parser_basis: string; verified_note: string; awr_basis: string; awr_verified_note: string
  /** zip 하나의 한도(csv.zip 이 아닌 것 — EXAchk · 리포트 묶음) */
  max_upload_mb?: number
  sar_basis?: string; sar_verified_note?: string; exachk_basis?: string; exachk_verified_note?: string
  /** AWR 리포트의 Exadata 구역 · DB 쪽 cell 통계(「Exadata」 화면)를 어디까지 확인했나 */
  exa_verified_note?: string
}
export type SampleKind = 'awr' | 'csv' | 'hc' | 'sar' | 'exachk'

export const getPerfMeta = () => api.get<PerfMeta>('/api/perf/meta').then((r) => r.data)
export const loadSampleBundle = (kind: SampleKind) => api.get<BundleResult>('/api/perf/bundle/sample', { params: { kind } }).then((r) => r.data)
/** 파일 하나(zip) 또는 여러 개. 종류는 서버가 알아본다. 리포트 수백 장 · 로그 며칠치는 수백 MB 라 기다리는 시간을 넉넉히.
 *  `ignored` = 읽는 종류가 아니라 보내지 않은 파일 이름 — 서버가 「걸러 낸 것」 에 같이 적는다 */
export async function uploadBundle(files: File[], ignored: string[] = []): Promise<BundleResult> {
  const form = new FormData()
  if (files.length === 1) form.append('file', files[0])
  else for (const f of files) form.append('files', f)
  for (const n of ignored.slice(0, 1000)) form.append('ignored', n)
  const { data } = await api.post<BundleResult>('/api/perf/bundle', form, { timeout: 600_000 })
  return data
}

/** 끌어다 놓은 것에서 파일을 모은다 — 폴더째 놓으면 그 안(하위 폴더 포함)의 파일까지 */
export async function filesFromDrop(dt: DataTransfer | null): Promise<File[]> {
  if (!dt) return []
  const entries = Array.from(dt.items ?? []).map((i) => i.webkitGetAsEntry?.()).filter((e): e is FileSystemEntry => !!e)
  if (!entries.some((e) => e.isDirectory)) return Array.from(dt.files ?? [])
  const out: File[] = []
  async function walk(e: FileSystemEntry): Promise<void> {
    if (e.isFile) { out.push(await new Promise<File>((ok, no) => (e as FileSystemFileEntry).file(ok, no))); return }
    const reader = (e as FileSystemDirectoryEntry).createReader()
    for (;;) {      // readEntries 는 한 번에 100개까지만 준다 — 빌 때까지 되부른다
      const batch = await new Promise<FileSystemEntry[]>((ok, no) => reader.readEntries(ok, no))
      if (!batch.length) break
      for (const c of batch) await walk(c)
    }
  }
  for (const e of entries) await walk(e)
  return out
}

/** 고른 값(picker)에 맞는 패널만 — 꼬리표가 없는 패널은 항상 보인다 */
export function visiblePanels(screen: Screen, picked: Record<string, string>): Panel[] {
  const keys = screen.pickers.map((p) => p.key)
  return screen.panels.filter((p) => keys.every((k) => p.tags?.[k] == null || p.tags[k] === picked[k]))
}
