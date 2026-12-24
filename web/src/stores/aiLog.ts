import { defineStore } from 'pinia'
import { ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { EMPTY_FILTER, getHistory, getHistoryDetail, getHistorySummary, type LogDetail, type LogFilter, type LogRow, type LogSummary } from '@/lib/aiLog'

/** 「이력」 서브탭 상태 — 필터·표·요약·상세 모달. 조회는 「조회」 버튼(자동 재조회 없음 — 필터를 여러 개 고칠 때 요청이 튀지 않게). */
export const useAiLogStore = defineStore('aiLog', () => {
  const filter = ref<LogFilter>({ ...EMPTY_FILTER })
  const rows = ref<LogRow[]>([])
  const total = ref(0)
  const page = ref(1)
  const size = ref(20)
  const sql = ref('')
  const loading = ref(false)
  const error = ref<string | null>(null)
  const summary = ref<LogSummary | null>(null)
  const summaryLoading = ref(false)
  const detail = ref<LogDetail | null>(null)
  const detailLoading = ref(false)
  const loadedOnce = ref(false)

  // 늦게 온 앞 조회가 뒤 조회를 덮지 않게 — 조회마다 번호
  let listTurn = 0
  let summaryTurn = 0
  let detailTurn = 0
  async function load(p = page.value) {
    const my = ++listTurn
    loading.value = true; error.value = null
    try {
      const r = await getHistory(filter.value, p, size.value)
      if (my !== listTurn) return
      if (!r.success) throw new Error(r.error || '이력 조회 실패')
      rows.value = r.rows; total.value = r.total; page.value = r.page; sql.value = r.sql; loadedOnce.value = true
    } catch (e) { if (my === listTurn) error.value = errorMessage(e) } finally { if (my === listTurn) loading.value = false }
  }
  async function loadSummary(profile = '') {
    const my = ++summaryTurn
    summaryLoading.value = true
    try { const r = await getHistorySummary(profile); if (my === summaryTurn) summary.value = r }
    catch (e) { if (my === summaryTurn) error.value = errorMessage(e) } finally { if (my === summaryTurn) summaryLoading.value = false }
  }
  /** 「조회」 — 1쪽부터, 요약도 같이 */
  async function search() { await Promise.all([load(1), loadSummary()]) }
  function reset() { filter.value = { ...EMPTY_FILTER } }
  async function open(id: number) {
    const my = ++detailTurn
    detailLoading.value = true; detail.value = null
    try {
      const r = await getHistoryDetail(id)
      if (my !== detailTurn) return
      if (!r.success) throw new Error(r.error || '상세 조회 실패')
      detail.value = r
    } catch (e) { if (my === detailTurn) error.value = errorMessage(e) } finally { if (my === detailTurn) detailLoading.value = false }
  }
  function close() { detailTurn++; detail.value = null; detailLoading.value = false }

  return { filter, rows, total, page, size, sql, loading, error, summary, summaryLoading, detail, detailLoading, loadedOnce, load, loadSummary, search, reset, open, close }
})
