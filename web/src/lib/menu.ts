// 상단 메뉴 정의 — 순서·라벨·아이콘·이식 상태의 정본 (investhub permissions.ts 의 권한 없는 판).
// Phase 6-1(2026-09-05)로 레거시가 사라졌다 — 모든 메뉴는 라우터로 간다.
import {
  MessageSquareText, Search, Braces, Network, Zap, Activity, BookOpen, MonitorPlay, type LucideIcon,
} from 'lucide-vue-next'

export type MenuId = 'nl2sql' | 'vector' | 'duality' | 'graph' | 'productivity' | 'perf' | 'live' | 'manual'

export interface MenuDef {
  id: MenuId
  label: string        // 헤더용 짧은 라벨
  title: string        // 페이지 h1 (기능 레지스트리 tab_label 과 동일)
  subtitle: string     // h1 옆 괄호 부제
  icon: LucideIcon
  path: string
}

export const MENUS: MenuDef[] = [
  { id: 'nl2sql', label: 'NL2SQL', title: 'NL2SQL(Select AI)', subtitle: '자연어 → SQL 생성·실행', icon: MessageSquareText, path: '/nl2sql' },
  { id: 'vector', label: 'Vector Search', title: 'AI Vector Search', subtitle: '의미 검색 · 키워드 · 하이브리드 · RAG', icon: Search, path: '/vector' },
  // 2026-12-17: 「Property Graph」 → 「Graph」 — 서브 메뉴 Property Graph(SQL/PGQ) · RDF. 제목 · 부제는 Graph.vue 가 서브 메뉴에 맞춰 바꾼다
  { id: 'graph', label: 'Graph', title: 'Graph', subtitle: 'Property Graph(SQL/PGQ) · RDF(SPARQL · 추론)', icon: Network, path: '/graph' },
  // 2026-12-25: Graph 와 Duality 의 자리를 맞바꿨다(사용자 지시) — Vector Search 다음이 Graph
  { id: 'duality', label: 'Duality', title: 'JSON Relational Duality', subtitle: '관계형 ↔ JSON, 하나의 데이터', icon: Braces, path: '/duality' },
  { id: 'productivity', label: '생산성', title: '개발생산성 향상', subtitle: 'Lock-Free Reservations · Priority Transactions · OCI 환경 모니터링', icon: Zap, path: '/productivity' },
  { id: 'perf', label: 'DB성능관리', title: 'DB성능관리', subtitle: '정기 점검 · AWR 분석 — 수집 → 분석 → 진단결과 → 보고서', icon: Activity, path: '/perf' },
  // 2026-12-17: 옛 「AI Agent」 자리. 누르면 데모 목록이 펼쳐진다(TopNav) — 목록은 DB 의 LIVE_DEMO(stores/live.ts), AI Agent 는 그 한 줄이다
  { id: 'live', label: '라이브 데모', title: '라이브 데모', subtitle: '고르는 데모 — 문서 영향분석 · AI Agent', icon: MonitorPlay, path: '/live' },
  { id: 'manual', label: '매뉴얼', title: '매뉴얼', subtitle: '기능 지도 · 사용 설명서 · 현재 상태', icon: BookOpen, path: '/manual' },
]

export const menuById = (id: MenuId): MenuDef => MENUS.find((m) => m.id === id)!

/** 이식된 메뉴가 있으면 nl2sql 우선, 그다음 첫 이식 메뉴, 하나도 없으면 스타일가이드 */
export function homePath(): string { return menuById('nl2sql').path }

