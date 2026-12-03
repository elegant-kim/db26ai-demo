<script setup lang="ts">
/** 묶음 하나 — 화면(개요 · 부하 · 대기 · Top SQL · 메모리 · ASH)을 고르고, 화면마다 고르는 값(인스턴스 · 기준 …)으로 패널을 거른다. */
import { computed, reactive, watch } from 'vue'
import { TriangleAlert } from 'lucide-vue-next'
import Segmented from '@/components/demo/Segmented.vue'
import Badge from '@/components/ui/Badge.vue'
import { useSubTab } from '@/composables/useSubTab'
import { visiblePanels, type Panel } from '@/lib/perfBundle'
import type { BundleSession } from '@/stores/perfBundle'
import BundlePanel from './BundlePanel.vue'

const props = defineProps<{ session: BundleSession }>()
const view = computed(() => props.session.view)
// 화면은 주소(?screen=)와 맞춘다 — 대본 링크 하나로 그 화면이 열리게
const { sub: screenId, set: setScreen } = useSubTab<string>(['overview', 'load', 'wait', 'sql', 'memory', 'ash'], 'overview', 'screen')
const screen = computed(() => view.value.screens.find((s) => s.id === screenId.value) ?? view.value.screens[0])

// 고른 값 — 화면 · 키마다. 처음에는 첫 번째 값
const picked = reactive<Record<string, Record<string, string>>>({})
watch(screen, (s) => {
  const cur = (picked[s.id] ??= {})
  for (const p of s.pickers) if (!p.options.some((o) => o.value === cur[p.key])) cur[p.key] = p.options[0]?.value ?? ''
}, { immediate: true })

const panels = computed(() => visiblePanels(screen.value, picked[screen.value.id] ?? {}))
// 좁은 차트(시계열 낱개)는 두 칸으로, 나머지는 한 줄 전체
const narrow = (p: Panel) => (p.type === 'line' || p.type === 'bar') && !p.wide
const groups = computed(() => {
  const out: { narrow: boolean; items: Panel[] }[] = []
  for (const p of panels.value) {
    const n = narrow(p)
    const last = out[out.length - 1]
    if (last && last.narrow === n && n) last.items.push(p)
    else out.push({ narrow: n, items: [p] })
  }
  return out
})
const m = computed(() => view.value.meta)
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm" style="color: var(--text-secondary);">
      <span class="font-semibold" style="color: var(--text-primary);">{{ m.db_name || 'DB' }}</span>
      <span v-if="m.version">{{ m.version }}</span>
      <span v-if="m.begin">{{ m.begin }} ~ {{ m.end }}</span>
      <span>인스턴스 {{ m.instances.length }}개</span>
      <span style="color: var(--text-muted);">파일 {{ m.files }}개 중 값 있음 {{ m.files_with_data }}개</span>
      <Badge v-if="session.sample" tone="warm">합성 표본 — 실제 수집 결과가 아닙니다</Badge>
      <Badge v-if="m.exa_files && !m.exa_files_with_data" tone="default">Exadata 셀 값 없음</Badge>
      <Badge v-else-if="m.exa_files_with_data" tone="info">Exadata 파일 {{ m.exa_files_with_data }}개 — 화면은 다음 단계</Badge>
    </div>
    <div v-if="m.version_mismatch" class="flex items-start gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
      <TriangleAlert :size="16" class="shrink-0 mt-0.5" style="color: var(--accent-warm);" />
      <span>이 묶음은 수집 스크립트 {{ m.collector_version }} 로 만들었는데 파서는 {{ m.parser_basis }} 기준입니다. 열 순서가 달라졌을 수 있으니 숫자를 원본 CSV 와 한 번 대조하세요.</span>
    </div>

    <Segmented :options="view.screens.map((s) => ({ value: s.id, label: s.label }))" :model-value="screen.id" @update:model-value="setScreen" />
    <div v-for="p in screen.pickers" :key="screen.id + p.key" class="flex items-center gap-2 flex-wrap">
      <span class="text-xs shrink-0" style="color: var(--text-muted);">{{ p.label }}</span>
      <Segmented size="sm" :options="p.options" :model-value="picked[screen.id]?.[p.key] ?? ''" @update:model-value="(v: string) => (picked[screen.id][p.key] = v)" />
    </div>

    <template v-for="(g, gi) in groups" :key="screen.id + gi">
      <div v-if="g.narrow" class="grid gap-4 grid-cols-1 lg:grid-cols-2">
        <BundlePanel v-for="(p, i) in g.items" :key="(p.src?.[0] ?? p.title ?? '') + i" :panel="p" />
      </div>
      <BundlePanel v-else :panel="g.items[0]" />
    </template>
    <p v-if="!panels.length" class="text-sm m-0 py-6 text-center" style="color: var(--text-muted);">이 화면에 보여 줄 값이 묶음에 없습니다.</p>
  </div>
</template>
