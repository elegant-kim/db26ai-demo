<script setup lang="ts">
/** 라이브 데모 — 페이지 머리의 데모 고르기. 상단 메뉴의 목록과 같은 것을 화면 안에서도 바꾼다. */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import { useLiveStore } from '@/stores/live'

const live = useLiveStore()
const route = useRoute()
const router = useRouter()
const options = computed(() => live.demos.map((d) => ({ value: d.key, label: d.label, sub: d.note ?? undefined })))
const current = computed(() => (typeof route.query.demo === 'string' ? route.query.demo : ''))
function pick(key: string) { if (key !== current.value) void router.push({ path: '/live', query: { demo: key } }) }
</script>

<template>
  <div class="flex items-center gap-2">
    <span class="text-xs" style="color: var(--text-muted);">데모</span>
    <div class="w-[220px]"><SearchableSelect :model-value="current" :options="options" placeholder="데모 고르기" :searchable="false" @update:model-value="pick" /></div>
  </div>
</template>
