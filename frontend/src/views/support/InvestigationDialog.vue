<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, ticketTime } from '../../api/client'
import { retrievalStatus, toolLabel, type Run } from './investigations'
import SupportDialog from './SupportDialog.vue'
import Button from '../../components/tailadmin/ui/button/Button.vue'

type ScopedRun = Omit<Run, 'context' | 'elapsed_ms' | 'steps'> & {
  elapsed_ms?: number
  context?: Run['context']
  steps: Array<Pick<Run['steps'][number], 'tool' | 'status'> & Partial<Run['steps'][number]>>
}
const props = defineProps<{ record?: Run; ticketId?: string; nested?: boolean }>()
const emit = defineEmits<{ close: [] }>()
const run = ref<ScopedRun | undefined>(props.record)
const loading = ref(false)
const error = ref('')

async function load() {
  if (!props.ticketId || loading.value) return
  loading.value = true
  error.value = ''
  try {
    run.value = await api<ScopedRun>('/support/tickets/' + encodeURIComponent(props.ticketId) + '/source-investigation')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '调查记录读取失败'
  } finally {
    loading.value = false
  }
}

onMounted(() => { if (!props.record) void load() })
</script>

<template>
  <SupportDialog title="调查历史" :nested="nested"
    :description="run && (run.order_number || '通用咨询') + ' · ' + ticketTime(run.started_at)
      + (run.elapsed_ms === undefined ? '' : ' · ' + run.elapsed_ms + ' ms')"
    @close="emit('close')">
    <template #badge>
      <span v-if="run" class="ticket-badge" :data-tone="run.status === '完成' ? 'green' : 'amber'">{{ run.status }}</span>
    </template>
    <p v-if="loading" role="status">正在读取调查记录…</p>
    <div v-else-if="error" role="alert">
      <p class="error">{{ error }}</p><Button variant="outline" @click="load">重新读取</Button>
    </div>
    <template v-else-if="run">
      <p class="investigation-id">调查编号 {{ run.number }}</p>
      <dl v-if="run.context">
        <dt>使用场景</dt><dd>{{ run.context.prompt_key === 'support_ticket_draft' ? '客服工单草稿' : '买家物流问答' }} · Prompt v{{ run.context.prompt_version }}</dd>
        <template v-if="run.context.ticket_id"><dt>关联工单</dt><dd>#{{ run.context.ticket_id }}</dd></template>
        <dt>知识检索</dt><dd>{{ retrievalStatus[run.context.knowledge_status] }}<template v-if="run.context.knowledge_status !== 'not_run'"> · {{ run.context.knowledge_elapsed_ms }} ms</template></dd>
        <template v-if="run.context.sources.length"><dt>引用片段</dt><dd><div v-for="s in run.context.sources" :key="s.chunk_id">{{ s.title }} · v{{ s.version }} · 片段 {{ s.position }}</div></dd></template>
      </dl>
      <ol v-if="run.steps.length" class="investigation-steps">
        <li v-for="(step, index) in run.steps" :key="index"
          :class="{ delegated: step.agent === '物流调查子 Agent' }">
          <strong>{{ toolLabel(step.tool) }}</strong>
          <small><template v-if="step.agent">{{ step.agent }} · </template>{{ step.status }}<template v-if="step.elapsed_ms !== undefined"> · {{ step.elapsed_ms }} ms<template
            v-if="step.tool === 'investigate_signature'">（含子流程）</template></template></small>
          <p v-if="step.tool === 'investigate_signature' && step.status === '成功' && run.steps.some(s => s.agent === '物流调查子 Agent')">
            将签收争议交给物流调查子 Agent。
          </p>
          <p v-else-if="step.evidence">{{ step.evidence }}</p>
        </li>
      </ol>
      <p v-else>该轮没有执行查询工具。</p>
      <p v-if="run.status === '完成' && !run.steps.some(s => s.tool === 'answer_ready')" class="muted">本次问答已完成。</p>
    </template>
    <p v-else>没有找到这次调查记录。</p>
  </SupportDialog>
</template>

<style scoped>
.investigation-id { margin: 0 0 14px; color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }
.investigation-steps { margin: 0; padding-left: 24px; }
.investigation-steps li { padding: 6px 0 10px 4px; border-bottom: 1px solid var(--line); overflow-wrap: anywhere; }
.investigation-steps li:last-child { border-bottom: 0; }
.investigation-steps li.delegated { margin-left: 12px; }
.investigation-steps small { display: block; margin-top: 2px; }
.investigation-steps p { margin: 4px 0 0; }
</style>
