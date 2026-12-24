<script setup lang="ts">
/** 삭제 확인 창의 「연결된 것」 — 라이브 데모가 연결한 내규(DI_DOC.vec_doc_id)와 파일 이름 패턴이 맞는 시연 카드. 알리기만 하고 막지 않는다 */
import { computed } from 'vue'
import { linkSummary, type DocItem } from '@/lib/vector'

const props = withDefaults(defineProps<{ docs: DocItem[]; error?: string | null }>(), { error: null })
const s = computed(() => linkSummary(props.docs))
</script>

<template>
  <div class="mt-2 px-3 py-2 rounded-md text-xs" :style="{ background: s.linked || error || s.unknown ? 'var(--accent-warm-soft)' : 'var(--bg-surface)', color: 'var(--text-primary)' }">
    <div v-if="error">연결 확인 실패 — {{ error }}</div>
    <template v-else>
      <div class="font-semibold">연결: 내규(라이브 데모) {{ s.rules === null ? '확인 실패' : `${s.rules.length}건` }} · 시연 카드 {{ s.cards === null ? '확인 실패' : `${s.cards}건` }}</div>
      <div v-if="s.rules?.length" class="mt-1 break-words" style="color: var(--text-secondary);">{{ s.rules.slice(0, 5).join(' · ') }}<template v-if="s.rules.length > 5"> 외 {{ s.rules.length - 5 }}건</template></div>
    </template>
  </div>
</template>
