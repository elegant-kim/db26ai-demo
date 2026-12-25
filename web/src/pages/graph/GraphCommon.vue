<script lang="ts">
import type { CommonPartId } from '@/lib/graphCommon'

// 마지막에 보던 나눔 — 공통은 다른 서브탭에 다녀오면 다시 만들어지고, 그때 주소에는 part 가 없다
let last: CommonPartId = 'why'
</script>

<script setup lang="ts">
/**
 * Graph › 공통 (2026-12-25) — 그래프가 무엇이고 왜 쓰며, Oracle 에서 어떻게 쓰는가. 앱에서 설명을 싣는 한 곳이다.
 * 안쪽 나눔 `&part=why|models|oracle|tour` — 위 나눔이 공통(`sub=common` 또는 없음)인 주소만 듣는다
 * (Property Graph · RDF 도 같은 `part` 를 쓴다. 값은 겹치지 않는다).
 * 글은 전부 lib/graphCommon.ts, 부품은 pages/graph/common/ — 여기는 나눔과 이동만 한다.
 */
import { nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ArrowRight } from 'lucide-vue-next'
import Segmented from '@/components/demo/Segmented.vue'
import Button from '@/components/ui/Button.vue'
import { COMMON_PARTS, COMMON_PART_IDS, NAV } from '@/lib/graphCommon'
import CommonWhy from './common/CommonWhy.vue'
import CommonModels from './common/CommonModels.vue'
import CommonOracle from './common/CommonOracle.vue'
import CommonTour from './common/CommonTour.vue'

const route = useRoute()
const router = useRouter()
const part = ref<CommonPartId>(last)
const top = ref<HTMLElement | null>(null)

watch(() => [route.path, route.query.sub, route.query.part] as const, ([p, k, v]) => {
  if (p !== '/graph' || (k !== undefined && k !== 'common')) return
  const s = String(v ?? '')
  if ((COMMON_PART_IDS as string[]).includes(s)) part.value = s as CommonPartId
}, { immediate: true })
watch(part, (v) => { last = v }, { immediate: true })

function set(v: CommonPartId, scroll = false) {
  part.value = v
  void router.replace({ query: { ...route.query, sub: 'common', part: v } })
  if (scroll) void nextTick(() => top.value?.scrollIntoView({ block: 'start' }))
}
/** 다른 서브탭의 화면으로 — 주소 규칙은 Graph.vue 의 것(`sub` · `data` · `set` · `part` · `run`) */
function go(query: Record<string, string>) {
  void router.push({ path: '/graph', query })
}

const index = () => COMMON_PART_IDS.indexOf(part.value)
const prev = () => COMMON_PARTS[index() - 1]
const next = () => COMMON_PARTS[index() + 1]
</script>

<template>
  <div ref="top" class="flex flex-col gap-5" style="scroll-margin-top: 16px;">
    <Segmented :options="COMMON_PARTS.map((p) => ({ value: p.id, label: p.label }))" :model-value="part" @update:model-value="(v: string) => set(v as CommonPartId)" />

    <CommonWhy v-if="part === 'why'" @go="go" />
    <CommonModels v-else-if="part === 'models'" @go="go" />
    <CommonOracle v-else-if="part === 'oracle'" @go="go" />
    <CommonTour v-else @go="go" />

    <nav class="flex items-center justify-between gap-3" :aria-label="NAV.aria">
      <Button v-if="prev()" variant="ghost" size="sm" @click="set(prev().id, true)"><ArrowLeft :size="14" :stroke-width="1.75" /> {{ NAV.prev }} · {{ prev().label }}</Button>
      <span v-else></span>
      <Button v-if="next()" variant="secondary" size="sm" @click="set(next().id, true)">{{ NAV.next }} · {{ next().label }} <ArrowRight :size="14" :stroke-width="1.75" /></Button>
    </nav>
  </div>
</template>
