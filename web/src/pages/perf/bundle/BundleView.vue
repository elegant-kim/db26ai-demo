<script setup lang="ts">
/**
 * 넣은 자료 한 벌 — 화면을 고르고, 화면마다 고르는 값(인스턴스 · 기준 …)으로 패널을 거른다.
 * 화면 목록은 서버가 자료 종류에 맞춰 준다: AWR 수집 결과(csv.zip) = 개요 · 부하 · 대기 · Top SQL · 메모리 · ASH,
 * AWR 리포트 여러 장 = 개요 · 두 구간 비교 · 부하 · 대기 · Top SQL · SQL 추적 · 「OS · 메모리」 · Exadata(Exadata 구역이 있을 때), sar.sh 로그 = DB 서버 · 스토리지 서버,
 * EXAchk = 점검 결과 · 항목별 상세. 정기 점검 한 벌(둘 이상)은 개요 하나에 자료마다의 화면이 붙고, 화면 고르기를 자료별로 묶어 보인다.
 * 「두 구간 비교」 는 위에 구간 고르기(BundleCompareBar)가 붙는다 — 고르면 서버가 그 화면만 다시 계산한다.
 */
import { computed, reactive, watch } from 'vue'
import { TriangleAlert } from 'lucide-vue-next'
import Segmented from '@/components/demo/Segmented.vue'
import Badge from '@/components/ui/Badge.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import { useSubTab } from '@/composables/useSubTab'
import { visiblePanels, type Panel, type PartKind, type Screen } from '@/lib/perfBundle'
import { usePerfBundleStore, type BundleSession } from '@/stores/perfBundle'
import BundlePanel from './BundlePanel.vue'
import BundleCompareBar from './BundleCompareBar.vue'

const props = defineProps<{ session: BundleSession }>()
const view = computed(() => props.session.view)
// 화면은 주소(?screen=)와 맞춘다 — 대본 링크 하나로 그 화면이 열리게
const SCREENS = ['overview', 'compare', 'load', 'wait', 'sql', 'sqltrack', 'memory', 'ash', 'os', 'exadata', 'host', 'cell', 'exachk', 'exachk_item']
const { sub: screenId, set: setScreen } = useSubTab<string>(SCREENS, 'overview', 'screen')
const screen = computed(() => view.value.screens.find((s) => s.id === screenId.value) ?? view.value.screens[0])

// 화면 고르기 — 자료가 둘 이상 섞였으면 자료별로 묶는다(개요 | AWR … | sar.sh … | EXAchk …)
const PART_LABEL: Record<PartKind, string> = { awr: 'AWR', sar: 'sar.sh', exachk: 'EXAchk' }
const screenGroups = computed(() => {
  const opt = (s: Screen) => ({ value: s.id, label: s.label })
  const parts = new Set(view.value.screens.map((s) => s.part).filter(Boolean))
  if (parts.size < 2) return [{ label: '', options: view.value.screens.map(opt) }]
  const out: { label: string; options: { value: string; label: string }[] }[] = []
  for (const s of view.value.screens) {
    const label = s.part ? PART_LABEL[s.part] ?? s.part : ''
    const last = out[out.length - 1]
    if (last && last.label === label) last.options.push(opt(s))
    else out.push({ label, options: [opt(s)] })
  }
  return out
})

