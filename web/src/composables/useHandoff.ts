import { computed, ref, watch, type ComputedRef } from 'vue'
import { useRoute } from 'vue-router'
import { useHandoffStore, type Handoff, type HandoffKind } from '@/stores/handoff'

/**
 * 넘겨받기 — 주소가 `path` 의 `&from=live&h=<키>` 이고 `here()` 가 참이면 넘김 저장소에서 한 번 꺼내 `apply` 에 준다.
 * 페이지가 KeepAlive 라 주소를 감시한다. 돌려주는 값 = 돌아갈 주소(지금 주소가 넘겨받은 주소일 때만, 아니면 빈 글).
 */
export function useHandoff(kind: HandoffKind, path: string, here: () => boolean, apply: (text: string, payload: Handoff) => void): ComputedRef<string> {
  const route = useRoute()
  const got = ref<{ h: string; back: string } | null>(null)
  watch(() => route.fullPath, () => {
    const h = route.query.h
    if (route.path !== path || route.query.from !== 'live' || typeof h !== 'string' || !here()) return
    const p = useHandoffStore().take(h, kind)
    if (!p) return
    got.value = { h, back: p.back }
    apply(p.text, p)
  }, { immediate: true })
  return computed(() => (got.value && route.path === path && route.query.h === got.value.h ? got.value.back : ''))
}
