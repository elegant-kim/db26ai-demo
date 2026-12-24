<script setup lang="ts">
import { computed, ref } from 'vue'
import { UploadCloud, FileText } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import { useAwrStore } from '@/stores/awr'
import { useSystemStore } from '@/stores/system'

const awr = useAwrStore()
const system = useSystemStore()
const input = ref<HTMLInputElement | null>(null)
const over = ref(false)
const providerOptions = computed(() => [
  { value: '', label: '서버 기본', sub: system.llmModel },
  ...system.providers.map((p) => ({ value: p.id ?? p.provider ?? '', label: p.name ?? p.id ?? '', sub: p.model ?? '' })).filter((o) => o.value),
])
function pick(files: FileList | null) { const f = files?.[0]; if (f) void awr.analyze(f) }
</script>

<template>
  <Card title="AWR 리포트 업로드" subtitle="AWR HTML → 8개 보고서 · 카테고리 점수 · 액션 아이템" :icon="FileText">
    <template #actions>
      <label class="text-xs" style="color: var(--text-muted);">LLM</label>
      <div class="w-[240px]"><SearchableSelect v-model="awr.provider" :options="providerOptions" placeholder="LLM 제공자" :searchable="false" /></div>
    </template>
    <div class="drop rounded-lg flex flex-col items-center justify-center gap-1.5 px-4 py-8 cursor-pointer text-center" :class="{ over, busy: awr.loading }"
      role="button" tabindex="0" aria-label="AWR HTML 파일 선택" @click="!awr.loading && input?.click()"
      @keydown.enter.prevent="!awr.loading && input?.click()" @keydown.space.prevent="!awr.loading && input?.click()" @dragover.prevent="over = true" @dragleave="over = false" @drop.prevent="over = false; !awr.loading && pick($event.dataTransfer?.files ?? null)">
      <UploadCloud :size="30" :stroke-width="1.5" style="color: var(--accent-primary);" />
      <div class="text-sm font-medium" style="color: var(--text-primary);">AWR HTML 파일을 놓거나 클릭해서 선택</div>
      <div class="text-xs" style="color: var(--text-muted);">최대 20MB · LLM: {{ awr.providerLabel }}</div>
      <input ref="input" type="file" accept=".html,.htm" class="hidden" @change="pick(($event.target as HTMLInputElement).files); ($event.target as HTMLInputElement).value = ''" />
    </div>
  </Card>
</template>

<style scoped>
.drop { border: 2px dashed var(--border-strong); background: var(--bg-surface); transition: border-color 150ms, background 150ms; }
.drop:hover, .drop.over { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.drop.busy { opacity: 0.6; cursor: progress; }
</style>
