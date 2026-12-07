<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { api, ticketTime, type SupportTicket } from '../../api/client'
import { ticketTone, updatedTicket } from './ticketQueue'
import InvestigationDialog from './InvestigationDialog.vue'
import SupportDialog from './SupportDialog.vue'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import { useRequest, type Source } from './knowledge'

const props = defineProps<{ id: string }>()
const emit = defineEmits<{ close: [] }>()
const ticket = ref<SupportTicket>()
const draft = ref('')
const selected = ref<number>()
const replyAction = ref<'reply' | 'complete' | 'close'>('reply')
const reopenDecision = ref<'approve' | 'reject'>('approve')
const pending = ref(false)
const error = ref('')
const assistantOpen = ref(false)
const investigationOpen = ref(false)
const assistantMode = ref<'evidence' | 'draft'>('evidence')
const assistantToggle = ref<InstanceType<typeof Button>>()
const replyInput = ref<HTMLTextAreaElement>()
const instruction = ref('请依据这张工单的核实情况，起草给买家的回复。')
interface DraftReply { draft: string; report_id: number | null; prompt_version: number; sources: Source[] }
const generated = ref<DraftReply>()
const { busy: generating, error: generationError, run: askAssistant } = useRequest()
const path = '/support/tickets/' + encodeURIComponent(props.id)
const reports = computed(() => ticket.value?.events.filter(e => e.kind === 'station_report') ?? [])
const readyReports = computed(() => reports.value.filter(report =>
  !ticket.value?.events.some(e => e.source_report_id === report.id),
))
const published = computed(() => ticket.value?.events.filter(e => e.kind !== 'station_report') ?? [])
const suggestedReply = computed(() => {
  const report = readyReports.value.find(item => item.id === selected.value)
  if (!report || ticket.value?.status !== '核实中') return ''
  return ('您好，关于您反馈的包裹问题，驿站核实结果如下：' + report.text.replace(/^模拟驿站反馈：/, '')).slice(0, 1500)
})

async function closeAssistant() {
  assistantOpen.value = false
  await nextTick()
  const button = assistantToggle.value?.$el as HTMLElement | undefined
  button?.focus()
}

function useSuggestedReply() {
  if (draft.value.trim() || !suggestedReply.value) return
  draft.value = suggestedReply.value
  replyInput.value?.focus()
}
function generate() {
  return askAssistant(async () => {
    generated.value = undefined
    generated.value = await api<DraftReply>(path + '/assistant', { message: instruction.value.trim(), report_id: selected.value })
  })
}
const canInsert = computed(() => generated.value && ticket.value?.status === '核实中'
  && selected.value != null && generated.value.report_id === selected.value && !draft.value.trim()
  && generated.value.draft.length <= 1500)
function insertGenerated() {
  if (canInsert.value && generated.value) { draft.value = generated.value.draft; replyInput.value?.focus() }
}
async function request(action?: 'start' | 'feedback' | 'reopen') {
  if (pending.value) return
  pending.value = true
  error.value = ''
  try {
    if (action === 'feedback') {
      ticket.value = selected.value
        ? await api<SupportTicket>(path + '/feedback', { report_id: selected.value, text: draft.value.trim() })
        : await api<SupportTicket>(path + '/messages', { action: replyAction.value, text: draft.value.trim() })
      draft.value = ''
      replyAction.value = 'reply'
    } else if (action === 'reopen') {
      ticket.value = await api<SupportTicket>(path + '/reopen', { approve: reopenDecision.value === 'approve', text: draft.value.trim() })
      draft.value = ''
    } else {
      ticket.value = await api<SupportTicket>(path + (action ? '/start' : ''), action ? {} : undefined)
    }
    updatedTicket.value = ticket.value
    if (!readyReports.value.some(e => e.id === selected.value)) selected.value = readyReports.value.at(-1)?.id
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '工单操作失败' }
  finally { pending.value = false }
}
onMounted(() => request())
</script>

