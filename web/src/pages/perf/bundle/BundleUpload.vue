<script setup lang="ts">
/** AWR 수집 결과(csv.zip) 올리기. 자료 올리기가 꺼진 서버(운영)에서는 표본만 열 수 있다. */
import { ref } from 'vue'
import { UploadCloud, PackageOpen, FlaskConical, Lock } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import { usePerfBundleStore } from '@/stores/perfBundle'

const store = usePerfBundleStore()
const input = ref<HTMLInputElement | null>(null)
const over = ref(false)
function pick(files: FileList | null) { const f = files?.[0]; if (f) void store.upload(f) }
</script>

<template>
  <Card title="AWR 수집 결과(csv.zip) 올리기" :icon="PackageOpen"
    subtitle="수집 스크립트가 AWR 을 CSV 로 내린 묶음을 올리면 개요 · 부하 · 대기 · Top SQL · 메모리 · ASH 화면으로 풀어 줍니다. 서버는 파일을 남기지 않고, 결과는 이 브라우저 탭에만 있습니다.">
    <template #actions>
      <Button variant="secondary" size="sm" :busy="store.loading" @click="store.loadSample()"><FlaskConical :size="14" class="mr-1 inline" />표본으로 보기</Button>
    </template>
    <div v-if="store.uploadEnabled" class="drop rounded-lg flex flex-col items-center justify-center gap-1.5 px-4 py-8 cursor-pointer text-center" :class="{ over, busy: store.loading }"
      @click="!store.loading && input?.click()" @dragover.prevent="over = true" @dragleave="over = false" @drop.prevent="over = false; !store.loading && pick($event.dataTransfer?.files ?? null)">
      <UploadCloud :size="30" :stroke-width="1.5" style="color: var(--accent-primary);" />
      <div class="text-sm font-medium" style="color: var(--text-primary);">csv.zip 파일을 놓거나 클릭해서 선택</div>
      <div class="text-xs" style="color: var(--text-muted);">최대 {{ store.meta?.max_mb ?? 100 }}MB · 읽는 데 몇 초 걸리지 않습니다 · LLM 을 거치지 않습니다</div>
      <input ref="input" type="file" accept=".zip" class="hidden" @change="pick(($event.target as HTMLInputElement).files); ($event.target as HTMLInputElement).value = ''" />
    </div>
    <div v-else class="rounded-lg flex items-start gap-3 px-4 py-4" style="background: var(--bg-surface); border: 1px dashed var(--border-strong);">
      <Lock :size="18" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--text-muted);" />
      <div class="text-sm" style="color: var(--text-secondary); line-height: 1.55;">
        이 서버에서는 자료 올리기가 꺼져 있습니다 — 고객 자료는 로컬에서만 다룹니다.
        <span style="color: var(--text-muted);">「표본으로 보기」 는 지어낸 숫자로 만든 묶음(2노드 RAC, 24시간)을 엽니다.</span>
      </div>
    </div>
    <p v-if="store.meta" class="text-xs m-0 mt-3" style="color: var(--text-muted); line-height: 1.5;">
      파서 기준: 수집 스크립트 {{ store.meta.parser_basis }} · 검증 상태: {{ store.meta.verified_note }}
    </p>
  </Card>
</template>

<style scoped>
.drop { border: 2px dashed var(--border-strong); background: var(--bg-surface); transition: border-color 150ms, background 150ms; }
.drop:hover, .drop.over { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.drop.busy { opacity: 0.6; cursor: progress; }
</style>
