import { defineStore } from 'pinia'
import { computed, reactive, ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { createEnvSource } from '@/lib/envSource'
import { getEnvChanges, getEnvOverview, getEnvResources, type EnvChanges, type EnvOverview, type EnvResources } from '@/lib/graph'

/**
 * ⑤ 생산성 › OCI 환경 모니터링 상태 (2026-12-01, 옛 Property Graph 「현황」·「변경 이력」 에서 옮김).
 * 회사 테넌시 중 내 컴파트먼트를 파악하는 화면이라 기본 출처는 **실제 환경**이다(없으면 샘플). 데이터·API 는 Property Graph 와 같은 /api/env/*.
 * 리소스 목록의 필터는 여기 둔다 — 현황의 프로젝트 행을 누르면 그 프로젝트로 걸러 「리소스」 로 넘어간다.
 */
export const useOciMonStore = defineStore('ocimon', () => {
  const env = createEnvSource('db26ai.ocimon.source', 'real', resetData)
  const { meta, source, sourceInfo, mask, maskLocked, lastError, init, setSource, setMask } = env

  const overview = ref<EnvOverview | null>(null)
  const resources = ref<EnvResources | null>(null)
  const changes = ref<EnvChanges | null>(null)
  const busy = ref<'' | 'status' | 'history'>('')
  const filter = reactive({ project: '', type: '', managed: '', state: '', text: '', showSystem: false })

  function resetData() {
    overview.value = null; resources.value = null; changes.value = null
    Object.assign(filter, { project: '', type: '', managed: '', state: '', text: '', showSystem: false })
  }

  async function loadStatus(force = false) {
    await init()
    if (!force && overview.value && resources.value) return
    busy.value = 'status'
    try {
      const [o, r] = await Promise.all([getEnvOverview(source.value, mask.value), getEnvResources(source.value, mask.value)])
      overview.value = o; resources.value = r; lastError.value = null
    } catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }

  async function loadChanges(force = false) {
    await init()
    if (!force && changes.value) return
    busy.value = 'history'
    try { changes.value = await getEnvChanges(source.value, mask.value); lastError.value = null }
    catch (e) { lastError.value = errorMessage(e) } finally { busy.value = '' }
  }

  /** 프로젝트 키 순서 — 색 배정의 기준(현황 = 리소스 수 순. Property Graph 시작 화면과 같은 순서라 색이 같다) */
  const projectKeys = computed(() => (overview.value?.projects ?? []).map((p) => p.project_key))

  return {
    meta, source, sourceInfo, mask, maskLocked, lastError, busy, init, setSource, setMask,
    overview, resources, changes, filter, loadStatus, loadChanges, projectKeys,
  }
})