<template>
  <SupportDialog :title="'工单 #' + id" ticket :wide="assistantOpen"
    :description="ticket && ticket.title + ' · ' + ticket.order_number" @close="emit('close')">
    <template #badge>
      <span v-if="ticket" class="ticket-badge" :data-tone="ticketTone(ticket.status)">{{ ticket.status }}</span>
    </template>
    <template #actions>
      <Button variant="outline" :disabled="pending" @click="request()">刷新工单</Button>
      <Button v-if="ticket" ref="assistantToggle" variant="outline" :aria-expanded="assistantOpen"
        aria-controls="ticket-assistant" @click="assistantOpen = !assistantOpen">AI 助手</Button>
      <Button v-if="ticket?.status === '待核实'" :disabled="pending" @click="request('start')">开始核实</Button>
    </template>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="pending && !ticket" role="status">正在加载工单…</p>
    <div v-if="ticket" class="support-detail" :class="{ 'with-assistant': assistantOpen }">
      <div class="support-detail-main">
      <section class="support-card support-detail-card">
        <h2>买家反馈 <small>{{ ticket.issue_type }}</small></h2>
        <p class="ticket-reply">{{ ticket.question || '暂无关联调查中的买家反馈。' }}</p>
      </section>
      <section class="support-card support-detail-card">
        <h2>订单与物流</h2>
        <dl>
          <dt>订单号</dt><dd>{{ ticket.order_number }}</dd>
          <dt>运单号</dt><dd>{{ ticket.evidence?.运单号 || '暂无记录' }}</dd>
          <dt>签收记录</dt>
          <dd v-if="ticket.evidence?.签收">
            {{ ticket.evidence.签收.status }} · {{ ticket.evidence.签收.location }} ·
            {{ ticketTime(ticket.evidence.签收.occurred_at) }} · 事件 #{{ ticket.evidence.签收.sequence }}
          </dd>
          <dd v-else>暂无签收记录</dd>
        </dl>
        <template v-if="ticket.evidence">
          <details class="ticket-evidence">
            <summary class="support-button small">签收凭证与待核实事项</summary>
            <ul v-if="ticket.evidence.凭证?.length">
              <li v-for="record in ticket.evidence.凭证" :key="record.材料编号">{{ record.材料编号 }} · {{ record.说明 }}</li>
            </ul>
            <p v-else>未查到对应的驿站核实凭证。</p>
            <p><b>待核实</b> · {{ ticket.evidence.待核实 }}</p>
          </details>
        </template>
        <Button v-if="ticket.investigation_id" variant="outline" size="sm" @click="investigationOpen = true">查看 AI 调查记录</Button>
      </section>
      <section class="support-card support-detail-card">
        <h2>驿站反馈 <small>内部核实记录 · 模拟</small></h2>
        <p v-if="!reports.length" class="muted">暂无驿站反馈。</p>
        <ul v-else class="ticket-timeline">
          <li v-for="report in reports" :key="report.id">
            <small>{{ ticketTime(report.occurred_at) }}</small>
            <p>{{ report.text }}</p>
          </li>
        </ul>
      </section>
      <section class="support-card support-detail-card">
        <h2>买家可见的处理进度</h2>
        <ol v-if="published.length" class="ticket-timeline">
          <li v-for="event in published" :key="event.id">
            <small>{{ event.kind === 'buyer_message' ? '买家留言 · ' : event.kind === 'reply' ? '客服回复 · ' : '' }}{{ ticketTime(event.occurred_at) }}</small><p class="ticket-reply">{{ event.text }}</p>
          </li>
        </ol>
        <p v-else class="muted">暂无公开处理进度。</p>
        <form v-if="ticket.status === '核实中'" @submit.prevent="request('feedback')">
          <label v-if="readyReports.length">依据的反馈
            <select v-model="selected" :disabled="pending">
              <option :value="undefined">直接回复</option>
              <option v-for="report in readyReports" :key="report.id" :value="report.id">{{ report.text }}</option>
            </select>
          </label>
          <label v-if="!selected">处理方式
            <select v-model="replyAction" :disabled="pending">
              <option value="reply">回复并请买家补充</option>
              <option value="complete">提供处理结果，等待买家确认</option>
              <option value="close">说明原因并关闭工单</option>
            </select>
          </label>
          <label for="support-reply">给买家的回复
            <textarea id="support-reply" ref="replyInput" v-model="draft" maxlength="1500" rows="4" :disabled="pending"></textarea>
          </label>
          <Button type="submit" :disabled="pending || !draft.trim()">发布回复</Button>
        </form>
        <p v-else-if="ticket.status === '待买家补充'" class="muted">等待买家留言，收到补充后可以继续回复。</p>
        <form v-else-if="ticket.reopen_pending" @submit.prevent="request('reopen')">
          <label>重新开启审核
            <select v-model="reopenDecision" :disabled="pending">
              <option value="approve">批准重新开启</option><option value="reject">拒绝申请</option>
            </select>
          </label>
          <label for="reopen-decision">审核说明
            <textarea id="reopen-decision" v-model="draft" maxlength="1500" rows="3" :disabled="pending"></textarea>
          </label>
          <Button type="submit" :disabled="pending || !draft.trim()">提交审核结果</Button>
        </form>
      </section>
      </div>
      <aside v-show="assistantOpen" id="ticket-assistant" class="support-card support-assistant" aria-labelledby="assistant-title">
        <header class="support-card-head">
          <div><h2 id="assistant-title">工单 AI 助手</h2><p>工单 #{{ ticket.id }} · {{ ticket.order_number }}</p></div>
          <Button variant="ghost" size="icon-sm" aria-label="收起 AI 助手" @click="closeAssistant">×</Button>
        </header>
        <div class="support-assistant-body">
          <div class="support-filters" role="group" aria-label="助手操作">
            <Button :variant="assistantMode === 'evidence' ? 'default' : 'outline'" size="xs"
              :aria-pressed="assistantMode === 'evidence'" @click="assistantMode = 'evidence'">查看证据</Button>
            <Button :variant="assistantMode === 'draft' ? 'default' : 'outline'" size="xs"
              :aria-pressed="assistantMode === 'draft'" @click="assistantMode = 'draft'">回复草稿</Button>
          </div>
          <template v-if="assistantMode === 'evidence'">
            <h3>买家反馈</h3>
            <p class="ticket-reply">{{ ticket.question || '暂无关联调查中的买家反馈。' }}</p>
            <h3>调查记录</h3>
            <p v-if="ticket.evidence?.签收">{{ ticket.evidence.签收.status }} · {{ ticket.evidence.签收.location }}</p>
            <p v-if="ticket.evidence?.待核实" class="ticket-reply">{{ ticket.evidence.待核实 }}</p>
            <p v-if="!ticket.evidence">暂无 AI 调查证据。</p>
            <Button v-if="ticket.investigation_id" variant="outline" size="sm" @click="investigationOpen = true">查看完整调查记录</Button>
          </template>
          <template v-else>
            <form class="resource-fields" @submit.prevent="generate">
              <label>起草要求<textarea v-model="instruction" rows="3" maxlength="1200" required /></label>
              <Button type="submit" size="sm" :disabled="generating || !instruction.trim()">{{ generating ? '正在生成…' : '生成 AI 草稿' }}</Button>
            </form>
            <p v-if="generationError" class="error" role="alert">{{ generationError }}</p>
            <section v-if="generated" aria-live="polite">
              <h3>回复草稿</h3><small>Prompt v{{ generated.prompt_version }}<template v-if="generated.report_id"> · 驿站反馈 #{{ generated.report_id }}</template></small>
              <p class="ticket-reply">{{ generated.draft }}</p>
              <details v-if="generated.sources.length"><summary class="support-button small">引用资料（{{ generated.sources.length }}）</summary>
                <p v-for="source in generated.sources" :key="source.chunk_id">{{ source.title }} · v{{ source.version }} · 片段 {{ source.position }}</p>
              </details><p v-else class="muted">本次草稿未引用知识片段。</p>
              <Button size="sm" variant="outline" :disabled="!canInsert || pending" @click="insertGenerated">填入待审核回复</Button>
              <small v-if="!canInsert">可在核实中将草稿填入空回复框。需选中同一条待发布的驿站反馈，回复上限为 1500 字。</small>
            </section>
            <template v-if="suggestedReply">
              <h3>驿站反馈模板</h3>
              <p class="ticket-reply">{{ suggestedReply }}</p>
              <Button size="sm" :disabled="pending || Boolean(draft.trim())" @click="useSuggestedReply">填入回复框</Button>
              <p v-if="draft.trim()" class="muted">回复框已有内容，可在回复框内继续编辑。</p>
            </template>
          </template>
        </div>
      </aside>
    </div>
  </SupportDialog>
  <InvestigationDialog v-if="investigationOpen && ticket?.investigation_id" nested
    :number="ticket.investigation_id" @close="investigationOpen = false" />
</template>

<style scoped>
select,textarea { display:block; width:100%; margin-top:6px; padding:10px; font:inherit;
  border:1px solid var(--line); border-radius:8px; color:inherit; background:white; }
textarea { resize:vertical; }
</style>
