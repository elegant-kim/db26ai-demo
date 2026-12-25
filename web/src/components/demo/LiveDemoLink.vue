<script setup lang="ts">
/**
 * 기능 메뉴 머리의 「라이브 데모」 단추 — 그래프가 있는 문서 변경 영향도 분석 데모의 처리방식 비교로 간다. 그런 데모가 없으면 그리지 않는다.
 * `space` = 지금 보는 문서 세트(Graph › RDF) — 그 세트의 데모가 있으면 그것, 없으면 목록의 첫 데모.
 */
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowUpRight } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import { useLiveStore } from '@/stores/live'
import type { MethodId } from '@/lib/docimpact'

const props = defineProps<{ method: MethodId; space?: string }>()
const live = useLiveStore()
const router = useRouter()
onMounted(() => { void live.load() })
const demo = computed(() => {
  const all = live.demos.filter((d) => d.kind === 'docimpact' && d.space && (d.graph === 'READY' || d.graph === 'STALE'))
  return all.find((d) => d.space === props.space) ?? all[0] ?? null
})
function go() { if (demo.value) void router.push({ path: '/live', query: { demo: demo.value.key, sub: 'compare', method: props.method } }) }
</script>

<template>
  <Button v-if="demo" variant="secondary" size="sm" :title="demo.label" @click="go">라이브 데모 <ArrowUpRight :size="14" :stroke-width="1.75" /></Button>
</template>
