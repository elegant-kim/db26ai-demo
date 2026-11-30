/**
 * OCI 환경 데이터의 출처(샘플/실제)·가림 상태 — 두 화면이 각자 하나씩 쓴다 (2026-11-30).
 *   ④ Property Graph            기본 샘플 — 고객 시연에서 실제 리소스 이름이 안 나가게
 *   ⑤ 생산성 › OCI 환경 모니터링  기본 실제 — 내 컴파트먼트를 파악하는 것이 목적
 * 고른 값은 화면마다 따로 기억한다(한쪽에서 바꿔도 다른 쪽은 그대로). 가림의 최종 결정은 서버다 — ENV_MASK=lock 이면 실제 환경은 늘 가린다.
 */
import { computed, ref } from 'vue'
import { errorMessage } from './api'
import { getEnvMeta, type EnvMeta, type EnvSource } from './graph'

export function createEnvSource(storageKey: string, preferred: EnvSource, onReset: () => void) {
  const meta = ref<EnvMeta | null>(null)
  const source = ref<EnvSource>(preferred)
  const maskOverride = ref<Partial<Record<EnvSource, boolean>>>({})
  const lastError = ref<string | null>(null)

  const sourceInfo = computed(() => meta.value?.sources.find((s) => s.id === source.value) ?? null)
  const maskLocked = computed(() => source.value === 'real' && !!meta.value?.mask.locked)
  const mask = computed(() => {
    if (maskLocked.value) return true
    const o = maskOverride.value[source.value]
    return o ?? (source.value === 'real' ? (meta.value?.mask.real_default ?? true) : false)
  })
  const available = (id: EnvSource) => !!meta.value?.sources.find((x) => x.id === id)?.available

  let inflight: Promise<void> | null = null
  function init(): Promise<void> {
    if (meta.value) return Promise.resolve()
    if (inflight) return inflight
    inflight = getEnvMeta()
      .then((m) => {
        meta.value = m
        let want: EnvSource = preferred
        try { const s = localStorage.getItem(storageKey); if (s === 'sample' || s === 'real') want = s } catch { /* 저장소를 못 쓰는 환경 — 기본값으로 */ }
        source.value = available(want) ? want : (available(preferred) ? preferred : (available('sample') ? 'sample' : 'real'))
        lastError.value = null
      })
      .catch((e) => { lastError.value = errorMessage(e) })
      .finally(() => { inflight = null })
    return inflight
  }
  /** remember=false: 다른 화면에서 잠깐 넘어온 것(모니터링의 [그래프]) — 이 화면의 기본값(기억해 둔 선택)은 바꾸지 않는다 */
  function setSource(s: EnvSource, remember = true) {
    if (s === source.value || !available(s)) return
    source.value = s
    if (remember) { try { localStorage.setItem(storageKey, s) } catch { /* noop */ } }
    onReset()
  }
  function setMask(v: boolean) {
    if (maskLocked.value || v === mask.value) return
    maskOverride.value = { ...maskOverride.value, [source.value]: v }
    onReset()
  }
  return { meta, source, sourceInfo, maskLocked, mask, lastError, init, setSource, setMask }
}
