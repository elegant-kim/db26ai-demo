import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { MENUS, homePath } from '@/lib/menu'
import { PERF_OLD_TABS } from '@/lib/perf'

// 페이지는 lazy — 탭별 chunk.
const routes: RouteRecordRaw[] = [
  { path: '/', redirect: () => homePath() },
  { path: '/nl2sql', component: () => import('@/pages/Nl2sql.vue'), meta: { menu: 'nl2sql' } },
  { path: '/vector', component: () => import('@/pages/Vector.vue'), meta: { menu: 'vector' } },
  { path: '/duality', component: () => import('@/pages/Duality.vue'), meta: { menu: 'duality' } },
  { path: '/graph', component: () => import('@/pages/Graph.vue'), meta: { menu: 'graph' } },
  { path: '/productivity', component: () => import('@/pages/Productivity.vue'), meta: { menu: 'productivity' } },
  { path: '/perf', component: () => import('@/pages/Perf.vue'), meta: { menu: 'perf' } },
  // 2026-12-03: 「AWR 분석」 → 「DB성능관리」. 옛 주소(북마크 · 문서 · `?load=`)는 「1.분석」 의 LLM 리포트 분석으로 보낸다
  { path: '/awr', redirect: (to) => ({ path: '/perf', query: { ...to.query, sub: 'analyze', input: 'html' } }) },
  { path: '/agent', component: () => import('@/pages/Agent.vue'), meta: { menu: 'agent' } },
  { path: '/manual', component: () => import('@/pages/Manual.vue'), meta: { menu: 'manual' } },
  // 디자인 토대 검증 화면 (5-0). 메뉴에는 없다 — URL 로만 진입.
  { path: '/styleguide', component: () => import('@/pages/Styleguide.vue') },
  { path: '/:pathMatch(.*)*', redirect: () => homePath() },
]

const router = createRouter({ history: createWebHistory(), routes })

// 2026-11-30: Property Graph 의 「현황」·「변경 이력」 은 생산성 › OCI 환경 모니터링으로 옮겼다 — 옛 링크(기능 지도·문서·북마크)를 그쪽으로 보낸다
router.beforeEach((to) => {
  const sub = to.query.sub
  if (to.path === '/graph' && (sub === 'status' || sub === 'history')) {
    const { sub: _old, ...rest } = to.query
    return { path: '/productivity', query: { ...rest, sub: 'oci', part: sub } }
  }
  // 2026-12-04: DB성능관리 서브탭을 6개로 재편 — 옛 서브탭 주소(지원 건 · 진단·조치 · 지식)를 새 자리로
  if (to.path === '/perf' && typeof sub === 'string' && PERF_OLD_TABS[sub]) return { path: '/perf', query: { ...to.query, sub: PERF_OLD_TABS[sub] } }
})

router.afterEach((to) => {
  const m = MENUS.find((x) => x.id === to.meta.menu)
  document.title = m ? `${m.title} · Oracle AI Database 26ai 데모` : 'Oracle AI Database 26ai 데모'
})

export default router
