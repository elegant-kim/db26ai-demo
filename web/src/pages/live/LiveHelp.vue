<script setup lang="ts">
/** 라이브 데모 — 페이지 머리의 「사용 설명서」. 지금 서브탭(과 그 안쪽 나눔)에 맞는 설명서의 그 제목으로(lib/live.ts 의 LIVE_HELP) */
import { useRoute, useRouter } from 'vue-router'
import { BookOpen } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import { liveHelp } from '@/lib/live'
import { menuById } from '@/lib/menu'

const props = defineProps<{ sub: string }>()
const route = useRoute()
const router = useRouter()
function open() {
  const [doc, anchor = ''] = liveHelp(props.sub, route.query.part).split('#')
  void router.push({ path: menuById('manual').path, query: { sub: 'guide', doc }, hash: anchor ? `#${anchor}` : '' })
}
</script>

<template>
  <Button variant="secondary" size="sm" title="매뉴얼 › 사용 설명서" @click="open"><BookOpen :size="14" :stroke-width="1.75" /> 사용 설명서</Button>
</template>
