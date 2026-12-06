<script setup lang="ts">
/**
 * ⑥ DB성능관리 — 하는 일은 정기 점검(Health Check)과 급한 AWR 분석(2026-12-04 재편, 옛 「AWR 분석」).
 * 서브탭 6개 = 일의 순서(0.수집-가이드 → 1.분석 → 2.진단결과 → 3.보고서) + 참고-KMS + SQL튜닝. 정본은 lib/perf.ts.
 * 지금 동작하는 것은 「0.수집-가이드」(요청 목록 · 안내문) · 「1.분석」 · 「2.진단결과」(규칙의 판정 → 채택 · 기각, 2026-12-05) ·
 * 「3.보고서」(정한 것으로 보고서 초안 — HTML · Markdown, 2026-12-06) · 「참고-KMS」(지식 라이브러리)이고, 나머지(SQL튜닝)는 들어올 내용과 구축 단계를 보여 준다.
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { BookOpen } from 'lucide-vue-next'
import Button from '@/components/ui/Button.vue'
import PageHeader from '@/components/demo/PageHeader.vue'
import SubTabs from '@/components/demo/SubTabs.vue'
import { useSubTab } from '@/composables/useSubTab'
import { menuById } from '@/lib/menu'
import { PERF_TABS, PERF_TAB_IDS, PERF_DEFAULT_TAB, perfHelp, perfTab, type PerfTabId } from '@/lib/perf'
import PerfAnalyze from './perf/PerfAnalyze.vue'
import PerfCollect from './perf/PerfCollect.vue'
import PerfFindings from './perf/PerfFindings.vue'
import PerfKms from './perf/PerfKms.vue'
import PerfPlanned from './perf/PerfPlanned.vue'
import PerfReport from './perf/PerfReport.vue'

const { sub, set } = useSubTab<PerfTabId>(PERF_TAB_IDS, PERF_DEFAULT_TAB)
const tabs = PERF_TABS.map((t) => ({ id: t.id, label: t.label, icon: t.icon }))
const desc = computed(() => perfTab(sub.value).desc)

/** 「사용 설명서」 — 지금 서브탭(과 그 안쪽 나눔)에 맞는 설명서의 그 제목으로(lib/perf.ts 의 PERF_HELP) */
const route = useRoute()
const router = useRouter()
function openHelp() {
  const { doc, anchor } = perfHelp(sub.value, route.query)
  void router.push({ path: menuById('manual').path, query: { sub: 'guide', doc }, hash: anchor ? `#${anchor}` : '' })
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <PageHeader menu="perf" :desc="desc">
      <template #actions>
        <Button variant="secondary" size="sm" title="이 화면의 사용 설명서를 엽니다 — 매뉴얼 › 사용 설명서" @click="openHelp">
          <BookOpen :size="14" :stroke-width="1.75" /> 사용 설명서
        </Button>
      </template>
    </PageHeader>
    <SubTabs :tabs="tabs" :model-value="sub" @update:model-value="(v: string) => set(v as PerfTabId)" />
    <KeepAlive>
      <PerfAnalyze v-if="sub === 'analyze'" />
      <PerfCollect v-else-if="sub === 'collect'" />
      <PerfFindings v-else-if="sub === 'findings'" />
      <PerfKms v-else-if="sub === 'kms'" />
      <PerfReport v-else-if="sub === 'report'" />
      <PerfPlanned v-else :key="sub" :tab="sub" />
    </KeepAlive>
  </div>
</template>
