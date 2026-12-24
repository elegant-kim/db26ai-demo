<script setup lang="ts">
/** 지금 대화에 DB 가 쌓은 프롬프트 — USER_CLOUD_AI_CONVERSATION_PROMPTS. 펼쳤을 때만 읽고, 대화나 턴이 바뀌면 다시 읽는다. */
import { ref, watch } from 'vue'
import { ChevronDown, ChevronRight } from 'lucide-vue-next'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { errorMessage } from '@/lib/api'
import { fmtDateTime } from '@/lib/format'
import { getConversationPrompts, type ConversationPrompt } from '@/lib/nl2sql'

const props = defineProps<{ conversationId: string; turns: number }>()
const open = ref(false)
const loading = ref(false)
const error = ref('')
const count = ref(0)
const items = ref<ConversationPrompt[]>([])
const sql = ref('')
const showSql = ref(false)

let turn = 0
async function load() {
  const my = ++turn
  if (!open.value || !props.conversationId) { loading.value = false; return }
  loading.value = true; error.value = ''
  try {
    const r = await getConversationPrompts(props.conversationId)
    if (my !== turn) return
    count.value = r.count; items.value = r.prompts; sql.value = r.sql_executed
  } catch (e) { if (my === turn) { error.value = errorMessage(e); items.value = []; count.value = 0 } }
  finally { if (my === turn) loading.value = false }
}
watch(() => props.conversationId, () => { items.value = []; count.value = 0 })
watch(() => [open.value, props.conversationId, props.turns] as const, () => { void load() })
</script>

<template>
  <div v-if="conversationId" class="flex flex-col gap-1">
    <button type="button" class="inline-flex items-center gap-1 text-[11px] self-start" style="color: var(--text-secondary);" :aria-expanded="open" @click="open = !open">
      <component :is="open ? ChevronDown : ChevronRight" :size="12" :stroke-width="2" /> 대화에 쌓인 프롬프트<template v-if="open && !loading && !error"> {{ count }}건</template>
    </button>
    <template v-if="open">
      <LoadingBlock v-if="loading && !items.length" compact label="조회 중…" />
      <ErrorBox :message="error" mono />
      <div v-if="!loading && !error && !items.length" class="text-[11px]" style="color: var(--text-muted);">USER_CLOUD_AI_CONVERSATION_PROMPTS 0건</div>
      <ol v-if="items.length" class="m-0 p-0 list-none flex flex-col gap-1 max-h-[220px] overflow-auto">
        <li v-for="(p, i) in items" :key="i" class="rounded-md px-2 py-1 text-[11px]" style="background: var(--bg-surface); border: 1px solid var(--border-default);">
          <div class="flex justify-between gap-2" style="color: var(--text-muted);"><span class="font-mono">{{ p.PROMPT_ACTION ?? '—' }}</span><span>{{ p.CREATED ? fmtDateTime(p.CREATED) : '—' }}</span></div>
          <div class="line-clamp-3 break-words" style="color: var(--text-primary);" :title="p.RESPONSE ?? ''">{{ p.PROMPT ?? p.RESPONSE ?? '—' }}</div>
        </li>
      </ol>
      <button v-if="sql" type="button" class="text-[11px] self-start" style="color: var(--text-muted);" @click="showSql = !showSql">조회 SQL</button>
      <SqlBlock v-if="showSql && sql" :code="sql" label="USER_CLOUD_AI_CONVERSATION_PROMPTS" max-height="160px" />
    </template>
  </div>
</template>
