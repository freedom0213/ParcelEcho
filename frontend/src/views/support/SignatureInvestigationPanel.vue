<script setup lang="ts">
import { computed, ref } from 'vue'
import { api } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import { toolLabel } from './investigations'
import { useRequest, type Source } from './knowledge'

interface InvestigationResult {
  assessment: { confirmed: string; pending: string; recommendation: string }
  steps: { tool: string; status: '成功' | '失败'; evidence: string }[]
  sources: Source[]
  evidence_version: string
}

const props = defineProps<{ ticketId: number; evidenceVersion: string; pending: boolean }>()
const question = ref('')
const investigation = ref<InvestigationResult>()
const { busy, error, run } = useRequest()
const current = computed(() => investigation.value?.evidence_version === props.evidenceVersion ? investigation.value : undefined)

function investigate() {
  return run(async () => {
    investigation.value = undefined
    investigation.value = await api<InvestigationResult>(`/support/tickets/${props.ticketId}/assistant/investigate`, {
      question: question.value,
      evidence_version: props.evidenceVersion,
    })
  })
}
</script>

<template>
  <div>
    <form class="resource-fields" @submit.prevent="investigate">
      <label>核对问题（选填）
        <textarea v-model="question" rows="2" maxlength="600" placeholder="例如，驿站代收后有没有取件记录？" />
      </label>
      <Button type="submit" size="sm" :disabled="busy || pending">{{ busy ? '正在核对签收…' : '开始签收调查' }}</Button>
    </form>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <section v-if="current" aria-labelledby="signature-findings" aria-live="polite">
      <h3 id="signature-findings">签收调查结果</h3>
      <dl class="signature-findings">
        <dt>已查到</dt><dd>{{ current.assessment.confirmed }}</dd>
        <dt>待核实</dt><dd>{{ current.assessment.pending }}</dd>
        <dt>建议下一步</dt><dd>{{ current.assessment.recommendation }}</dd>
      </dl>
      <details class="ticket-evidence">
        <summary class="support-button small">查看实际工具调用（{{ current.steps.length }}）</summary>
        <ol class="ticket-timeline">
          <li v-for="(step, index) in current.steps" :key="index">
            <strong>{{ toolLabel(step.tool) }}</strong>
            <small v-if="step.status === '失败'"> · 查询失败</small>
            <p>{{ step.evidence }}</p>
          </li>
        </ol>
        <ul v-if="current.sources.length">
          <li v-for="source in current.sources" :key="source.chunk_id">{{ source.title }} · v{{ source.version }} · 片段 {{ source.position }}</li>
        </ul>
      </details>
    </section>
    <p v-else-if="investigation" role="status" class="muted">工单证据已更新，请重新调查。</p>
  </div>
</template>

<style scoped>
textarea { display: block; width: 100%; margin-top: 6px; padding: 10px; resize: vertical;
  border: 1px solid var(--line); border-radius: 8px; font: inherit; }
.signature-findings { margin: 8px 0 12px; }
.signature-findings dt { margin-top: 8px; font-weight: 600; }
.signature-findings dd { margin: 2px 0 0; }
</style>
