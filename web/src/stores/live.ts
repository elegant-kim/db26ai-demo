import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { LIVE_FALLBACK, getLiveDemos, type LiveDemo } from '@/lib/live'

const KEY = 'db26ai.live.demo'

/** ⑦ 라이브 데모 — 데모 목록과 마지막에 고른 데모. 상단 메뉴(TopNav)와 페이지(Live.vue)가 같이 쓴다. */
export const useLiveStore = defineStore('live', () => {
  const demos = ref<LiveDemo[]>(LIVE_FALLBACK)
  const loaded = ref(false)
  const ready = ref(false)          // DB 의 목록을 읽었나(false = 기본 목록)
  const reason = ref('')
  const last = ref(localStorage.getItem(KEY) ?? '')
  let inflight: Promise<void> | null = null

  function load(force = false): Promise<void> {
    if (loaded.value && !force) return Promise.resolve()
    if (inflight) return inflight
    inflight = getLiveDemos()
      .then((d) => { if (d.demos?.length) demos.value = d.demos; ready.value = !!d.ready; reason.value = d.reason ?? '' })
      .catch(() => { ready.value = false; reason.value = '데모 목록을 읽지 못해 기본 목록을 보입니다.' })
      .finally(() => { loaded.value = true; inflight = null })
    return inflight
  }
  const byKey = (k: string) => demos.value.find((d) => d.key === k) ?? null
  /** 주소에 데모가 없을 때 열 것 — 마지막에 고른 것, 없으면 목록의 첫 줄 */
  const defaultKey = computed(() => byKey(last.value)?.key ?? demos.value[0]?.key ?? 'agent')
  function remember(k: string) { last.value = k; localStorage.setItem(KEY, k) }

  return { demos, loaded, ready, reason, last, load, byKey, defaultKey, remember }
})
