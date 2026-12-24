import { watch } from 'vue'
import { useRoute } from 'vue-router'

/**
 * 딥링크 `&run=…` — 화면을 열자마자 기본 동작을 한 번 실행한다 (설계서 05 §3.3, 2026-12-25 공용으로 모음).
 *
 * 페이지가 KeepAlive 라 mount 는 한 번뿐이다. onMounted 에서만 보면 이미 열린 화면에 다시 딥링크했을 때 아무 일도 없다 —
 * 그래서 주소를 감시한다. 같은 주소로는 한 번만 실행한다(다른 서브탭에 다녀와도 다시 돌지 않는다).
 *
 * @param path  이 화면의 경로(예: '/productivity') — 다른 메뉴의 주소에는 반응하지 않는다
 * @param when  이 화면이 지금 보이는 서브탭인가(예: () => route.query.sub === 'lockfree'). 생략하면 경로만 본다
 * @param fn    실행할 일. run 의 값(예: '1' · 'hc')을 받는다
 */
export function useRunParam(path: string, fn: (value: string) => void, when?: () => boolean): void {
  const route = useRoute()
  let applied = ''
  watch(() => [route.path, route.fullPath, route.query.run] as const, ([p, full, run]) => {
    if (p !== path || run === undefined || run === null) return
    if (when && !when()) return
    if (applied === full) return
    applied = full
    fn(Array.isArray(run) ? String(run[0] ?? '') : String(run))
  }, { immediate: true })
}
