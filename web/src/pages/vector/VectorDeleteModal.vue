<script setup lang="ts">
/** 삭제 · 초기화 확인 창 — 공용 ConfirmModal 과 같은 모양에 「막힘」(확인 단추 비활성)이 더해진 것. 사유는 본문(VectorLinked)이 보인다 */
import { ref } from 'vue'
import { AlertTriangle } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import { useDialogFocus } from '@/composables/useDialogFocus'
import { useEscClose } from '@/composables/useEscClose'

const props = withDefaults(defineProps<{ open: boolean; title: string; confirmLabel?: string; blocked?: boolean; busy?: boolean }>(), { confirmLabel: '삭제', blocked: false, busy: false })
const emit = defineEmits<{ confirm: []; cancel: [] }>()

const panel = ref<HTMLElement | null>(null)
useDialogFocus(() => props.open, panel)
useEscClose(() => props.open, () => { if (!props.busy) emit('cancel') })
</script>

<template>
  <div v-if="props.open" class="fixed inset-0 z-[60] flex items-center justify-center p-4" style="background: rgba(0, 0, 0, 0.5);" @click.self="emit('cancel')">
    <div ref="panel" tabindex="-1" class="w-full max-w-sm rounded-md outline-none" style="background: var(--bg-elevated); box-shadow: var(--shadow-elevated);" role="alertdialog" aria-modal="true" :aria-label="props.title">
      <div class="px-5 pt-4 pb-1 flex items-center gap-2">
        <AlertTriangle :size="18" :stroke-width="1.75" style="color: var(--accent-negative);" />
        <h3 class="font-semibold m-0 text-base" style="color: var(--text-primary);">{{ props.title }}</h3>
      </div>
      <div class="px-5 py-3 text-sm" style="color: var(--text-secondary); line-height: 1.6;"><slot /></div>
      <footer class="flex items-center justify-end gap-2 px-5 py-3">
        <Button variant="secondary" :disabled="props.busy" @click="emit('cancel')">취소</Button>
        <Button variant="danger" :disabled="props.blocked" :busy="props.busy" @click="emit('confirm')">{{ props.busy ? '처리 중…' : props.confirmLabel }}</Button>
      </footer>
    </div>
  </div>
</template>
