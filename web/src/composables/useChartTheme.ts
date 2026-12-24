/** 차트(canvas)는 CSS 변수를 모른다 — 그릴 때 토큰 값을 읽어 넘긴다. 계열 색도 토큰에서(2026-12-25, 차트 넷이 같은 hex 를 복사해 두었다) */
export function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

/** 첫 색 = 브랜드 액센트, 그다음은 서로 구분되는 토큰 색 */
const SERIES = ['--accent-primary', '--accent-info', '--accent-positive', '--accent-warm', '--cat-5', '--cat-3', '--cat-8', '--cat-6', '--cat-7']

export function seriesPalette(): string[] {
  return SERIES.map(cssVar)
}
