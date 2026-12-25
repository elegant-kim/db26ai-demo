<script setup lang="ts">
/**
 * 「환경」 서브탭 — 시연의 시작점. Select AI 가 왜 동작하는가를 한 화면에 놓는다 (2026-09-07 재설계).
 * ① 프로필이 무엇을 보는가 → ② 프로필의 credential_name 이 가리키는 크리덴셜 → ③ provider_endpoint 의 호스트에 대한 ACL.
 * 11건을 덤프하지 않고 이 프로필에 해당하는 것만 보여준다. 조회 SQL 은 접어 두고 펼친다.
 * 마지막 「실제 호출 테스트」가 세 카드가 전부 ✓ 여도 키가 만료됐으면 실패한다는 것을 그 자리에서 드러낸다.
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { Bot, KeyRound, Network, PlugZap, RefreshCw, ChevronRight, ChevronDown } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import KvGrid from '@/components/demo/KvGrid.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { useRunParam } from '@/composables/useRunParam'
import ProfileWizard from './ProfileWizard.vue'
import { fmtMs } from '@/lib/format'
import type { Rows } from '@/lib/normalize'
import { ENV_TEST_PROMPT } from '@/lib/nl2sql'
import { useNl2sqlStore } from '@/stores/nl2sql'

const s = useNl2sqlStore()
const route = useRoute()
onMounted(() => { void s.init(route.query.profile).then(() => s.loadEnv()) })
// `?profile=…&run=1` — 실제 호출 테스트를 바로 돌린다 (설계서 05 §3.3 의 run 규약)
useRunParam('/nl2sql', () => { void s.init(route.query.profile).then(() => s.testCall()) }, () => (route.query.sub ?? 'env') === 'env')

const showSql = ref<Record<string, boolean>>({})
const wizardOpen = ref(false)
const showAllAcl = ref(false)
const toggleSql = (k: string) => { showSql.value[k] = !showSql.value[k] }

// 속성 표 3열을 그대로 보여주지 않는다 — 키:값으로 읽히게, 불리언은 ✓/✗, object_list 는 아래 칩으로
const bool = (v: string | undefined) => (v === 'true' ? '✓ 켜짐' : v === 'false' ? '✗ 꺼짐' : v || '—')
const profileKv = computed(() => {
  const a = s.profileAttrs
  const kv: Record<string, string> = {
    provider: s.provider.label ? `${a.provider || '—'} — ${s.provider.label}` : a.provider || '—',
    model: a.model || '—',
    provider_endpoint: a.provider_endpoint || (s.provider.provider === 'oci' ? `(region 으로 유도) ${s.endpointHost ?? '—'}` : '—'),
    ...s.provider.extra,      // 3-A: OCI region · oci_compartment_id · oci_apiformat · oci_endpoint_id / Azure 리소스 …
    credential_name: a.credential_name || '—',
    annotations: bool(a.annotations),
    comments: bool(a.comments),
    constraints: bool(a.constraints),
    conversation: bool(a.conversation),
    // 1-B: 피드백 벡터 인덱스의 임베딩 모델과 인덱스 존재 — 없으면 FEEDBACK 이 ORA-20048
    embedding_model: a.embedding_model || '— (없음 → 피드백 불가)',
    feedback_index: s.feedbackStatus?.index_name ? `${s.feedbackStatus.index_name} (${s.feedbackStatus.index_rows ?? 0}건)` : '아직 없음 — 첫 피드백 때 생성',
  }
  return kv
})
const credKv = computed(() => {
  const r = s.credentialRow
  return r ? { credential_name: String(r.CREDENTIAL_NAME ?? '—'), username: String(r.USERNAME ?? '—'), enabled: String(r.ENABLED ?? '—'), 유형: s.credKind?.label ?? '—' } : null
})
const PRIVS = ['CONNECT', 'RESOLVE', 'HTTP']
const aclHostRows = computed<Rows>(() => ({
  columns: ['PRINCIPAL', 'PRIVILEGE', 'GRANT_TYPE'],
  rows: s.aclForHost.map((r) => ({ PRINCIPAL: r.PRINCIPAL ?? '—', PRIVILEGE: r.PRIVILEGE ?? '—', GRANT_TYPE: r.GRANT_TYPE ?? r.STATUS ?? '—' })),
}))
</script>

<template>
  <div class="w-full flex flex-col gap-4">
    <ErrorBox :message="s.lastError" mono>
      <!-- 목록을 읽지 못한 것(DB 연결 없음 등)은 「프로필 없음」 이 아니다 — 다시 읽게 한다 (2026-12-25) -->
      <button v-if="!s.profilesLoaded" type="button" class="underline" @click="s.init()">다시 조회</button>
    </ErrorBox>

    <LoadingBlock v-if="s.envLoading && !s.env.profile" label="환경을 읽는 중…" hint="프로필 속성 · 크리덴셜 · 네트워크 ACL" />
    <EmptyState v-else-if="!s.profile && s.profilesLoaded" :icon="Bot" title="AI 프로필이 없습니다" desc="DBMS_CLOUD_AI 프로필 0건" />
    <LoadingBlock v-else-if="!s.profile && !s.lastError" label="프로필 조회 중…" />
    <template v-else-if="!s.profile" />

    <template v-else>
      <!-- 상태 스트립: 한 줄 요약. 아래 세 카드의 결론만 모아 놓는다 -->
      <Card compact>
        <div class="flex flex-wrap items-center gap-2">
          <Badge tone="primary">프로필 · {{ s.profile }}</Badge>
          <Badge tone="code">{{ s.profileAttrs.model || '—' }}</Badge>
          <Badge :tone="s.credOk ? 'positive' : 'negative'">크리덴셜 {{ s.credOk ? '✓' : '✗' }} {{ s.credentialName || '—' }}</Badge>
          <Badge :tone="s.aclOk ? 'positive' : 'negative'">ACL {{ !s.aclRequired ? '필요 없음 (OCI)' : (s.aclOk ? '✓' : '✗') }} {{ s.aclRequired ? (s.endpointHost || '—') : '' }}</Badge>
          <Badge tone="info">참조 테이블 {{ s.objectList.length }}</Badge>
          <Badge tone="info">Annotation {{ s.annotationCount }}</Badge>
          <Badge :tone="s.feedbackStatus?.ready ? 'info' : 'warm'" :title="s.feedbackStatus?.ready ? `프로필 벡터 인덱스 ${s.feedbackStatus.index_name || '(첫 피드백 때 생성)'} · ${s.feedbackStatus.index_rows ?? 0}건` : 'embedding_model 없음 — FEEDBACK 은 ORA-20048'">피드백 {{ s.feedbackStatus ? s.feedbackStatus.app_rows : '—' }}건{{ s.feedbackStatus && !s.feedbackStatus.ready ? ' · 준비 안 됨' : '' }}</Badge>
          <span class="ml-auto flex items-center gap-1"><Button size="sm" variant="secondary" title="DBMS_CLOUD_AI.CREATE_PROFILE" @click="wizardOpen = true">새 프로필 만들기</Button><Button size="sm" variant="ghost" :busy="s.envLoading" @click="s.loadEnv(true)"><RefreshCw :size="14" :stroke-width="1.75" /> 새로고침</Button></span>
        </div>
      </Card>

      <div class="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
        <!-- ① 프로필 -->
        <Card title="① AI 프로필" subtitle="LLM · 참조 테이블" :icon="Bot">
          <KvGrid :data="profileKv" :cols="1" />
          <div class="mt-3">
            <div class="text-xs mb-1.5" style="color: var(--text-muted);">object_list · 참조 테이블 {{ s.objectList.length }}개</div>
            <div v-if="s.objectList.length" class="flex flex-wrap gap-1">
              <Badge v-for="t in s.objectList" :key="t.owner + '.' + t.name" tone="code">{{ t.owner }}.{{ t.name }}</Badge>
            </div>
            <div v-else class="text-sm" style="color: var(--accent-negative);">object_list 0건</div>
          </div>
          <button type="button" class="mt-3 inline-flex items-center gap-1 text-xs" style="color: var(--text-muted);" @click="toggleSql('profile')">
            <component :is="showSql.profile ? ChevronDown : ChevronRight" :size="12" :stroke-width="2" /> 조회 SQL
          </button>
          <SqlBlock v-if="showSql.profile" class="mt-2" :code="s.env.profile?.sql_executed" label="DBA_CLOUD_AI_PROFILE_ATTRIBUTES" max-height="160px" />
        </Card>

        <!-- ② 크리덴셜 -->
        <Card title="② LLM 크리덴셜" subtitle="← 프로필의 credential_name" :icon="KeyRound">
          <template v-if="credKv">
            <KvGrid :data="credKv" :cols="1" />
            <p class="text-[11px] mt-3 m-0" style="color: var(--accent-warm); line-height: 1.5;">ENABLED = 등록 상태 (유효성 아님)</p>
          </template>
          <div v-else class="text-sm" style="color: var(--accent-negative);">
            크리덴셜 없음 — <span class="font-mono">{{ s.credentialName || '—' }}</span> (호출 실패)
            <div class="text-[11px] mt-1" style="color: var(--text-muted);">{{ s.credentialName === 'OCI$RESOURCE_PRINCIPAL' ? 'DBMS_CLOUD_ADMIN.ENABLE_RESOURCE_PRINCIPAL (ADMIN)' : 'DBMS_CLOUD.CREATE_CREDENTIAL' }}</div>
          </div>
          <button type="button" class="mt-3 inline-flex items-center gap-1 text-xs" style="color: var(--text-muted);" @click="toggleSql('credential')">
            <component :is="showSql.credential ? ChevronDown : ChevronRight" :size="12" :stroke-width="2" /> 조회 SQL
          </button>
          <SqlBlock v-if="showSql.credential" class="mt-2" :code="s.env.credential?.sql_executed" label="USER_CREDENTIALS" max-height="160px" />
        </Card>

        <!-- ③ ACL -->
        <Card title="③ 네트워크 ACL" subtitle="← 프로필의 provider_endpoint 호스트" :icon="Network">
          <div v-if="!s.endpointHost" class="text-sm" style="color: var(--text-muted);">{{ s.provider.provider === 'oci' ? 'region 없음 — 호스트 미정' : 'provider_endpoint 없음' }}</div>
          <template v-else>
            <div class="font-mono text-sm break-all mb-1" style="color: var(--text-primary);">{{ s.endpointHost }}</div>
            <div v-if="s.provider.endpointNote" class="text-[11px] mb-2" style="color: var(--text-muted);">{{ s.provider.endpointNote }}</div>
            <div class="flex flex-wrap gap-1.5 mb-3">
              <Badge v-for="p in PRIVS" :key="p" :tone="s.aclPrivs.has(p) ? 'positive' : 'default'">{{ p }} {{ s.aclPrivs.has(p) ? '✓' : '—' }}</Badge>
            </div>
            <ResultTable v-if="s.aclForHost.length" :rows="aclHostRows" dense hide-footer max-height="200px" />
            <div v-else-if="!s.aclRequired" class="text-sm" style="color: var(--accent-positive);">OCI Generative AI — 네트워크 ACL 불필요</div>
            <div v-else class="text-sm" style="color: var(--accent-negative);">ACE 0건 — 호출 시 <span class="font-mono">ORA-24247</span></div>
          </template>
          <p class="text-[11px] mt-3 m-0" style="color: var(--text-muted);">필요 권한 — <span class="font-mono">CONNECT</span> · <span class="font-mono">RESOLVE</span></p>
          <div class="mt-3 flex items-center gap-3">
            <button type="button" class="inline-flex items-center gap-1 text-xs" style="color: var(--text-muted);" @click="toggleSql('acl')">
              <component :is="showSql.acl ? ChevronDown : ChevronRight" :size="12" :stroke-width="2" /> 조회 SQL
            </button>
            <button v-if="s.aclAll" type="button" class="inline-flex items-center gap-1 text-xs" style="color: var(--text-muted);" @click="showAllAcl = !showAllAcl">
              <component :is="showAllAcl ? ChevronDown : ChevronRight" :size="12" :stroke-width="2" /> 전체 {{ s.aclAll.rows.length }}건
            </button>
          </div>
          <SqlBlock v-if="showSql.acl" class="mt-2" :code="s.env.acl?.sql_executed" label="DBA_HOST_ACES" max-height="160px" />
          <ResultTable v-if="showAllAcl && s.aclAll" class="mt-2" :rows="s.aclAll" dense hide-footer max-height="260px" />
        </Card>
      </div>

      <!-- 실제 호출 테스트 — 51번 SQL §6-6 을 화면으로 -->
      <Card title="실제 호출 테스트" :subtitle="`chat — '${ENV_TEST_PROMPT}'`" :icon="PlugZap">
        <template #actions>
          <Button size="sm" :busy="s.envTest.busy" :disabled="!s.profile" @click="s.testCall()"><PlugZap :size="14" :stroke-width="1.75" /> {{ s.profile }} 로 호출</Button>
        </template>
        <LoadingBlock v-if="s.envTest.busy" compact label="LLM 호출 중…" />
        <ErrorBox v-else-if="s.envTest.error" :message="s.envTest.error" title="실패" mono>
          <span class="font-mono">ORA-20404</span> 크리덴셜의 API 키 · <span class="font-mono">ORA-24247</span> 네트워크 ACL
        </ErrorBox>
        <div v-else-if="s.envTest.response" class="flex items-start gap-3">
          <div class="flex-1 text-sm whitespace-pre-wrap" style="color: var(--text-primary);">{{ s.envTest.response }}</div>
          <Badge v-if="s.envTest.elapsedMs != null" tone="code">{{ fmtMs(s.envTest.elapsedMs) }}</Badge>
        </div>
        <div v-else class="text-sm" style="color: var(--text-muted);">호출 전</div>
      </Card>
    </template>
    <ProfileWizard :open="wizardOpen" @close="wizardOpen = false" @created="(name: string) => { wizardOpen = false; s.reloadProfiles(name) }" />
  </div>
</template>
