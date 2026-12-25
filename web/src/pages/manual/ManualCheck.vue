<script setup lang="ts">
/** 시연 전 점검 — 처음 들어오면 한 번 실행한다(읽기 전용). `&run=1` 은 주소로 들어올 때마다 새로 실행. */
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { RefreshCw } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import Card from '@/components/ui/Card.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import Stat from '@/components/ui/Stat.vue'
import Toggle from '@/components/ui/Toggle.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { useRunParam } from '@/composables/useRunParam'
import { errorMessage } from '@/lib/api'
import { fmtMs } from '@/lib/format'
import { fetchSelfCheck, STATUS_LABEL, type CheckStatus, type SelfCheck } from '@/lib/selfcheck'
import CheckRow from './CheckRow.vue'

const route = useRoute()
const result = ref<SelfCheck | null>(null)
const busy = ref(false)
const error = ref('')
const deep = ref(false)
const startedAt = ref(0)

async function run() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  startedAt.value = Date.now()
  try {
    result.value = await fetchSelfCheck(deep.value)
  } catch (e) {
    result.value = null
    error.value = errorMessage(e, '점검을 실행하지 못했습니다.')
  } finally {
    busy.value = false
  }
}

useRunParam('/manual', () => void run(), () => route.query.sub === 'check')
if (!result.value) void run()

const ORDER: CheckStatus[] = ['fail', 'warn', 'ok', 'skip']
const TONE = { fail: 'negative', warn: 'warm', ok: 'positive', skip: 'default' } as const
const problems = computed(() => (result.value?.groups ?? []).flatMap((g) => g.items.filter((i) => i.status === 'fail' || i.status === 'warn').map((item) => ({ item, group: g.label }))))
const checkedAt = computed(() => (result.value ? new Date(result.value.checked_at).toLocaleString('ko-KR') : ''))
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-3">
      <Button :busy="busy" @click="run"><RefreshCw v-if="!busy" :size="14" />다시 점검</Button>
      <Toggle v-model="deep" label="LLM 호출 포함" />
      <span v-if="result && !busy" class="text-xs tabular-nums" style="color: var(--text-muted);">
        점검 일시 {{ checkedAt }} · 소요 시간 {{ fmtMs(result.elapsed_ms) }}<template v-if="result.deep"> · LLM 호출 포함</template>
      </span>
    </div>

    <ErrorBox :message="error" />
    <LoadingBlock v-if="busy" label="점검 중…" :since="startedAt" :slow-after="60" />

    <template v-if="result && !busy">
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
        <Stat v-for="s in ORDER" :key="s" :label="STATUS_LABEL[s]" :value="result.summary[s]" :tone="result.summary[s] ? TONE[s] : 'default'" />
      </div>

      <Card v-if="problems.length" title="문제 · 주의">
        <ul class="m-0 p-0 list-none">
          <CheckRow v-for="p in problems" :key="p.item.id" :item="p.item" :group="p.group" />
        </ul>
      </Card>

      <Card v-for="g in result.groups" :key="g.id" :title="g.label" compact>
        <ul class="m-0 p-0 list-none">
          <CheckRow v-for="i in g.items" :key="i.id" :item="i" />
        </ul>
      </Card>
    </template>
  </div>
</template>
