import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { getPerfMeta, loadSampleBundle, uploadBundle, type BundleResult, type BundleView, type PerfMeta } from '@/lib/perfBundle'

export interface BundleSession { id: number; filename: string; sample: boolean; timestamp: string; elapsedMs: number; view: BundleView }

/**
 * AWR 수집 결과(csv.zip) 묶음. 서버는 올린 파일을 남기지 않고 화면 정의를 한 번에 돌려준다 —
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

  function upload(file: File) {
    if (!/\.zip$/i.test(file.name)) { error.value = 'zip 파일만 올릴 수 있습니다.'; return Promise.resolve() }
    const max = (meta.value?.max_mb ?? 100) * 1024 * 1024
    if (file.size > max) { error.value = `파일이 너무 큽니다(최대 ${meta.value?.max_mb ?? 100}MB).`; return Promise.resolve() }
    return run(() => uploadBundle(file), '묶음을 읽지 못했습니다.')
  }
  const loadSample = () => run(loadSampleBundle, '표본을 불러오지 못했습니다.')

  function select(i: number) { active.value = i }
  function remove(i: number) {
    sessions.value.splice(i, 1)
    if (active.value >= sessions.value.length) active.value = Math.max(0, sessions.value.length - 1)
  }

  return { meta, sessions, active, current, loading, error, uploadEnabled, loadMeta, upload, loadSample, select, remove }
})
