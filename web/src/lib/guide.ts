import { api } from './api'
import type { MenuId } from './menu'

/** 매뉴얼 탭 · ⌘K 팔레트의 데이터 — 정본은 Python (app/feature_registry.py · app/routes.py 의 화이트리스트, 설계서 D5) */
/** file = 파일 번호(prefix) — 문서 속 「05_….md」 링크를 이 key 로 바꾼다(lib/guideDoc.ts) */
export interface DocMeta { key: string; title: string; subtitle: string; available: boolean; file?: string }
/** images = 문서가 쓰는 그림(`img/…`)마다 [너비, 높이] — 그림이 들어오기 전에 자리를 잡는다(app/guide_docs.py) */
export interface GuideDoc { key: string; title: string; subtitle: string; content: string; images?: Record<string, [number, number]> }
export interface FeatureItem { tab: string; tab_label: string; name: string; desc: string; how: string; path: string; keyword: string }
export interface FeatureGroup { tab: string; tab_label: string; items: FeatureItem[] }

export const getGuideDocs = () => api.get<{ success: boolean; guides: DocMeta[]; docs: DocMeta[] }>('/api/guide/docs').then((r) => r.data)
export const getGuideDoc = (key: string) => api.get<{ success: boolean; error?: string } & GuideDoc>(`/api/guide/docs/${encodeURIComponent(key)}`).then((r) => r.data)
export const getFeatures = () => api.get<{ success: boolean; groups: FeatureGroup[]; total: number }>('/api/guide/features').then((r) => r.data)

/** 레지스트리의 탭 id → 화면 메뉴 id. 2026-12-03 부터 둘이 같다(옛 'extra' → 'perf') */
export const tabToMenuId = (tab: string): MenuId => tab as MenuId
