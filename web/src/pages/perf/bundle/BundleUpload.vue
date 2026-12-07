<script setup lang="ts">
/**
 * 자료 넣기 — 입구가 셋이고, 어느 입구로 들어와도 아래 화면은 같다(2026-12-04).
 *  ① 이 Mac에서 분석: 정기 점검 한 벌(AWR 리포트 여러 장 · sar.sh 로그 · EXAchk 결과 — 파일 · 폴더 · zip 그대로, 섞어서) 또는
 *     AWR 수집 결과(csv.zip). 종류는 서버가 알아본다. 자료 올리기가 꺼진 서버(운영)에서는 잠겨 있다 — 고객 자료는 로컬에서만 다룬다.
 *  ② 외부 프로그램 결과 가져오기: 사내 PC 의 분석 프로그램이 만든 결과 — 프로그램을 확보한 뒤 만든다(자리만).
 *  ③ 표본으로 보기: 지어낸 숫자의 묶음 — 정기 점검 한 벌 · AWR 리포트만 · 급한 AWR 분석(정상 · 문제 구간) · csv.zip.
 * 자료가 들어오면 한 줄로 접는다(2026-12-07, 사용자 요청 — 넣은 뒤에도 카드가 화면 위를 차지했다). 「다른 자료 넣기」 로 펼치고,
 * 새 자료가 들어오면 다시 접는다. 접힌 줄에도 끌어다 놓을 수 있다(자료 올리기가 켜진 곳에서만 — 새 탭으로 연다).
 */
import { computed, ref, watch } from 'vue'
import { UploadCloud, FolderInput, FlaskConical, Lock, HardDriveDownload, Laptop, ChevronUp, Plus } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import { filesFromDrop } from '@/lib/perfBundle'
import { usePerfBundleStore } from '@/stores/perfBundle'

const store = usePerfBundleStore()
const fileInput = ref<HTMLInputElement | null>(null)
const dirInput = ref<HTMLInputElement | null>(null)
const over = ref(false)

function pick(e: Event) {
  const el = e.target as HTMLInputElement
  const files = Array.from(el.files ?? [])
  el.value = ''
  if (files.length) void store.upload(files)
}
async function drop(e: DragEvent) {
  over.value = false
  if (store.loading) return
  const files = await filesFromDrop(e.dataTransfer)
  if (files.length) void store.upload(files)
}

/** 펼쳐 두었나 — 넣은 자료가 없으면 이 값과 상관없이 펼친다 */
const open = ref(false)
const folded = computed(() => store.sessions.length > 0 && !open.value)
watch(() => store.sessions.length, (n, old) => { if (n > (old ?? 0)) open.value = false })   // 새 자료가 들어왔다 — 다시 접는다
/** 접힌 줄에 놓은 것 — 자료 올리기가 꺼진 곳(운영)에서는 받지 않는다(놓아도 브라우저가 그 파일을 열지 않게 막기만 한다) */
function dropFolded(e: DragEvent) {
  if (store.uploadEnabled) void drop(e)
  else over.value = false
}
</script>

