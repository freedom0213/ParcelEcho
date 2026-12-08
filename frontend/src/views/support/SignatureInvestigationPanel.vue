<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { api, ApiError } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import { toolLabel } from './investigations'
import { useRequest, type Source } from './knowledge'

interface InvestigationResult {
  assessment: { confirmed: string; pending: string; recommendation: string }
  steps: { tool: string; status: '成功' | '失败'; evidence: string }[]
  sources: Source[]
  investigation_id: string
  evidence_version: string
  is_current: boolean
}

const props = defineProps<{
  ticketId: number; evidenceVersion: string; active: boolean; pending: boolean
  canDraft: boolean; draftOccupied: boolean
}>()
const emit = defineEmits<{ draft: [investigationId: string, evidenceVersion: string]; refresh: [] }>()
const question = ref('')
const investigation = ref<InvestigationResult>()
const loaded = ref(false)
const loadingHistory = ref(false)
const { busy, error, run } = useRequest()
const endpoint = computed(() => `/support/tickets/${props.ticketId}/assistant/investigate`)
const current = computed(() => investigation.value?.is_current && investigation.value.evidence_version === props.evidenceVersion)

watch(() => props.active, async active => {
  if (!active || loaded.value || busy.value) return
  loadingHistory.value = true
  await run(async () => {
    try {
      investigation.value = await api<InvestigationResult>(endpoint.value)
    } catch (cause) {
      if (!(cause instanceof ApiError) || cause.status !== 404) throw cause
    }
    loaded.value = true
  })
  loadingHistory.value = false
}, { immediate: true })

function investigate() {
  return run(async () => {
    try {
      investigation.value = await api<InvestigationResult>(endpoint.value, {
        question: question.value,
        evidence_version: props.evidenceVersion,
      })
      loaded.value = true
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === 'ticket_evidence_changed') emit('refresh')
      throw cause
    }
  })
}

function draftFromInvestigation() {
  const result = investigation.value
  if (result && current.value) emit('draft', result.investigation_id, result.evidence_version)
}
</script>

<template>
  <div>
    <form class="resource-fields" @submit.prevent="investigate">
      <label>核对问题（选填）
        <textarea v-model="question" rows="2" maxlength="600" placeholder="例如，驿站代收后有没有取件记录？" />
      </label>
      <Button type="submit" size="sm" :disabled="busy || pending">
        {{ loadingHistory ? '正在读取上次调查…' : busy ? '正在核对签收…' : investigation ? '重新调查' : '开始签收调查' }}
      </Button>
    </form>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <section v-if="investigation" aria-labelledby="signature-findings" aria-live="polite">
      <h3 id="signature-findings">签收调查结果</h3>
      <p v-if="!current" role="status" class="muted">工单证据已更新。本次结果仍可回看，请重新调查后起草。</p>
      <dl class="signature-findings">
        <dt>已查到</dt><dd>{{ investigation.assessment.confirmed }}</dd>
        <dt>待核实</dt><dd>{{ investigation.assessment.pending }}</dd>
        <dt>建议下一步</dt><dd>{{ investigation.assessment.recommendation }}</dd>
      </dl>
      <template v-if="current && canDraft">
        <Button type="button" size="sm" :disabled="busy || pending || draftOccupied"
          @click="draftFromInvestigation">用本次调查起草</Button>
        <p v-if="draftOccupied" class="muted">回复框已有内容，可以继续编辑。</p>
      </template>
      <p v-else-if="current" class="muted">工单进入核实中后，可以使用这次调查起草。</p>
      <details class="ticket-evidence">
        <summary class="support-button small">查看实际工具调用（{{ investigation.steps.length }}）</summary>
        <ol class="ticket-timeline">
          <li v-for="(step, index) in investigation.steps" :key="index">
            <strong>{{ toolLabel(step.tool) }}</strong>
            <small v-if="step.status === '失败'"> · 查询失败</small>
            <p>{{ step.evidence }}</p>
          </li>
        </ol>
        <ul v-if="investigation.sources.length">
          <li v-for="source in investigation.sources" :key="source.chunk_id">{{ source.title }} · v{{ source.version }} · 片段 {{ source.position }}</li>
        </ul>
      </details>
    </section>
  </div>
</template>

<style scoped>
textarea { display: block; width: 100%; margin-top: 6px; padding: 10px; resize: vertical;
  border: 1px solid var(--line); border-radius: 8px; font: inherit; }
.signature-findings { margin: 8px 0 12px; }
.signature-findings dt { margin-top: 8px; font-weight: 600; }
.signature-findings dd { margin: 2px 0 0; }
</style>