// 고른 값 — 화면 · 키마다. 처음에는 첫 번째 값
const picked = reactive<Record<string, Record<string, string>>>({})
watch(screen, (s) => {
  const cur = (picked[s.id] ??= {})
  for (const p of s.pickers) if (!p.options.some((o) => o.value === cur[p.key])) cur[p.key] = p.options[0]?.value ?? ''
}, { immediate: true })
// 2.진단결과의 「1.분석에서 보기」 — 그 화면의 고르기를 맞춰 두고 비운다(KeepAlive 라 마운트는 한 번뿐 — 값을 감시한다)
const store = usePerfBundleStore()
watch(() => store.focus, (f) => {
  if (!f || f.session !== props.session.id) return
  const s = view.value.screens.find((x) => x.id === f.screen)
  if (s) {
    const cur = (picked[s.id] ??= {})
    for (const [k, v] of Object.entries(f.picks)) if (s.pickers.some((p) => p.key === k && p.options.some((o) => o.value === v))) cur[k] = v
  }
  store.focus = null
}, { immediate: true })
// 고를 것이 많으면(EXAchk 항목 수십 개) 단추 대신 찾아 고르는 목록
const MANY = 12
const selectOptions = (opts: { value: string; label: string; hint?: string }[]) => opts.map((o) => ({ value: o.value, label: o.label, sub: o.hint }))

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
const isAwr = computed(() => m.value.kind === 'awrhtml')
const isCsv = computed(() => m.value.kind === 'csvzip')
const parts = computed(() => m.value.parts ?? [])
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm" style="color: var(--text-secondary);">
      <!-- sar · EXAchk · 정기 점검 한 벌 — 자료마다 한 줄 -->
      <template v-if="!isAwr && !isCsv">
        <span v-if="parts.length > 1" class="font-semibold" style="color: var(--text-primary);">{{ m.title }}</span>
        <span v-for="(p, i) in parts" :key="p.kind" :class="{ 'font-semibold': parts.length === 1 }" :style="parts.length === 1 ? 'color: var(--text-primary);' : ''">
          <span v-if="parts.length > 1 && i" class="mr-3" style="color: var(--border-strong);">|</span>{{ p.label }}
        </span>
        <Badge v-if="m.skipped" tone="warm">걸러 낸 파일 {{ m.skipped }}개 — 첫 화면 아래에 목록</Badge>
      </template>
      <template v-else>
        <span class="font-semibold" style="color: var(--text-primary);">{{ m.db_name || 'DB' }}</span>
        <span v-if="m.version">{{ m.version }}</span>
        <span v-if="m.begin">{{ m.begin }} ~ {{ m.end }}</span>
        <span>인스턴스 {{ m.instances.length }}개</span>
        <template v-if="isAwr">
          <span>AWR 리포트 {{ m.reports }}장<template v-if="m.interval_min"> · {{ m.interval_min }}분 간격</template></span>
          <span v-if="m.peak" style="color: var(--text-muted);">피크 {{ m.peak }}</span>
          <Badge v-if="m.skipped" tone="warm">걸러 낸 파일 {{ m.skipped }}개 — 개요 아래에 목록</Badge>
        </template>
        <template v-else>
          <span style="color: var(--text-muted);">파일 {{ m.files }}개 중 값 있음 {{ m.files_with_data }}개</span>
          <Badge v-if="m.exa_files && !m.exa_files_with_data" tone="default">Exadata 셀 값 없음</Badge>
          <Badge v-else-if="m.exa_files_with_data" tone="info">Exadata 파일 {{ m.exa_files_with_data }}개 — 아직 읽지 않는다</Badge>
        </template>
      </template>
      <Badge v-if="session.sample" tone="warm">합성 표본 — 지어낸 숫자입니다</Badge>
    </div>
    <div v-if="m.version_mismatch" class="flex items-start gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-warm-soft); border-left: 3px solid var(--accent-warm); color: var(--text-primary);">
      <TriangleAlert :size="16" class="shrink-0 mt-0.5" style="color: var(--accent-warm);" />
      <span>이 묶음을 만든 수집 스크립트의 판({{ m.collector_version }})이 파서가 기준으로 삼은 판({{ m.parser_basis }})과 다릅니다. 열 순서가 달라졌을 수 있으니 숫자를 원본 CSV 와 한 번 대조하세요.</span>
    </div>

    <div class="flex flex-wrap items-center gap-x-5 gap-y-2">
      <div v-for="g in screenGroups" :key="g.label || '-'" class="flex items-center gap-2">
        <span v-if="g.label" class="text-xs shrink-0" style="color: var(--text-muted);">{{ g.label }}</span>
        <Segmented :options="g.options" :model-value="screen.id" @update:model-value="setScreen" />
      </div>
    </div>
    <BundleCompareBar v-if="screen.compare" :session="session" :info="screen.compare" />
    <div v-for="p in screen.pickers" :key="screen.id + p.key" class="flex items-center gap-2 flex-wrap">
      <span class="text-xs shrink-0" style="color: var(--text-muted);">{{ p.label }}</span>
      <div v-if="p.options.length > MANY" class="w-full max-w-2xl">
        <SearchableSelect :options="selectOptions(p.options)" :model-value="picked[screen.id]?.[p.key] ?? ''" @update:model-value="(v: string) => (picked[screen.id][p.key] = v)" />
      </div>
      <Segmented v-else size="sm" :options="p.options" :model-value="picked[screen.id]?.[p.key] ?? ''" @update:model-value="(v: string) => (picked[screen.id][p.key] = v)" />
    </div>

    <template v-for="(g, gi) in groups" :key="screen.id + gi">
      <div v-if="g.narrow" class="grid gap-4 grid-cols-1 lg:grid-cols-2">
        <BundlePanel v-for="(p, i) in g.items" :key="(p.src?.[0] ?? p.title ?? '') + i" :panel="p" />
      </div>
      <BundlePanel v-else :panel="g.items[0]" />
    </template>
    <p v-if="!panels.length" class="text-sm m-0 py-6 text-center" style="color: var(--text-muted);">이 화면에 보여 줄 값이 자료에 없습니다.</p>
  </div>
</template>
