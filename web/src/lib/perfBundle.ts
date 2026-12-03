// ⑥ DB성능관리 › 시스템 분석 — AWR 수집 결과(csv.zip). 화면 정의(패널 목록)는 서버가 만든다(app/perf_bundle.py).
// 화면은 패널을 그리기만 한다 — 어떤 파일을 어떤 제목 · 단위로 보여 줄지는 파서 한 곳이 안다.
import { api } from './api'

export type Cell = string | number | null
export interface Series { name: string; data: (number | null)[]; color?: string | null }
interface PanelBase { title?: string; note?: string; src?: string[]; tags?: Record<string, string> }
export interface StatsPanel extends PanelBase { type: 'stats'; items: { label: string; value: string | number; hint?: string }[] }
export interface KvPanel extends PanelBase { type: 'kv'; data: Record<string, string | number> }
export interface TablePanel extends PanelBase { type: 'table'; columns: string[]; rows: Cell[][] }
export interface ChartPanel extends PanelBase { type: 'line' | 'bar'; labels: string[]; series: Series[]; unit: string; stacked: boolean; wide: boolean }
export type Panel = StatsPanel | KvPanel | TablePanel | ChartPanel

export interface Picker { key: string; label: string; options: { value: string; label: string }[] }
export interface Screen { id: string; label: string; pickers: Picker[]; panels: Panel[] }
export interface BundleMeta {
  db_name: string; dbid: string; begin: string; end: string; instances: string[]; version: string
  collector_version: string; collected_at: string; files: number; files_with_data: number
  exa_files: number; exa_files_with_data: number; parser_basis: string; verified_note: string; version_mismatch: boolean
}
export interface BundleView { meta: BundleMeta; screens: Screen[] }
export interface BundleResult { success: boolean; filename: string; sample: boolean; elapsed_ms: number; view: BundleView; error?: string }
export interface PerfMeta { upload_enabled: boolean; max_mb: number; parser_basis: string; verified_note: string }

export const getPerfMeta = () => api.get<PerfMeta>('/api/perf/meta').then((r) => r.data)
export const loadSampleBundle = () => api.get<BundleResult>('/api/perf/bundle/sample').then((r) => r.data)
export async function uploadBundle(file: File): Promise<BundleResult> {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post<BundleResult>('/api/perf/bundle', form, { timeout: 120_000 })
  return data
}

/** 고른 값(picker)에 맞는 패널만 — 꼬리표가 없는 패널은 항상 보인다 */
export function visiblePanels(screen: Screen, picked: Record<string, string>): Panel[] {
  const keys = screen.pickers.map((p) => p.key)
  return screen.panels.filter((p) => keys.every((k) => p.tags?.[k] == null || p.tags[k] === picked[k]))
}
