// ⑥ DB성능관리 › 2.분석 — 넣은 자료(AWR 리포트 여러 장 · AWR 수집 결과 csv.zip)의 화면 정의(패널 목록)는 서버가 만든다
// (app/perf_awrset.py · app/perf_bundle.py, 종류는 app/perf_intake.py 가 알아본다).
// 화면은 패널을 그리기만 한다 — 어떤 값을 어떤 제목 · 단위로 보여 줄지는 읽는 쪽 한 곳이 안다.
import { api } from './api'

export type Cell = string | number | null
export interface Series { name: string; data: (number | null)[]; color?: string | null }
interface PanelBase { title?: string; note?: string; src?: string[]; tags?: Record<string, string> }
export interface StatsPanel extends PanelBase { type: 'stats'; items: { label: string; value: string | number; hint?: string }[] }
export interface KvPanel extends PanelBase { type: 'kv'; data: Record<string, string | number> }
export interface TablePanel extends PanelBase { type: 'table'; columns: string[]; rows: Cell[][] }
export interface ChartPanel extends PanelBase { type: 'line' | 'bar'; labels: string[]; series: Series[]; unit: string; stacked: boolean; wide: boolean }
export type Panel = StatsPanel | KvPanel | TablePanel | ChartPanel

export interface Picker { key: string; label: string; options: { value: string; label: string; hint?: string }[] }
export interface Screen { id: string; label: string; pickers: Picker[]; panels: Panel[] }
export type BundleKind = 'csvzip' | 'awrhtml'
export interface BundleMeta {
  /** 자료 종류 — csvzip: AWR 수집 결과 · awrhtml: AWR 리포트 여러 장 */
  kind: BundleKind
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
}
export type SampleKind = 'awr' | 'csv'

export const getPerfMeta = () => api.get<PerfMeta>('/api/perf/meta').then((r) => r.data)
export const loadSampleBundle = (kind: SampleKind) => api.get<BundleResult>('/api/perf/bundle/sample', { params: { kind } }).then((r) => r.data)
/** 파일 하나(zip) 또는 여러 개(AWR 리포트들). 종류는 서버가 알아본다. 리포트 수백 장은 수백 MB 라 기다리는 시간을 넉넉히 */
export async function uploadBundle(files: File[]): Promise<BundleResult> {
  const form = new FormData()
  if (files.length === 1) form.append('file', files[0])
  else for (const f of files) form.append('files', f)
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
