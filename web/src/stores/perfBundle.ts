import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { errorMessage } from '@/lib/api'
import {
  compareRanges, getPerfMeta, loadSampleBundle, uploadBundle,
  type BundleResult, type BundleView, type PerfMeta, type SampleKind, type SlotRange,
} from '@/lib/perfBundle'

/** sampleKind = 표본이면 그 종류 — 두 구간 비교를 다시 계산할 때 재료 대신 이 이름만 보낸다 */
export interface BundleSession { id: number; filename: string; sample: boolean; sampleKind?: SampleKind; timestamp: string; elapsedMs: number; view: BundleView }

/**
 * 「1.분석」 에 넣은 자료(AWR 리포트 여러 장 · sar.sh 로그 · EXAchk 결과 · AWR 수집 결과 csv.zip). 서버는 올린 파일을 남기지 않고 화면 정의를 한 번에 돌려준다 —
 * 그 결과를 여기(브라우저 메모리)만 들고 있다. 새로 고치면 사라진다(고객 자료를 저장소에 남기지 않는다).
 */
export const usePerfBundleStore = defineStore('perfBundle', () => {
  const meta = ref<PerfMeta | null>(null)
  const sessions = ref<BundleSession[]>([])
  const active = ref(0)
  const loading = ref(false)
  /** 올리는 중이면 올라간 몫(0~1). null = 올리는 중이 아니다(다 올라가 서버가 분석하는 중 · 표본) */
  const sent = ref<number | null>(null)
  const error = ref<string | null>(null)
  let seq = 0
  /** 넣은 파일 — 판정 기준을 고친 뒤 「같은 자료로 다시 판정」 할 때 다시 보낸다. 화면 정의처럼 이 브라우저의 메모리에만(새로 고치면 사라진다).
   *  File 은 디스크의 파일을 가리키는 손잡이라 내용을 메모리에 올려 두지 않는다 */
  const kept = new Map<number, { files: File[]; ignored: string[] }>()

  const current = computed(() => sessions.value[active.value] ?? null)
  const uploadEnabled = computed(() => meta.value?.upload_enabled === true)

  async function loadMeta() {
    if (meta.value) return
    try { meta.value = await getPerfMeta() } catch (e) { error.value = errorMessage(e, '설정을 읽지 못했습니다.') }
  }

  function push(r: BundleResult, sampleKind?: SampleKind): number {
    sessions.value.push({
      id: ++seq, filename: r.filename, sample: r.sample, sampleKind, elapsedMs: r.elapsed_ms, view: r.view,
      timestamp: new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }),
    })
    active.value = sessions.value.length - 1
    return seq
  }

  async function run(fn: () => Promise<BundleResult>, fallback: string, sampleKind?: SampleKind, keep?: { files: File[]; ignored: string[] }) {
    if (loading.value) return
    loading.value = true
    error.value = null
    try {
      const r = await fn()
      if (!r.success) { error.value = r.error || fallback; return }
      const id = push(r, sampleKind)
      if (keep) kept.set(id, keep)
    } catch (e) { error.value = errorMessage(e, fallback) } finally { loading.value = false; sent.value = null }
  }
  const onSent = (ratio: number) => { sent.value = ratio < 1 ? ratio : null }

  /** 읽을 만한 파일만 보낸다 — 폴더째 넣으면 문서 · 스크립트 · .DS_Store 가 섞여 온다. 보내지 않은 것(숨김 파일 말고)은 이름만 보내 서버가 개요에 적는다 */
  const READABLE = /\.(zip|html?|log|txt|json|csv)$/i
  function upload(picked: File[]) {
    const visible = picked.filter((f) => !f.name.startsWith('.'))
    const files = visible.filter((f) => READABLE.test(f.name))
    const ignored = visible.filter((f) => !READABLE.test(f.name)).map((f) => f.name)
    const m = meta.value
    if (!files.length) { error.value = 'AWR 리포트(.html) · sar.sh 로그(.log) · EXAchk 결과(.zip) 같은 파일을 넣어 주세요.'; return Promise.resolve() }
    const maxFiles = m?.max_files ?? 1000
    if (files.length > maxFiles) { error.value = `파일이 ${files.length}개입니다 — 한 번에 ${maxFiles}개까지입니다. zip 하나로 묶어 넣어 주세요.`; return Promise.resolve() }
    const maxMb = m?.max_upload_mb ?? m?.max_mb ?? 4096      // csv.zip 의 한도(max_mb)는 서버가 본다 — zip 이 무엇인지는 열어 봐야 안다
    const big = files.find((f) => /\.zip$/i.test(f.name) && f.size > maxMb * 1024 * 1024)
    if (big) { error.value = `zip 이 너무 큽니다(${big.name}, 최대 ${maxMb}MB). zip 대신 폴더째 넣어 주세요.`; return Promise.resolve() }
    return run(() => { sent.value = 0; return uploadBundle(files, ignored, onSent) }, '자료를 읽지 못했습니다.', undefined, { files, ignored })
  }
  const loadSample = (kind: SampleKind = 'awr') => run(() => loadSampleBundle(kind), '표본을 불러오지 못했습니다.', kind)

  /** 두 구간 비교를 고른 구간으로 다시 — 서버가 계산한 화면으로 「두 구간 비교」 만 갈아 끼운다(정기 점검 한 벌이면 그 화면의 자료 표시는 지킨다).
   *  표본은 이름만, 넣은 자료는 화면 정의에 실려 온 재료를 되돌려 보낸다. 실패하면 던진다 — 부르는 쪽이 그 자리에 적는다 */
  async function recompare(s: BundleSession, a: SlotRange, b: SlotRange) {
    const r = await compareRanges(s.sampleKind ? { sample: s.sampleKind, a, b } : { input: s.view.compare_input, a, b })
    if (!r.success) throw new Error(r.error || '두 구간을 다시 비교하지 못했습니다.')
    const i = s.view.screens.findIndex((x) => x.id === 'compare')
    if (i >= 0) s.view.screens.splice(i, 1, { ...r.screen, part: s.view.screens[i].part })
    if (s.view.findings && r.narrow !== undefined) s.view.findings.narrow = r.narrow      // 2.진단결과의 좁히기도 같은 구간으로
  }

  /** 같은 자료로 다시 판정 — 참고-KMS › 판정 기준을 고친 뒤. 표본은 다시 받고, 넣은 자료는 들고 있는 파일을 다시 보낸다(서버는 자료를 남기지 않는다).
   *  두 구간 비교에서 고른 구간이 있었으면 그 구간으로 다시 계산한다. 화면 정의의 머리(지문)는 같아 사람이 정한 것은 그대로 남는다. 실패하면 던진다 */
  const rejudging = ref(false)
  async function rejudge(s: BundleSession) {
    const k = kept.get(s.id)
    if (!s.sampleKind && !k) throw new Error('이 자료의 파일을 이 화면이 들고 있지 않습니다 — 1.분석에서 자료를 다시 넣어 주세요.')
    if (rejudging.value) return
    rejudging.value = true
    try {
      const n = s.view.findings?.narrow
      const r = s.sampleKind ? await loadSampleBundle(s.sampleKind) : await uploadBundle(k!.files, k!.ignored)
      if (!r.success) throw new Error(r.error || '다시 판정하지 못했습니다.')
      s.view = r.view
      s.elapsedMs = r.elapsed_ms
      const n2 = r.view.findings?.narrow
      if (n && n2 && (n.a.join('-') !== n2.a.join('-') || n.b.join('-') !== n2.b.join('-'))) await recompare(s, n.a, n.b)
    } finally { rejudging.value = false }
  }

  /** 다른 서브탭(2.진단결과)에서 「1.분석에서 보기」 — 그 화면의 고르기(SQL · 보기 · 점검 항목)를 맞춰 둔다. 화면(BundleView)이 받아 쓰고 비운다 */
  const focus = ref<{ session: number; screen: string; picks: Record<string, string> } | null>(null)
  function show(session: number, screen: string, picks: Record<string, string> = {}) {
    const i = sessions.value.findIndex((x) => x.id === session)
    if (i >= 0) active.value = i
    focus.value = { session, screen, picks }
  }

  function select(i: number) { active.value = i }
  function remove(i: number) {
    const gone = sessions.value[i]
    if (gone) kept.delete(gone.id)
    sessions.value.splice(i, 1)
    if (active.value >= sessions.value.length) active.value = Math.max(0, sessions.value.length - 1)
  }

  return { meta, sessions, active, current, loading, sent, error, uploadEnabled, loadMeta, upload, loadSample, recompare, rejudge, rejudging, select, remove, focus, show }
})
