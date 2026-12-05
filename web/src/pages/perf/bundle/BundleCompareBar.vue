<script setup lang="ts">
/**
 * 「두 구간 비교」 의 구간 고르기 — 정상 구간 · 문제 구간을 시간 자리(리포트 한 장 = 한 자리)의 시작 ~ 끝으로 고른다.
 * 고르면 서버가 다시 계산한다(표본은 이름만, 넣은 자료는 화면 정의에 실려 온 재료를 되돌려 보낸다 — 서버는 자료를 남기지 않는다).
 * 처음 구간은 서버가 고른 것이고 그 까닭을 아래에 적는다(폴더 둘 · 시간이 떨어진 묶음 · 부하가 가장 높았던 구간).
 * 색은 차트와 같다 — 정상 = cat-2, 문제 = cat-1(서버 app/perf_awrcmp.py 의 A_COLOR · B_COLOR).
 */
import { computed, ref, watch } from 'vue'
import { ArrowLeftRight, RotateCcw, LoaderCircle } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import { errorMessage } from '@/lib/api'
import type { CompareInfo, SlotRange } from '@/lib/perfBundle'
import { usePerfBundleStore, type BundleSession } from '@/stores/perfBundle'

const props = defineProps<{ session: BundleSession; info: CompareInfo }>()
const store = usePerfBundleStore()

// 지금 고른 값 — 고르자마자 보이게 따로 들고, 서버가 답한 화면이 오면 그 값으로 맞춘다(실패하면 되돌아간다)
const cur = ref<{ a: SlotRange; b: SlotRange }>({ a: [...props.info.a], b: [...props.info.b] })
watch(() => props.info, (i) => { cur.value = { a: [...i.a], b: [...i.b] } })

// 라벨 — 모두 같은 해면 연도를 뗀다
const sameYear = computed(() => new Set([...props.info.starts, ...props.info.ends].map((l) => (/^\d{4}-/.test(l) ? l.slice(0, 4) : l))).size === 1)
const short = (l: string) => (sameYear.value && /^\d{4}-\d\d-\d\d \d\d:\d\d/.test(l) ? l.slice(5, 16) : l)
const startOpts = computed(() => props.info.starts.map((l, k) => ({ value: String(k), label: short(l) })))
const endOpts = computed(() => props.info.ends.map((l, k) => ({ value: String(k), label: `~ ${short(l)}` })))

const ROWS = [
  { key: 'a' as const, name: '정상 구간', color: 'var(--cat-2)' },
  { key: 'b' as const, name: '문제 구간', color: 'var(--cat-1)' },
]
const HOW: Record<string, string> = { folder: '폴더 둘', runs: '떨어진 묶음', peak: '부하가 가장 높았던 구간' }

const busy = ref(false)
const error = ref<string | null>(null)
let seq = 0
async function apply(a: SlotRange, b: SlotRange) {
  cur.value = { a, b }
  const token = ++seq
  busy.value = true
  error.value = null
  try {
    await store.recompare(props.session, a, b)
  } catch (e) {
    if (token !== seq) return
    error.value = errorMessage(e, '두 구간을 다시 견주지 못했습니다.')
    cur.value = { a: [...props.info.a], b: [...props.info.b] }
  } finally {
    if (token === seq) busy.value = false
  }
}

/** 시작 · 끝 하나를 바꾼다 — 시작이 끝보다 뒤로 가면 끝을(끝이 시작보다 앞이면 시작을) 따라 옮긴다 */
function pick(which: 'a' | 'b', end: 0 | 1, v: string) {
  const k = Number(v)
  const r: SlotRange = [...cur.value[which]]
  r[end] = k
  if (r[0] > r[1]) r[end === 0 ? 1 : 0] = k
  void apply(which === 'a' ? r : [...cur.value.a], which === 'b' ? r : [...cur.value.b])
}
const same = (x: SlotRange, y: SlotRange) => x[0] === y[0] && x[1] === y[1]
const isDefault = computed(() => same(cur.value.a, props.info.default.a) && same(cur.value.b, props.info.default.b))
const overlap = computed(() => cur.value.a[0] <= cur.value.b[1] && cur.value.b[0] <= cur.value.a[1])
</script>

<template>
  <div class="bar flex flex-col gap-2.5">
    <div class="flex flex-wrap items-center gap-x-6 gap-y-2.5">
      <div v-for="r in ROWS" :key="r.key" class="flex flex-wrap items-center gap-2">
        <span class="inline-block w-2.5 h-2.5 rounded-full shrink-0" :style="{ background: r.color }" />
        <span class="text-sm font-semibold shrink-0" style="color: var(--text-primary);">{{ r.name }}</span>
        <div class="w-40">
          <SearchableSelect :options="startOpts" :model-value="String(cur[r.key][0])" @update:model-value="(v: string) => pick(r.key, 0, v)" />
        </div>
        <div class="w-40">
          <SearchableSelect :options="endOpts" :model-value="String(cur[r.key][1])" @update:model-value="(v: string) => pick(r.key, 1, v)" />
        </div>
      </div>
      <div class="flex items-center gap-2">
        <Button variant="secondary" size="sm" :disabled="busy" title="정상 구간과 문제 구간을 맞바꾼다" @click="apply([...cur.b], [...cur.a])">
          <ArrowLeftRight :size="13" />바꾸기
        </Button>
        <Button variant="ghost" size="sm" :disabled="busy || isDefault" @click="apply([...info.default.a], [...info.default.b])">
          <RotateCcw :size="13" />처음 구간으로
        </Button>
        <span v-if="busy" class="flex items-center gap-1 text-xs" style="color: var(--text-muted);">
          <LoaderCircle :size="13" class="animate-spin" />다시 계산하는 중
        </span>
      </div>
    </div>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs" style="color: var(--text-muted); line-height: 1.55;">
      <span v-if="info.default.why">처음 구간({{ HOW[info.default.how] ?? '서버가 고름' }}) — {{ info.default.why }}</span>
      <Badge v-if="overlap" tone="warm">두 구간이 겹칩니다 — 겹친 자리는 양쪽에 들어가 차이가 작게 나옵니다</Badge>
      <span>한 자리 = 리포트 한 장의 시간. 두 구간의 길이가 달라도 됩니다 — 값은 모두 초당으로 견줍니다.</span>
    </div>
    <div v-if="error" class="px-3 py-2 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ error }}</div>
  </div>
</template>

<style scoped>
.bar { border: 1px solid var(--border-default); border-radius: 10px; padding: 12px 14px; background: var(--bg-elevated); }
</style>
