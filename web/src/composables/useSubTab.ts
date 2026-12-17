import { ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

/**
 * 서브탭 ↔ ?sub= 쿼리 동기화 (investhub Invest.vue 의 subtab 감시 패턴을 일반화).
 * 기능 지도의 [이동]·⌘K 가 이 쿼리로 들어온다. 알 수 없는 값은 무시하고 fallback 을 쓴다.
 * `path` 를 주면 그 경로에 있을 때만 주소를 따른다 — 페이지가 KeepAlive 로 남아 있어, 안 주면 다른 메뉴의 같은 이름 값
 * (`part=ask` 는 Graph 와 OCI 환경 모니터링 둘 다에 있다)이 뒤에 있는 화면의 서브탭까지 바꾼다(2026-12-17).
 */
export function useSubTab<T extends string>(ids: readonly T[], fallback: T, key = 'sub', path?: string): { sub: Ref<T>; set: (v: T) => void } {
  const route = useRoute()
  const router = useRouter()
  const sub = ref(fallback) as Ref<T>

  watch(
    () => [route.path, route.query[key]] as const,
    ([p, v]) => {
      if (path && p !== path) return
      const s = String(v ?? '')
      if ((ids as readonly string[]).includes(s)) sub.value = s as T
    },
    { immediate: true },
  )

  function set(v: T) {
    sub.value = v
    void router.replace({ query: { ...route.query, [key]: v } })
  }
  return { sub, set }
}
