import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { errorMessage } from '@/lib/api'
import {
  compareDuality, deleteDualityDoc, fetchDualityDoc, getDualityViews, getStructure, listDualityDocs, manageDuality,
  NEW_ORDER, ORDER_VIEW, quickEdit, runEtagSimulation, writeDualityDoc,
  type ActionResult, type CompareResult, type DocSummary, type DualityDoc, type DualityView, type OrderDoc, type QuickEdit,
  type Structure, type WriteResult,
} from '@/lib/duality'
import type { Step } from '@/lib/types/steps'

/** 고른 값은 다음에도 — localStorage['db26ai.duality.<키>'] */
function persisted(key: string, fallback: string) {
  const name = `db26ai.duality.${key}`
  const value = ref(localStorage.getItem(name) || fallback)
  watch(value, (v) => localStorage.setItem(name, String(v)))
  return value
}

/** axios 오류의 응답 본문(실행한 SQL 이 실려 온다) */
const failed = (e: unknown): WriteResult => ({
  success: false,
  error: errorMessage(e),
  sql_executed: (e as { response?: { data?: { sql_executed?: string } } })?.response?.data?.sql_executed,
})

/** Duality 탭 상태 — 오류 · busy 는 서브탭마다 따로, 결과는 서브탭을 오가도 남는다. */
export const useDualityStore = defineStore('duality', () => {
  const views = ref<DualityView[]>([])
  const viewsLoaded = ref(false)
  const viewsError = ref('')
  const hasViews = computed(() => views.value.length > 0)
  const viewOptions = computed(() => views.value.map((v) => ({ value: v.name, label: v.name, sub: v.status })))

  // ── 뷰 관리 ──
  const manageBusy = ref<'' | 'create-views' | 'drop-views' | 'reseed' | 'views'>('')
  const manageResult = ref<ActionResult | null>(null)
  const manageError = ref('')
  const structView = persisted('structView', ORDER_VIEW)
  const structure = ref<Structure | null>(null)
  const structError = ref('')
  const structBusy = ref(false)

  // ── 비교 ──
  const compareView = persisted('compareView', ORDER_VIEW)
  const compareLimit = persisted('compareLimit', '5')
  const compareResult = ref<CompareResult | null>(null)
  const compareError = ref('')
  const compareBusy = ref(false)

  // ── CRUD ──
  const crudView = persisted('crudView', ORDER_VIEW)
  const docId = ref('')
  const docList = ref<DocSummary[]>([])
  const doc = ref<DualityDoc | null>(null)
  const docSql = ref('')
  const docText = ref('')
  const isNew = ref(false)
  const writeResult = ref<WriteResult | null>(null)
  const docError = ref('')
  const crudBusy = ref<'' | 'docs' | 'doc' | 'write' | 'delete'>('')

  // ── ETag ──
  const etagView = persisted('etagView', ORDER_VIEW)
  const etagSteps = ref<Step[] | null>(null)
  const etagError = ref('')
  const etagBusy = ref(false)

  // 늦게 온 응답이 새 상태를 덮지 않게
  const token = { struct: 0, compare: 0, docs: 0, doc: 0, etag: 0 }

  let inflight: Promise<void> | null = null
  function fixSelection() {
    const names = views.value.map((v) => v.name)
    const fallback = names.includes(ORDER_VIEW) ? ORDER_VIEW : names[0]
    for (const r of [structView, compareView, crudView, etagView]) if (fallback && !names.includes(r.value)) r.value = fallback
  }
  function loadViews(force = false): Promise<void> {
    if (viewsLoaded.value && !force) return Promise.resolve()
    if (inflight) return inflight
    inflight = getDualityViews()
      .then((r) => {
        views.value = r.views ?? []
        viewsLoaded.value = true
        viewsError.value = ''
        fixSelection()
      })
      .catch((e) => { viewsError.value = errorMessage(e) })
      .finally(() => { inflight = null })
    return inflight
  }

  function clearResults() {
    token.struct++; token.compare++; token.docs++; token.doc++; token.etag++
    structure.value = null; structError.value = ''
    compareResult.value = null; compareError.value = ''; compareBusy.value = false
    docList.value = []; doc.value = null; docText.value = ''; writeResult.value = null; docError.value = ''; crudBusy.value = ''
    etagSteps.value = null; etagError.value = ''
  }

  async function manage(kind: 'create-views' | 'drop-views' | 'reseed' | 'views') {
    if (manageBusy.value) return
    manageBusy.value = kind
    manageError.value = ''; manageResult.value = null
    try {
      if (kind === 'views') {
        await loadViews(true)
      } else {
        manageResult.value = await manageDuality(kind)
        clearResults()
        await loadViews(true)
        await loadStructure()
      }
    } catch (e) {
      manageError.value = errorMessage(e)
    } finally {
      manageBusy.value = ''
    }
  }

  async function loadStructure() {
    const my = ++token.struct
    const view = structView.value
    if (!views.value.some((v) => v.name === view)) { structure.value = null; structBusy.value = false; return }
    structBusy.value = true; structError.value = ''
    try {
      const r = await getStructure(view)
      if (my === token.struct) structure.value = r
    } catch (e) {
      if (my === token.struct) { structure.value = null; structError.value = errorMessage(e) }
    } finally {
      if (my === token.struct) structBusy.value = false
    }
  }

  async function compare() {
    const my = ++token.compare
    compareBusy.value = true; compareError.value = ''
    const limit = Math.min(50, Math.max(1, Math.round(Number(compareLimit.value)) || 5))
    compareLimit.value = String(limit)
    try {
      const r = await compareDuality(compareView.value, limit)
      if (my === token.compare) compareResult.value = r
    } catch (e) {
      if (my === token.compare) { compareResult.value = null; compareError.value = errorMessage(e) }
    } finally {
      if (my === token.compare) compareBusy.value = false
    }
  }

  function closeDoc() {
    token.doc++
    doc.value = null; docText.value = ''; isNew.value = false; writeResult.value = null; docError.value = ''
    if (crudBusy.value === 'doc') crudBusy.value = ''
  }
  watch(crudView, () => { closeDoc(); token.docs++; docList.value = []; docId.value = ''; if (crudBusy.value === 'docs') crudBusy.value = '' })

  async function listDocs() {
    const my = ++token.docs
    crudBusy.value = 'docs'; docError.value = ''
    try {
      const r = await listDualityDocs(crudView.value)
      if (my === token.docs) docList.value = r.docs ?? []
    } catch (e) {
      if (my === token.docs) docError.value = errorMessage(e)
    } finally {
      if (my === token.docs && crudBusy.value === 'docs') crudBusy.value = ''
    }
  }

  async function fetchDoc(id = docId.value) {
    const my = ++token.doc
    docId.value = id
    crudBusy.value = 'doc'; writeResult.value = null; docError.value = ''; isNew.value = false
    try {
      const r = await fetchDualityDoc(crudView.value, id)
      if (my !== token.doc) return
      doc.value = r.document
      docText.value = r.document_text
      docSql.value = r.sql_executed ?? ''
    } catch (e) {
      if (my !== token.doc) return
      doc.value = null; docText.value = ''
      docError.value = errorMessage(e)
    } finally {
      if (my === token.doc) crudBusy.value = ''
    }
  }

  function newDoc() {
    closeDoc()
    isNew.value = true
    doc.value = { ...NEW_ORDER }
    docId.value = String(NEW_ORDER._id)
    docSql.value = ''
    docText.value = JSON.stringify(NEW_ORDER, null, 2)
  }

  function parseText(): DualityDoc | null {
    try {
      return JSON.parse(docText.value) as DualityDoc
    } catch (e) {
      writeResult.value = { success: false, error: 'JSON 파싱 오류: ' + (e as Error).message }
      return null
    }
  }

  function applyQuickEdit(kind: QuickEdit) {
    const parsed = parseText()
    if (!parsed) return
    try {
      docText.value = JSON.stringify(quickEdit(parsed as unknown as OrderDoc, kind), null, 2)
      writeResult.value = null
    } catch (e) {
      writeResult.value = { success: false, error: (e as Error).message }
    }
  }

  async function saveDoc() {
    const parsed = parseText()
    if (!parsed) return
    const my = token.doc
    crudBusy.value = 'write'; writeResult.value = null
    const inserting = isNew.value
    try {
      const r = await writeDualityDoc(inserting ? 'insert' : 'update', crudView.value, parsed)
      if (my !== token.doc) return
      writeResult.value = r
      if (r.document) {
        doc.value = r.document
        docText.value = JSON.stringify(r.document, null, 2)
        isNew.value = false
        if (docList.value.length) void listDocs()
      }
    } catch (e) {
      if (my === token.doc) writeResult.value = failed(e)
    } finally {
      if (my === token.doc) crudBusy.value = ''
    }
  }

  async function removeDoc() {
    const id = String((doc.value as { _id?: number } | null)?._id ?? '')
    if (!id) return
    const my = token.doc
    crudBusy.value = 'delete'; writeResult.value = null
    try {
      const r = await deleteDualityDoc(crudView.value, id)
      if (my !== token.doc) return
      doc.value = null; docText.value = ''
      writeResult.value = r
      if (docList.value.length) void listDocs()
    } catch (e) {
      if (my === token.doc) writeResult.value = failed(e)
    } finally {
      if (my === token.doc) crudBusy.value = ''
    }
  }

  async function runEtag() {
    if (etagBusy.value) return
    const my = ++token.etag
    etagBusy.value = true; etagError.value = ''; etagSteps.value = []
    try {
      await runEtagSimulation(etagView.value, {
        step: (s) => { if (my === token.etag) etagSteps.value?.push(s) },
        done: () => {},
        error: (message) => { if (my === token.etag) etagError.value = message },
      })
    } catch (e) {
      if (my === token.etag) etagError.value = errorMessage(e)
    } finally {
      etagBusy.value = false
      if (my === token.etag && !etagSteps.value?.length) etagSteps.value = null
    }
  }

  return {
    views, viewsLoaded, viewsError, hasViews, viewOptions, loadViews,
    manageBusy, manageResult, manageError, manage,
    structView, structure, structError, structBusy, loadStructure,
    compareView, compareLimit, compareResult, compareError, compareBusy, compare,
    crudView, docId, docList, doc, docSql, docText, isNew, writeResult, docError, crudBusy,
    listDocs, fetchDoc, newDoc, applyQuickEdit, saveDoc, removeDoc,
    etagView, etagSteps, etagError, etagBusy, runEtag,
  }
})
