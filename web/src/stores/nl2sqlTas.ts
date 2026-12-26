import { defineStore } from 'pinia'
import { ref, watch } from 'vue'
import { errorMessage } from '@/lib/api'
import { getTasMeta, runTasAsk, type SelectAiSide, type TasMeta, type TasSide, type TasVerdict } from '@/lib/nl2sqlTas'

const KEY = 'db26ai.nl2sql.tas'

function saved(): string {
  try { return localStorage.getItem(KEY) ?? '' } catch (e) { console.warn('저장된 질문을 읽지 못했습니다', e); return '' }
}

/** 「Trusted Answer Search」 서브탭 — 마지막 질문과 결과를 여기에 둔다(서브탭을 오가도 남게). 브라우저 저장소에는 질문만. */
export const useNl2sqlTasStore = defineStore('nl2sqlTas', () => {
  const meta = ref<TasMeta | null>(null)
  const question = ref(saved())
  const tas = ref<TasSide | null>(null)
  const selectai = ref<SelectAiSide | null>(null)
  const verdict = ref<TasVerdict | null>(null)
  const asked = ref('')
  const askedProfile = ref('')
  const startedAt = ref(0)
  const running = ref(false)
  const error = ref<string | null>(null)

  watch(question, (q) => { try { localStorage.setItem(KEY, q) } catch (e) { console.warn('질문을 저장하지 못했습니다', e) } })

  let loading: Promise<void> | null = null
  /** 준비되지 않은 상태(ready=false)는 다시 들어올 때 또 읽는다 */
  function loadMeta(): Promise<void> {
    if (meta.value?.ready) return Promise.resolve()
    loading ??= (async () => {
      try { meta.value = await getTasMeta(); error.value = null }
      catch (e) { error.value = errorMessage(e) } finally { loading = null }
    })()
    return loading
  }

  async function ask(profile: string) {
    const q = question.value.trim()
    if (running.value || !q || !profile || !meta.value?.ready) return
    running.value = true
    error.value = null
    tas.value = null
    selectai.value = null
    verdict.value = null
    asked.value = q
    askedProfile.value = profile
    startedAt.value = Date.now()
    let finished = false
    try {
      await runTasAsk(q, profile, {
        tas: (v) => { tas.value = v },
        selectai: (v) => { selectai.value = v },
        done: (v) => { verdict.value = v; finished = true },
        error: (message) => { error.value = message },
      })
      if (!finished && !error.value) error.value = '완료 신호 없이 연결이 끝났습니다.'
    } catch (e) {
      error.value = errorMessage(e)
    } finally {
      running.value = false
    }
  }

  return { meta, question, tas, selectai, verdict, asked, askedProfile, startedAt, running, error, loadMeta, ask }
})
