<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { ShieldCheck, Play } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import SearchableSelect from '@/components/ui/SearchableSelect.vue'
import StepList from '@/components/demo/StepList.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { useRunParam } from '@/composables/useRunParam'
import { useDualityStore } from '@/stores/duality'
import { ORDER_VIEW } from '@/lib/duality'

const d = useDualityStore()
const route = useRoute()
const flat = computed(() => d.etagView !== ORDER_VIEW)
useRunParam('/duality', () => { void d.loadViews().then(() => { if (d.hasViews && !d.etagSteps) void d.runEtag() }) }, () => route.query.sub === 'etag')
</script>

<template>
  <Card title="ETag 충돌 시뮬레이션" subtitle="세션 2개가 같은 문서를 조회 — 나중 쓰기는 ORA-42699 로 거부 (낙관적 잠금)" :icon="ShieldCheck">
    <template #actions>
      <div class="w-[220px]"><SearchableSelect v-model="d.etagView" :options="d.viewOptions" placeholder="뷰 선택" :searchable="false" /></div>
      <Button :busy="d.etagBusy" :disabled="!d.hasViews" @click="d.runEtag()"><Play :size="14" :stroke-width="2" /> 시뮬레이션 실행</Button>
    </template>
    <p v-if="flat && d.hasViews" class="text-xs mt-0 mb-3" style="color: var(--accent-warm);">SH 원본 테이블의 첫 문서를 수정한 뒤 원복합니다</p>
    <ErrorBox :message="d.etagError" mono class="mb-3" />
    <EmptyState v-if="d.viewsLoaded && !d.hasViews" :icon="ShieldCheck" title="Duality View 생성" desc="「뷰 관리」에서 생성" compact />
    <EmptyState v-else-if="!d.etagSteps && !d.etagBusy" :icon="ShieldCheck" title="[시뮬레이션 실행]" desc="첫 문서를 조회 · UPDATE 2회 · 원복 (5단계)" compact />
    <StepList v-else :steps="d.etagSteps ?? []" :running="d.etagBusy" fail-label="거부" />
  </Card>
</template>