<template>
  <!-- 넣은 자료가 있으면 한 줄로 -->
  <section v-if="folded" class="fold flex items-center gap-x-3 gap-y-2 flex-wrap" :class="{ over }" aria-label="자료 넣기"
    @dragover.prevent="over = store.uploadEnabled" @dragleave="over = false" @drop.prevent="dropFolded">
    <h3 class="font-semibold text-sm m-0 flex items-center gap-1.5 shrink-0" style="color: var(--text-primary);">
      <FolderInput :size="16" :stroke-width="1.75" />자료 넣기
    </h3>
    <span class="text-sm" style="color: var(--text-secondary);">넣은 자료 {{ store.sessions.length }}벌 — 아래 탭으로 오갑니다</span>
    <span v-if="store.uploadEnabled" class="text-xs" style="color: var(--text-muted);">이 줄에 파일 · 폴더를 끌어다 놓아도 새 탭으로 열립니다</span>
    <Button class="ml-auto" variant="secondary" size="sm" :busy="store.loading" @click="open = true">
      <Plus :size="14" :stroke-width="2" />다른 자료 넣기
    </Button>
  </section>

  <Card v-else title="자료 넣기" :icon="FolderInput" subtitle="어느 입구로 들어와도 아래 화면은 같습니다. 서버는 파일을 남기지 않고, 결과는 이 브라우저 탭에만 있습니다.">
    <template v-if="store.sessions.length" #actions>
      <Button variant="ghost" size="sm" :disabled="store.loading" title="넣은 자료가 있으면 이 카드를 한 줄로 접어 둡니다" @click="open = false">
        <ChevronUp :size="14" :stroke-width="2" />접기
      </Button>
    </template>
    <div class="grid gap-3 grid-cols-1 lg:grid-cols-3">
      <!-- ① 직접 분석 -->
      <section class="entry lg:col-span-1 flex flex-col gap-2">
        <header class="flex items-center gap-2">
          <Laptop :size="16" :stroke-width="1.75" style="color: var(--accent-primary);" />
          <h4 class="text-sm font-semibold m-0" style="color: var(--text-primary);">이 Mac에서 분석</h4>
        </header>
        <template v-if="store.uploadEnabled">
          <div class="drop rounded-lg flex flex-col items-center justify-center gap-1.5 px-3 py-6 cursor-pointer text-center grow" :class="{ over, busy: store.loading }"
            @click="!store.loading && fileInput?.click()" @dragover.prevent="over = true" @dragleave="over = false" @drop.prevent="drop">
            <UploadCloud :size="28" :stroke-width="1.5" style="color: var(--accent-primary);" />
            <div class="text-sm font-medium" style="color: var(--text-primary);">파일이나 폴더를 끌어다 놓기</div>
            <div class="text-xs" style="color: var(--text-muted); line-height: 1.5;">정기 점검 자료 폴더를 그대로 — AWR 리포트(.html) ·<br />sar.sh 로그 · EXAchk 결과(zip), 또는 AWR 수집 결과(csv.zip).<br />급한 분석은 정상 · 문제 구간 폴더 둘을 같이</div>
          </div>
          <div class="flex gap-2">
            <Button variant="secondary" size="sm" :disabled="store.loading" @click="fileInput?.click()">파일 선택</Button>
            <Button variant="secondary" size="sm" :disabled="store.loading" @click="dirInput?.click()">폴더 선택</Button>
          </div>
          <input ref="fileInput" type="file" multiple accept=".html,.htm,.zip,.csv,.log,.txt,.json" class="hidden" @change="pick" />
          <input ref="dirInput" type="file" webkitdirectory class="hidden" @change="pick" />
          <p class="text-xs m-0" style="color: var(--text-muted); line-height: 1.5;">
            한 번에 {{ store.meta?.max_files ?? 1000 }}개 · zip 은 {{ store.meta?.max_upload_mb ?? 4096 }}MB(AWR 수집 결과 csv.zip 은 {{ store.meta?.max_mb ?? 100 }}MB)까지.
            종류는 알아서 구분하고 LLM 을 거치지 않습니다.
          </p>
        </template>
        <div v-else class="rounded-lg flex items-start gap-2.5 px-3 py-3 grow" style="background: var(--bg-surface); border: 1px dashed var(--border-strong);">
          <Lock :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--text-muted);" />
          <div class="text-sm" style="color: var(--text-secondary); line-height: 1.55;">
            <b>이 서버에서는 자료 넣기가 꺼져 있습니다.</b> 자료를 넣는 칸은 Mac 에서 띄운 앱(<span class="font-mono">localhost:8247</span>)의 이 자리에 열립니다.
            <span style="color: var(--text-muted);">고객 자료가 운영 서버로 올라가지 않게 한 것입니다 — 여기서는 표본으로 화면만 볼 수 있습니다.</span>
          </div>
        </div>
      </section>

      <!-- ② 외부 프로그램 결과 -->
      <section class="entry flex flex-col gap-2" style="opacity: 0.75;">
        <header class="flex items-center gap-2">
          <HardDriveDownload :size="16" :stroke-width="1.75" style="color: var(--text-muted);" />
          <h4 class="text-sm font-semibold m-0" style="color: var(--text-primary);">외부 프로그램 결과 가져오기</h4>
          <Badge tone="default">준비 중</Badge>
        </header>
        <p class="text-sm m-0 grow" style="color: var(--text-secondary); line-height: 1.55;">
          고객 자료를 밖으로 꺼낼 수 없을 때 — 사내 PC 의 분석 프로그램이 뽑은 <b>CSV 폴더</b>만 가져와 같은 화면 · 같은 진단결과 · 같은 보고서로 잇습니다. 원본 파일은 고객사 밖으로 나오지 않습니다.
        </p>
        <p class="text-xs m-0" style="color: var(--text-muted); line-height: 1.5;">
          그 프로그램이 읽는 옛 버전 AWR · Statspack · ExaWatcher · OSWatcher 도 이 길로 받습니다. CSV 한 벌의 모양을 확인한 뒤 만듭니다 — 지금 넣으면 「걸러 낸 것」 에 적히기만 합니다.
        </p>
      </section>

      <!-- ③ 표본 -->
      <section class="entry flex flex-col gap-2">
        <header class="flex items-center gap-2">
          <FlaskConical :size="16" :stroke-width="1.75" style="color: var(--accent-warm);" />
          <h4 class="text-sm font-semibold m-0" style="color: var(--text-primary);">표본으로 보기</h4>
        </header>
        <p class="text-sm m-0 grow" style="color: var(--text-secondary); line-height: 1.55;">
          지어낸 숫자로 만든 Exadata 2노드 RAC 입니다 — 정기 점검 한 벌(AWR 리포트 하루치 · sar.sh 로그 사흘치 · EXAchk 결과), AWR 만, 또는 급한 AWR 분석(지난주 같은 시각의 정상 구간과 문제 구간을 폴더 둘로). 화면을 익히거나 시연할 때 씁니다.
        </p>
        <div class="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" :busy="store.loading" @click="store.loadSample('hc')">정기 점검 한 벌</Button>
          <Button variant="secondary" size="sm" :busy="store.loading" @click="store.loadSample('awr')">AWR 리포트 47장</Button>
          <Button variant="secondary" size="sm" :busy="store.loading" @click="store.loadSample('urgent')">급한 AWR 분석(정상 · 문제 구간)</Button>
          <Button variant="secondary" size="sm" :busy="store.loading" @click="store.loadSample('csv')">AWR 수집 결과(csv.zip)</Button>
        </div>
      </section>
    </div>
    <p v-if="store.meta" class="text-xs m-0 mt-3" style="color: var(--text-muted); line-height: 1.6;">
      읽기 기준과 검증 상태 — AWR 리포트: {{ store.meta.awr_basis }} · {{ store.meta.awr_verified_note }}
      <template v-if="store.meta.exa_verified_note"><br />AWR 의 Exadata 구역: {{ store.meta.exa_verified_note }}</template>
      <template v-if="store.meta.sar_basis"><br />서버 자원 로그: {{ store.meta.sar_basis }} · {{ store.meta.sar_verified_note }}</template>
      <template v-if="store.meta.exachk_basis"><br />EXAchk: {{ store.meta.exachk_basis }} · {{ store.meta.exachk_verified_note }}</template>
      <br />AWR 수집 결과(csv.zip): 수집 스크립트 {{ store.meta.parser_basis }} · {{ store.meta.verified_note }}
    </p>
  </Card>
</template>

<style scoped>
.fold {
  padding: 10px 16px; border: 1px solid var(--border-default); border-radius: var(--radius-card);
  background: var(--bg-elevated); box-shadow: var(--shadow-card); transition: border-color 150ms, background 150ms;
}
.fold.over { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.entry { border: 1px solid var(--border-default); border-radius: 10px; padding: 14px; background: var(--bg-elevated); }
.drop { border: 2px dashed var(--border-strong); background: var(--bg-surface); transition: border-color 150ms, background 150ms; }
.drop:hover, .drop.over { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.drop.busy { opacity: 0.6; cursor: progress; }
</style>
