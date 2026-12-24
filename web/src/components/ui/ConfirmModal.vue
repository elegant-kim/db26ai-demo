<script setup lang="ts">
// 공통 확인 모달 — native confirm() 대체 (investhub 이식). DROP·삭제 전 필수.
import { ref } from 'vue'
import Button from '@/components/ui/Button.vue'
import { useDialogFocus } from '@/composables/useDialogFocus'
import { useEscClose } from '@/composables/useEscClose'
import { AlertTriangle } from 'lucide-vue-next'

interface Props { open: boolean; title: string; confirmLabel?: string; danger?: boolean; busy?: boolean }
const props = withDefaults(defineProps<Props>(), { confirmLabel: '확인', danger: false, busy: false })
const emit = defineEmits<{ confirm: []; cancel: [] }>()

/** 열리면 창으로 포커스(단추가 아니라 창 — Enter 한 번에 지워지지 않게), Esc = 취소, 닫히면 원래 자리로 */
const panel = ref<HTMLElement | null>(null)
useDialogFocus(() => props.open, panel)
useEscClose(() => props.open, () => { if (!props.busy) emit('cancel') })
</script>

<template>
  <div v-if="props.open" class="fixed inset-0 z-[60] flex items-center justify-center p-4" style="background: rgba(0, 0, 0, 0.5);" @click.self="emit('cancel')">
    <div ref="panel" tabindex="-1" class="w-full max-w-sm rounded-md outline-none" style="background: var(--bg-elevated); box-shadow: var(--shadow-elevated);" role="alertdialog" aria-modal="true" :aria-label="props.title">
      <div class="px-5 pt-4 pb-1 flex items-center gap-2">
        <AlertTriangle v-if="props.danger" :size="18" :stroke-width="1.75" style="color: var(--accent-negative);" />
        <h3 class="font-semibold m-0 text-base" style="color: var(--text-primary);">{{ props.title }}</h3>
      </div>
      <div class="px-5 py-3 text-sm" style="color: var(--text-secondary); line-height: 1.6;"><slot /></div>
      <footer class="flex items-center justify-end gap-2 px-5 py-3">
        <Button variant="secondary" :disabled="props.busy" @click="emit('cancel')">취소</Button>
        <Button :variant="props.danger ? 'danger' : 'primary'" :busy="props.busy" @click="emit('confirm')">{{ props.busy ? '처리 중…' : props.confirmLabel }}</Button>
      </footer>
    </div>
  </div>
</template>
