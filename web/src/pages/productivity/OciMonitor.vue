<script setup lang="ts">
/**
 * ⑤ 생산성 › OCI 환경 모니터링 (2026-11-30, 옛 Property Graph 「현황」·「변경 이력」·「질문(표로)」 을 옮김).
 * 회사 테넌시 중 내 컴파트먼트의 OCI 리소스 — 무엇이 켜져 있고, 누가 관리하고, 무엇이 바뀌었나.
 * 데이터는 oci-ksh-infra 쪽 수집기가 주 1회 스키마 OCIENV 에 넣는다(이 앱은 읽기만). 기본 출처는 실제 환경, 샘플도 고를 수 있다.
 * 안쪽 나눔: 현황 · 리소스 · 변경 이력 · 질문 — `?part=` 로 링크한다. [그래프] 는 Property Graph 의 그래프 탐색으로 넘어가 그 리소스를 펼친다.
 */
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { EyeOff } from 'lucide-vue-next'
import Toggle from '@/components/ui/Toggle.vue'
import Segmented from '@/components/demo/Segmented.vue'
import EnvAsk from '@/components/demo/EnvAsk.vue'
import { useSubTab } from '@/composables/useSubTab'
import { useOciMonStore } from '@/stores/ocimon'
import type { EnvSource } from '@/lib/graph'
import OciStatus from './oci/OciStatus.vue'
import OciResources from './oci/OciResources.vue'
import OciHistory from './oci/OciHistory.vue'

type PartId = 'status' | 'resources' | 'history' | 'ask'
const PARTS: { value: PartId; label: string; hint: string }[] = [
  { value: 'status', label: '현황', hint: '마지막 수집 · 켜져 있는 것 · 코드 밖 리소스 · 점검 결과' },
  { value: 'resources', label: '리소스', hint: '프로젝트 → 컴파트먼트 → 리소스 목록, 필터 · 태그 누락' },
  { value: 'history', label: '변경 이력', hint: '수집 회차마다 생김 · 바뀜 · 지워짐' },
  { value: 'ask', label: '질문', hint: '자연어로 묻기 — Select AI 가 SQL 을 만든다' },
]
const { sub: part, set } = useSubTab<PartId>(PARTS.map((p) => p.value), 'status', 'part', '/productivity')
const o = useOciMonStore()
const router = useRouter()
onMounted(() => { void o.init() })

const sourceOptions = computed(() => (o.meta?.sources ?? []).filter((s) => s.available).map((s) => ({ value: s.id, label: s.label })))
const realInfo = computed(() => o.meta?.sources.find((s) => s.id === 'real') ?? null)
/** [그래프] — Property Graph 의 그래프 탐색으로, 같은 출처로 넘어가 그 리소스를 펼친다 */
function explore(id: string) {
  void router.push({ path: '/graph', query: { sub: 'pg', part: 'explore', source: o.source, focus: id } })
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs" style="color: var(--text-muted);">
      <Segmented :options="PARTS" :model-value="part" @update:model-value="(v: string) => set(v as PartId)" />
      <span class="flex-1"></span>
      <span>데이터</span>
      <Segmented v-if="o.meta" size="sm" :options="sourceOptions" :model-value="o.source" @update:model-value="(v: string) => o.setSource(v as EnvSource)" />
      <span v-if="o.sourceInfo">{{ o.sourceInfo.note }}</span>
      <span v-if="realInfo && !realInfo.available" :title="realInfo.note">· 실제 환경: 꺼짐</span>
      <span class="inline-flex items-center gap-1.5" :title="o.maskLocked ? '서버 설정(ENV_MASK=lock)으로 항상 가립니다' : 'OCID · IP · 이메일을 가립니다'">
        <EyeOff :size="13" :stroke-width="1.75" />
        <Toggle :model-value="o.mask" :disabled="o.maskLocked" label="시연 모드(가림)" @update:model-value="(v: boolean) => o.setMask(v)" />
      </span>
    </div>
    <KeepAlive>
      <OciStatus v-if="part === 'status'" @explore="explore" @part="(v: string) => set(v as PartId)" />
      <OciResources v-else-if="part === 'resources'" @explore="explore" />
      <OciHistory v-else-if="part === 'history'" @explore="explore" />
      <EnvAsk v-else :source="o.source" :mask="o.mask" mode="sql" />
    </KeepAlive>
  </div>
</template>
