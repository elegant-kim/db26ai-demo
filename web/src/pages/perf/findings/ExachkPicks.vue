<script setup lang="ts">
/**
 * EXAchk 항목 고르기 — CRITICAL · FAIL · WARNING 중 보고서에 올릴 것을 고르고 중요도(상 · 중 · 하)와 "서비스 중에 조치할 수 있나" 를 붙인다.
 * 결과는 EXAchk 의 판정 그대로다(이 앱이 다시 판정하지 않는다). 처음 고른 것(CRITICAL · FAIL)과 처음 중요도는 서버의 제안일 뿐 — 사람이 정한다.
 */
import { computed, ref } from 'vue'
import { ChevronRight, ExternalLink } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import Segmented from '@/components/demo/Segmented.vue'
import { ONLINE, SEVERITIES, type ExachkChoice, type ExachkPick, type Online, type Severity } from '@/lib/perfFindings'

const props = defineProps<{ picks: ExachkPick[]; choices: Record<string, ExachkChoice> }>()
const emit = defineEmits<{ choose: [string, ExachkChoice]; show: [string] }>()

const TONE: Record<ExachkPick['status'], 'negative' | 'warm'> = { CRITICAL: 'negative', FAIL: 'negative', WARNING: 'warm' }
const SEV_OPTS = SEVERITIES.map((s) => ({ value: s, label: s }))
const choice = (p: ExachkPick): ExachkChoice => props.choices[p.id] ?? { pick: p.suggest_pick, sev: p.suggest_sev, online: '확인 필요' }
const set = (p: ExachkPick, patch: Partial<ExachkChoice>) => emit('choose', p.id, { ...choice(p), ...patch })

type Filter = 'all' | 'picked' | 'unpicked'
const filter = ref<Filter>('all')
const counts = computed(() => {
  const c = { picked: 0, 상: 0, 중: 0, 하: 0, online: 0 }
  for (const p of props.picks) {
    const x = choice(p)
    if (!x.pick) continue
    c.picked++; c[x.sev]++
    if (x.online === '가능') c.online++
  }
  return c
})
const FILTERS = computed(() => [
  { value: 'all', label: `전부 ${props.picks.length}` },
  { value: 'picked', label: `고른 것 ${counts.value.picked}` },
  { value: 'unpicked', label: `고르지 않은 것 ${props.picks.length - counts.value.picked}` },
])
const shown = computed(() => props.picks.filter((p) => filter.value === 'all' || (filter.value === 'picked') === choice(p).pick))
const open = ref<Record<string, boolean>>({})
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex items-center gap-3 flex-wrap">
      <Segmented size="sm" :options="FILTERS" :model-value="filter" @update:model-value="(v: string) => (filter = v as Filter)" />
      <span class="text-xs" style="color: var(--text-muted);">
        고른 것의 중요도 상 {{ counts.상 }} · 중 {{ counts.중 }} · 하 {{ counts.하 }} · 서비스 중 조치 가능 {{ counts.online }}
      </span>
    </div>
    <p class="text-xs m-0" style="color: var(--text-muted); line-height: 1.55;">
      결과(CRITICAL · FAIL · WARNING)는 EXAchk 의 판정 그대로입니다. 처음에는 CRITICAL · FAIL 을 골라 두었고 중요도도 결과에 따라 넣어 두었습니다 — 고객 환경에 맞게 바꾸세요.
    </p>
    <div v-if="!shown.length" class="text-sm py-3" style="color: var(--text-muted);">여기에 해당하는 항목이 없습니다.</div>
    <div v-else class="list">
      <div v-for="p in shown" :key="p.id" class="item" :class="{ off: !choice(p).pick }">
        <div class="flex items-start gap-2.5">
          <input type="checkbox" class="chk" :checked="choice(p).pick" :aria-label="`${p.name} — 보고서에 올린다`" @change="set(p, { pick: ($event.target as HTMLInputElement).checked })" />
          <button type="button" class="chev shrink-0" :aria-expanded="!!open[p.id]" :title="open[p.id] ? '접기' : '메시지 · 조치 보기'" @click="open[p.id] = !open[p.id]">
            <ChevronRight :size="16" :style="{ transform: open[p.id] ? 'rotate(90deg)' : 'none', transition: 'transform 120ms' }" />
          </button>
          <Badge class="shrink-0 mt-0.5" :tone="TONE[p.status]">{{ p.status }}</Badge>
          <button type="button" class="min-w-0 flex-1 text-left" @click="open[p.id] = !open[p.id]">
            <div class="text-sm font-medium" style="color: var(--text-primary); line-height: 1.45;">{{ p.name }}</div>
            <div class="text-xs mt-0.5" style="color: var(--text-muted);">{{ p.target }}<template v-if="p.where"> · {{ p.where }}</template></div>
          </button>
          <div class="flex items-center gap-2 shrink-0 flex-wrap justify-end">
            <Segmented size="sm" :options="SEV_OPTS" :model-value="choice(p).sev" @update:model-value="(v: string) => set(p, { sev: v as Severity })" />
            <label class="flex items-center gap-1.5 text-xs" style="color: var(--text-muted);">
              서비스 중 조치
              <select class="sel" :value="choice(p).online" :aria-label="`${p.name} — 서비스 중에 조치할 수 있나`" @change="set(p, { online: ($event.target as HTMLSelectElement).value as Online })">
                <option v-for="o in ONLINE" :key="o" :value="o">{{ o }}</option>
              </select>
            </label>
          </div>
        </div>
        <div v-if="open[p.id]" class="body flex flex-col gap-2.5">
          <div v-if="p.message">
            <div class="text-xs font-semibold mb-1" style="color: var(--text-muted);">메시지</div>
            <p class="text-sm m-0 pre">{{ p.message }}</p>
          </div>
          <div v-if="p.action" class="advice">
            <div class="text-xs font-semibold mb-1" style="color: var(--text-muted);">조치(EXAchk 권고 — 앞부분)</div>
            <p class="text-sm m-0 pre">{{ p.action }}</p>
          </div>
          <div>
            <button type="button" class="link" @click="emit('show', p.id)"><ExternalLink :size="13" />1.분석에서 보기 — 상세 출력 · 조치 전문</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.list { display: flex; flex-direction: column; }
.item { padding: 10px 4px; border-top: 1px solid var(--border-default); }
.item:first-child { border-top: none; }
.item.off .min-w-0 { opacity: 0.6; }
.chk { margin-top: 4px; width: 15px; height: 15px; accent-color: var(--accent-primary); flex-shrink: 0; cursor: pointer; }
.chev { color: var(--text-muted); padding: 2px; margin-top: 1px; border-radius: 4px; }
.chev:hover { color: var(--text-primary); background: var(--bg-surface); }
.sel { padding: 3px 6px; border-radius: var(--radius-control, 6px); font-size: 12.5px; color: var(--text-primary); background: var(--bg-elevated); border: 1px solid var(--border-default); }
.body { margin: 10px 0 2px 56px; }
.pre { color: var(--text-primary); line-height: 1.6; white-space: pre-wrap; word-break: break-word; }
.advice { padding: 8px 12px; border-radius: 6px; background: var(--accent-info-soft); border-left: 3px solid var(--accent-info); }
.link { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--accent-primary); padding: 2px 4px; border-radius: 4px; }
.link:hover { background: var(--accent-primary-soft); }
</style>
