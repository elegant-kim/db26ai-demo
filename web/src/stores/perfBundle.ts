import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { getPerfMeta, loadSampleBundle, uploadBundle, type BundleResult, type BundleView, type PerfMeta, type SampleKind } from '@/lib/perfBundle'

export interface BundleSession { id: number; filename: string; sample: boolean; timestamp: string; elapsedMs: number; view: BundleView }

/**
 * 「1.분석」 에 넣은 자료(AWR 리포트 여러 장 · AWR 수집 결과 csv.zip). 서버는 올린 파일을 남기지 않고 화면 정의를 한 번에 돌려준다 —
 * 그 결과를 여기(브라우저 메모리)만 들고 있다. 새로 고치면 사라진다(고객 자료를 저장소에 남기지 않는다).
 */
export const usePerfBundleStore = defineStore('perfBundle', () => {
  const meta = ref<PerfMeta | null>(null)
  const sessions = ref<BundleSession[]>([])
  const active = ref(0)
  const loading = ref(false)
  const error = ref<string | null>(null)
  let seq = 0

  const current = computed(() => sessions.value[active.value] ?? null)
  const uploadEnabled = computed(() => meta.value?.upload_enabled === true)

  async function loadMeta() {
    if (meta.value) return
    try { meta.value = await getPerfMeta() } catch (e) { error.value = errorMessage(e, '설정을 읽지 못했습니다.') }
  }

  function push(r: BundleResult) {
    sessions.value.push({
      id: ++seq, filename: r.filename, sample: r.sample, elapsedMs: r.elapsed_ms, view: r.view,
      timestamp: new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }),
    })
    active.value = sessions.value.length - 1
  }

  async function run(fn: () => Promise<BundleResult>, fallback: string) {
    if (loading.value) return
    loading.value = true
    error.value = null
    try {
      const r = await fn()
      if (!r.success) { error.value = r.error || fallback; return }
      push(r)
    } catch (e) { error.value = errorMessage(e, fallback) } finally { loading.value = false }
  }

  /** 읽을 만한 파일만 남긴다 — 폴더째 넣으면 .DS_Store 같은 것이 섞여 온다. 걸러 낸 것은 서버가 개요에 적는다 */
  const READABLE = /\.(zip|html?|log|txt|json|csv)$/i
  function upload(picked: File[]) {
    const files = picked.filter((f) => READABLE.test(f.name) && !f.name.startsWith('.'))
    const m = meta.value
    if (!files.length) { error.value = 'AWR 리포트(.html) 또는 zip 파일을 넣어 주세요.'; return Promise.resolve() }
    const maxFiles = m?.max_files ?? 1000
    if (files.length > maxFiles) { error.value = `파일이 ${files.length}개입니다 — 한 번에 ${maxFiles}개까지입니다. zip 하나로 묶어 넣어 주세요.`; return Promise.resolve() }
    const maxMb = m?.max_mb ?? 100
    const big = files.find((f) => /\.zip$/i.test(f.name) && f.size > maxMb * 1024 * 1024)
    if (big) { error.value = `zip 이 너무 큽니다(${big.name}, 최대 ${maxMb}MB). AWR 리포트라면 zip 대신 폴더째 넣어 주세요.`; return Promise.resolve() }
    return run(() => uploadBundle(files), '자료를 읽지 못했습니다.')
  }
  const loadSample = (kind: SampleKind = 'awr') => run(() => loadSampleBundle(kind), '표본을 불러오지 못했습니다.')

  function select(i: number) { active.value = i }
  function remove(i: number) {
    sessions.value.splice(i, 1)
    if (active.value >= sessions.value.length) active.value = Math.max(0, sessions.value.length - 1)
  }

  return { meta, sessions, active, current, loading, error, uploadEnabled, loadMeta, upload, loadSample, select, remove }
})
