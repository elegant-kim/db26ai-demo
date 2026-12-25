import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { getSynthMeta, runSynth, type SynthMeta, type SynthStep, type SynthSummary } from '@/lib/nl2sqlSynth'

const DEFAULT_ROWS = { parent: 5, child: 12 }

/** 「합성 데이터」 서브탭 — 오래 도는 실행의 단계 · 오류를 여기에 둔다(서브탭을 오가도 남게). 결과는 브라우저에만. */
export const useNl2sqlSynthStore = defineStore('nl2sqlSynth', () => {
  const meta = ref<SynthMeta | null>(null)
  const rowsParent = ref(DEFAULT_ROWS.parent)
  const rowsChild = ref(DEFAULT_ROWS.child)
  const prompt = ref('')
  const steps = ref<SynthStep[] | null>(null)
  const summary = ref<SynthSummary | null>(null)
  const ranProfile = ref('')
  const running = ref(false)
  const error = ref<string | null>(null)

  const limits = computed(() => meta.value?.limits ?? { rows: { parent: 20, child: 50 }, prompt: 300 })
  const inRange = (n: number, max: number) => Number.isInteger(n) && n >= 1 && n <= max
  const valid = computed(() => inRange(rowsParent.value, limits.value.rows.parent) && inRange(rowsChild.value, limits.value.rows.child)
    && prompt.value.length <= limits.value.prompt)

  let loading: Promise<void> | null = null
  function loadMeta(): Promise<void> {
    if (meta.value) return Promise.resolve()
    loading ??= (async () => {
      try { meta.value = await getSynthMeta(); prompt.value = meta.value.default_prompt; error.value = null }
      catch (e) { error.value = errorMessage(e) } finally { loading = null }
    })()
    return loading
  }

  function reset() {
    rowsParent.value = DEFAULT_ROWS.parent
    rowsChild.value = DEFAULT_ROWS.child
    prompt.value = meta.value?.default_prompt ?? ''
  }

  async function run(profile: string) {
    if (running.value || !profile || !valid.value) return
    running.value = true
    error.value = null
    summary.value = null
    steps.value = []
    ranProfile.value = profile
    try {
      await runSynth({ profile_name: profile, rows_parent: rowsParent.value, rows_child: rowsChild.value, user_prompt: prompt.value }, {
        step: (s) => { steps.value?.push(s) },
        done: (v) => { summary.value = v },
        error: (message) => { error.value = message },
      })
      if (!summary.value && !error.value) error.value = '완료 신호 없이 연결이 끝났습니다.'
    } catch (e) {
      error.value = errorMessage(e)
    } finally {
      running.value = false
      if (!steps.value?.length) steps.value = null
    }
  }

  return { meta, rowsParent, rowsChild, prompt, steps, summary, ranProfile, running, error, limits, valid, loadMeta, reset, run }
})
