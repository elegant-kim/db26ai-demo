<script setup lang="ts">
/**
 * 판정 기준이 바뀌었다 — 열려 있는 진단결과가 참고-KMS › 판정 기준을 고치기 전의 기준으로 판정한 것일 때(진단결과가 쓴 판 ≠ 지금 판).
 * 「같은 자료로 다시 판정」 = 표본은 다시 받고, 넣은 자료는 이 브라우저가 들고 있는 파일을 다시 보낸다. 사람이 정한 것은 자료의 지문에 붙어 그대로 남는다.
 * 2.진단결과 · 3.보고서가 같이 쓴다(서브탭이 KeepAlive 라 다시 보일 때마다 지금 판을 읽는다).
 */
import { computed, onActivated, onMounted, ref } from 'vue'
import { RefreshCw, Scale } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import { errorMessage } from '@/lib/api'
import { staleFindings } from '@/lib/perfCriteria'
import { usePerfBundleStore, type BundleSession } from '@/stores/perfBundle'
import { usePerfCriteriaStore } from '@/stores/perfCriteria'
import { useSystemStore } from '@/stores/system'

const props = defineProps<{ session: BundleSession | null }>()
const emit = defineEmits<{ done: [] }>()
const bundle = usePerfBundleStore()
const crit = usePerfCriteriaStore()
const system = useSystemStore()
onMounted(() => void crit.load())
onActivated(() => void crit.load())

const stale = computed(() => staleFindings(props.session?.view.findings, crit.view))
const err = ref<string | null>(null)
async function again() {
  if (!props.session) return
  err.value = null
  try {
    await bundle.rejudge(props.session)
    system.toast('지금 판정 기준으로 다시 판정했습니다', 'success')
    emit('done')
  } catch (e) { err.value = errorMessage(e, '다시 판정하지 못했습니다.') }
}
</script>

<template>
  <div v-if="stale" class="stale" role="status">
    <Scale :size="16" class="shrink-0 mt-0.5" style="color: var(--accent-warm);" />
    <div class="min-w-0 flex-1 flex flex-col gap-0.5">
      <div class="text-sm font-medium" style="color: var(--text-primary);">판정 기준이 바뀌었습니다</div>
      <div class="text-xs" style="color: var(--text-secondary); line-height: 1.55;">
        이 진단결과는 참고-KMS › 판정 기준을 고치기 전의 기준으로 판정한 것입니다. 같은 자료로 다시 판정해도 채택 · 기각 · 직접 추가 · EXAchk 고르기는 그대로 남습니다.
      </div>
      <div v-if="err" class="text-xs" style="color: var(--accent-negative);">{{ err }}</div>
    </div>
    <Button size="sm" :busy="bundle.rejudging" @click="again"><RefreshCw :size="14" />같은 자료로 다시 판정</Button>
  </div>
</template>

<style scoped>
.stale { display: flex; align-items: flex-start; gap: 10px; flex-wrap: wrap; padding: 10px 12px; border-radius: 6px; background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); }
</style>
