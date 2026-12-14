<script setup lang="ts">
import { computed, ref } from 'vue'
import { api, ApiError, ticketTime } from '../../api/client'
import DeskIcon from './DeskIcon.vue'
import { chunkLink, type Source, useRequest } from './knowledge'
import { recordedReport, retrievalStatus, runScene, toolLabel, type Run } from './investigations'

const props = defineProps<{ run: Run }>()
const ticket = computed(() => props.run.context?.ticket_id)
const reportId = computed(() => recordedReport(props.run))
interface Report {
  assessment: { confirmed: string; pending: string; recommendation: string }
  investigation_id: string
  evidence_version: string
  sources: Source[]
  is_current: boolean
}
const report = ref<Report>()
const unavailable = ref(false)
const { busy, error, run: request } = useRequest()
const failures = computed(() => props.run.steps.filter(step => step.status === '失败').length)
function loadReport() {
  if (!ticket.value || !reportId.value || report.value || unavailable.value) return
  return request(async () => {
    try {
      report.value = await api<Report>('/support/tickets/' + ticket.value +
        '/assistant/investigate?investigation_id=' + encodeURIComponent(reportId.value!))
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 404) unavailable.value = true
      else throw cause
    }
  })
}
function onReportToggle(event: Event) {
  if ((event.currentTarget as HTMLDetailsElement).open) void loadReport()
}
</script>

<template>
  <section class="run-detail" aria-label="运行详情">
    <header class="run-detail-head">
      <div>
        <p class="run-scene">{{ runScene(run) }}</p>
        <h2>{{ run.order_number || '通用咨询' }}</h2>
        <p class="run-id"><span>调查编号</span> <code>{{ run.number }}</code></p>
      </div>
      <span class="run-status" :data-status="run.status">{{ run.status }}</span>
    </header>
    <dl class="run-facts">
      <div><dt>开始时间</dt><dd>{{ ticketTime(run.started_at) }}</dd></div>
      <div><dt>总耗时</dt><dd>{{ run.elapsed_ms.toLocaleString('zh-CN') }} <small>ms</small></dd></div>
      <div v-if="run.context"><dt>使用的 Prompt</dt><dd>v{{ run.context.prompt_version }}</dd></div>
    </dl>
    <div class="run-detail-layout">
      <section class="run-history" aria-labelledby="run-steps">
        <div class="run-section-title">
          <h3 id="run-steps">执行过程</h3>
          <span>{{ run.steps.length }} 步<template v-if="failures"> · <span class="run-failure">{{ failures }} 步失败</span></template></span>
        </div>
        <p v-if="!run.steps.length" class="run-empty">这次运行没有保存执行步骤。</p>
        <ol v-else class="run-steps">
          <li v-for="(step, index) in run.steps" :key="index"
            :data-agent="step.agent === '物流调查子 Agent' ? 'logistics' : step.agent === '客服签收调查' || step.agent === '工单助手' ? 'support' : 'main'"
            :data-status="step.status">
            <span class="run-node" aria-hidden="true">{{ index + 1 }}</span>
            <div>
              <header><h4>{{ toolLabel(step.tool) }}</h4>
                <span class="run-status" :data-status="step.status">{{ step.status }}</span>
              </header>
              <p class="run-step-meta">{{ step.agent }}<template v-if="step.elapsed_ms != null"> · {{ step.elapsed_ms }} ms</template></p>
              <details v-if="step.evidence" class="run-evidence" :open="step.status === '失败' || undefined">
                <summary><DeskIcon name="right" />{{ step.status === '失败' ? '失败记录' : '结果与证据' }}</summary>
                <p>{{ step.evidence }}</p>
              </details>
            </div>
          </li>
        </ol>
      </section>
      <section class="run-context" aria-labelledby="run-links">
        <h3 id="run-links">关联资料</h3>
        <div v-if="run.order_number || ticket" class="run-refs">
          <RouterLink v-if="run.order_number" :to="'/manage/orders/' + encodeURIComponent(run.order_number)">
            <DeskIcon name="orders" /><span>订单 <b>{{ run.order_number }}</b></span><DeskIcon name="right" />
          </RouterLink>
          <RouterLink v-if="ticket" :to="'/manage/tickets/' + ticket">
            <DeskIcon name="tickets" /><span>工单 <b>#{{ ticket }}</b></span><DeskIcon name="right" />
          </RouterLink>
        </div>
        <details v-if="ticket && reportId" class="run-report" @toggle="onReportToggle">
          <summary><DeskIcon name="documents" />{{ reportId === run.number ? '签收调查报告' : '来源调查报告' }}<DeskIcon name="right" /></summary>
          <p v-if="busy" role="status">正在读取报告…</p>
          <p v-else-if="error" role="alert">{{ error }} <button class="run-action" @click="loadReport">重试</button></p>
          <p v-else-if="unavailable">关联报告无法查看或已不存在。</p>
          <template v-else-if="report">
            <p v-if="!report.is_current" class="run-note">工单证据已更新，此报告为历史记录。</p>
            <dl class="run-report-body">
              <dt>已查到</dt><dd>{{ report.assessment.confirmed }}</dd>
              <dt>待核实</dt><dd>{{ report.assessment.pending }}</dd>
              <dt>建议下一步</dt><dd>{{ report.assessment.recommendation }}</dd>
            </dl>
          </template>
        </details>
        <div v-if="run.context" class="run-knowledge">
          <h4>知识检索</h4>
          <p>{{ retrievalStatus[run.context.knowledge_status] }}
            <template v-if="run.context.knowledge_status !== 'not_run'"> · {{ run.context.knowledge_elapsed_ms }} ms</template>
          </p>
          <RouterLink v-for="source in run.context.sources" :key="source.chunk_id" :to="chunkLink(source)">
            {{ source.title }}<small>v{{ source.version }} · 片段 {{ source.position }}</small>
          </RouterLink>
        </div>
        <p v-if="!run.order_number && !run.context" class="run-note">暂无关联资料。</p>
      </section>
    </div>
  </section>
</template>
