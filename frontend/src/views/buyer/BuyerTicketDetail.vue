<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ApiError, api, buyerTicketNotificationVersion, ticketTime, type BuyerTicketDetail } from '../../api/client'
import BuyerIcon from './BuyerIcon.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'
import BuyerTicketBadge from './BuyerTicketBadge.vue'
import { shipmentTone } from './shipmentStatus'

const props = defineProps<{ ticketId: string }>()
const route = useRoute()
const listLink = computed(() => ({ path: '/buyer/tickets', query: { order: route.query.order } }))
const path = '/buyer/tickets/' + encodeURIComponent(props.ticketId)
const ticket = ref<BuyerTicketDetail>()
const loading = ref(false)
const saving = ref(false)
const mode = ref<'confirm' | 'reopen'>()
const draft = ref('')
const error = ref('')
const readError = ref(false)
const end = ref<HTMLElement>()
const records = computed(() => (ticket.value?.events ?? []).flatMap(event => {
  if (event.kind === 'submitted' && ticket.value?.submitted_question) {
    return [event, { ...event, id: -event.id, kind: 'buyer_message', text: ticket.value.submitted_question }]
  }
  return [event]
}))
const canReopen = computed(() => !!ticket.value && ['待买家确认', '已解决', '已关闭'].includes(ticket.value.status) && !ticket.value.reopen_pending)
const waitingForSupport = computed(() => ticket.value?.status === '待核实' || ticket.value?.status === '核实中')
const actionHint = computed(() => {
  if (ticket.value?.reopen_pending) return '审核期间，留言暂未开放。'
  if (ticket.value?.status === '待买家确认') return '如果问题已解决，可以确认结单。仍需处理时，可以申请重新开启。'
  return '当前工单已停止接收留言。'
})
const hint = computed(() => {
  if (ticket.value?.reopen_pending) return '重新开启申请已提交，等待客服审核。'
  const hints: Record<string, string> = {
    待核实: '下一步由客服受理，受理后会在处理记录中显示。', 核实中: '客服正在核实订单问题，可在处理记录中查看已公开的进展。',
    待买家补充: '下一步由你补充信息。请先查看最新客服回复。',
    待买家确认: '客服已给出处理结果，请确认问题是否解决。',
    已解决: '工单已完成。如还有问题，可以申请重新开启。',
    已关闭: '工单已关闭。如需继续处理，可以申请重新开启。',
  }
  return hints[ticket.value?.status ?? ''] || '请查看处理记录了解最新进度。'
})
const eventLabels: Record<string, string> = {
  submitted: '工单已创建', started: '客服已受理', completed: '客服已提交处理结果',
  resolved: '买家已确认解决', closed: '工单已关闭', reopen_requested: '买家申请重新开启',
  reopened: '客服已重新开启工单', reopen_rejected: '客服未批准重新开启',
}

async function display(item: BuyerTicketDetail) {
  ticket.value = item
  await nextTick()
  const latest = item.events.at(-1)
  if (!latest || !end.value?.isConnected) return
  try {
    await api<void>(path + '/read', { event_id: latest.id })
    readError.value = false
    buyerTicketNotificationVersion.value++
  } catch {
    readError.value = true
  }
}
async function load() {
  if (loading.value || saving.value) return
  loading.value = true
  error.value = ''
  try {
    await display(await api<BuyerTicketDetail>(path))
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.message : '暂时无法加载工单，请重试。'
  } finally {
    loading.value = false
  }
}
async function send() {
  if (!ticket.value || loading.value || saving.value) return
  if (mode.value !== 'confirm' && !draft.value.trim()) return
  saving.value = true
  error.value = ''
  try {
    if (mode.value === 'confirm') {
      await api('/tickets/' + ticket.value.id + '/confirm-resolution', undefined, 'POST')
      await display(await api<BuyerTicketDetail>(path))
    } else {
      await display(await api<BuyerTicketDetail>(path + (mode.value === 'reopen' ? '/reopen' : '/messages'), { text: draft.value.trim() }))
    }
    draft.value = ''
    mode.value = undefined
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.message : '暂时无法提交，请重试。'
  } finally {
    saving.value = false
  }
}
function cancel() { mode.value = undefined; draft.value = '' }
onMounted(load)
</script>

<template>
  <BuyerWorkspace :title="ticket?.title || '工单详情'" description="查看工单处理记录、客服回复和关联订单。" eyebrow="售后服务">
    <template #before><RouterLink class="buyer-back buyer-text-link" :to="listLink">‹ 返回服务工单</RouterLink></template>
    <template #actions>
      <button class="buyer-button" type="button" :disabled="loading || saving" @click="load">{{ loading ? '加载中…' : '刷新进度' }}</button>
    </template>
    <section class="ticket-detail">
    <p v-if="ticket" class="heading-meta">工单 #{{ ticket.id }} <span v-if="ticket.created_at">· 提交于 {{ ticketTime(ticket.created_at) }}</span><BuyerTicketBadge :status="ticket.status" /></p>
    <p v-if="loading && !ticket" role="status">正在读取工单…</p>
    <p v-if="error && !ticket" class="error" role="alert">{{ error }}</p>
    <div v-if="ticket" class="columns">
      <section class="ticket-panel" aria-labelledby="record-title">
        <h2 id="record-title">处理记录</h2>
        <ol v-if="records.length" class="records">
          <li v-for="event in records" :key="event.id">
            <span class="timeline-icon" :class="{ 'from-buyer': event.kind === 'buyer_message', 'from-staff': event.kind === 'reply' }">
              <BuyerIcon :name="event.kind === 'buyer_message' ? 'message' : event.kind === 'reply' ? 'headset' : 'layers'" />
            </span>
            <article v-if="event.kind === 'buyer_message' || event.kind === 'reply'" class="note" :class="{ staff: event.kind === 'reply' }">
              <div class="record-heading"><strong>{{ event.kind === 'reply' ? '人工客服' : '我的留言' }}</strong><time :datetime="event.occurred_at">{{ ticketTime(event.occurred_at) }}</time></div>
              <p>{{ event.text }}</p>
            </article>
            <div v-else class="system">
              <div class="record-heading"><strong>{{ eventLabels[event.kind] || event.text }}</strong><time :datetime="event.occurred_at">{{ ticketTime(event.occurred_at) }}</time></div>
              <p v-if="['reopen_requested', 'reopened', 'reopen_rejected'].includes(event.kind)">{{ event.text }}</p>
            </div>
          </li>
        </ol>
        <p v-else class="muted records-empty">暂无公开处理记录。</p>
        <div ref="end" class="reply-area">
          <p v-if="readError" class="muted" role="status">未能更新未读状态，可刷新进度后重试。</p>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
          <form v-if="mode === 'reopen' || (!mode && ticket.status === '待买家补充')" @submit.prevent="send">
            <label for="ticket-note">{{ mode === 'reopen' ? '重新开启原因' : '补充留言' }}</label>
            <textarea id="ticket-note" v-model="draft" rows="4" maxlength="1500" required :disabled="saving || loading"
              :placeholder="mode === 'reopen' ? '说明问题仍未解决的原因' : '补充客服需要核实的信息'"></textarea>
            <div class="actions">
              <button v-if="mode" class="button" type="button" :disabled="saving || loading" @click="cancel">取消</button>
              <button class="button primary" type="submit" :disabled="saving || loading || !draft.trim()">{{ saving ? '提交中…' : mode === 'reopen' ? '提交申请' : '提交留言' }}</button>
            </div>
          </form>
          <template v-else-if="mode === 'confirm'">
            <p>请确认问题已经解决。提交后，工单将标记为已完成。</p>
            <div class="actions">
              <button class="button" type="button" :disabled="saving || loading" @click="cancel">取消</button>
              <button class="button primary" type="button" :disabled="saving || loading" @click="send">{{ saving ? '提交中…' : '确认结单' }}</button>
            </div>
          </template>
          <div v-else-if="waitingForSupport" class="waiting-reply" role="status">
            <span class="waiting-icon"><BuyerIcon name="clock" /></span>
            <div>
              <strong>{{ ticket.status === '待核实' ? '等待客服受理' : '等待客服回复' }}</strong>
              <p>当前暂不能留言。客服回复后，消息中心会通知你。如需补充信息，留言框会在这里开放。</p>
            </div>
          </div>
          <template v-else>
            <p role="status">{{ actionHint }}</p>
            <div v-if="canReopen" class="actions">
              <button class="button" type="button" :disabled="loading" @click="mode = 'reopen'">申请重新开启</button>
              <button v-if="ticket.status === '待买家确认'" class="button primary" type="button" :disabled="loading" @click="mode = 'confirm'">确认已解决</button>
            </div>
          </template>
        </div>
      </section>
      <aside class="ticket-sidebar" aria-label="工单侧栏">
        <section class="ticket-panel">
          <h2>关联订单</h2>
          <div class="product">
            <span class="product-icon"><BuyerIcon name="box" /></span>
            <div>
              <strong>{{ ticket.product }}</strong>
              <span class="shipment-status" :data-tone="shipmentTone(ticket.shipment_status)">{{ ticket.shipment_status }}</span>
            </div>
          </div>
          <dl>
            <div><dt>订单编号</dt><dd>{{ ticket.order_number }}</dd></div>
            <div><dt>运单编号</dt><dd>{{ ticket.tracking_number || '暂无' }}</dd></div>
          </dl>
          <RouterLink class="link" :to="{ path: '/buyer/tracking', query: { order: ticket.order_number, parcel: ticket.parcel_id ?? undefined } }">查看物流详情 →</RouterLink>
        </section>
        <section class="ticket-panel">
          <h2>工单信息</h2>
          <dl>
            <div><dt>工单编号</dt><dd>#{{ ticket.id }}</dd></div>
            <div><dt>问题类型</dt><dd>{{ ticket.issue_type }}</dd></div>
            <div><dt>创建来源</dt><dd>{{ ticket.source || '暂无记录' }}</dd></div>
            <div><dt>创建时间</dt><dd><time v-if="ticket.created_at" :datetime="ticket.created_at">{{ ticketTime(ticket.created_at) }}</time><span v-else>暂无记录</span></dd></div>
            <div><dt>最近更新</dt><dd><time v-if="ticket.updated_at" :datetime="ticket.updated_at">{{ ticketTime(ticket.updated_at) }}</time><span v-else>暂无记录</span></dd></div>
          </dl>
        </section>
        <section class="ticket-panel guidance"><h2>当前处理提示</h2><p>{{ hint }}</p></section>
      </aside>
    </div>
    </section>
  </BuyerWorkspace>
</template>

<style scoped>
.ticket-detail { display:grid; gap:12px; color:var(--ink); }
.link { color:var(--blue); font-weight:650; text-decoration:none; }
.link:hover { text-decoration:underline; }
.heading-meta,.record-heading,.actions,.product { display:flex; gap:9px; align-items:center; flex-wrap:wrap; }
h2,p,dl { margin:0; }
h2 { font-size:16px; }
.heading-meta,.muted,time,dt { color:var(--subtle); font-size:13px; }
.heading-meta { margin-top:5px; }
.columns { display:grid; grid-template-columns:minmax(0,1fr) minmax(270px,.43fr); gap:29px; align-items:start;border-top:1px solid var(--strong-edge);padding-top:16px; }
.ticket-panel { background:var(--surface); min-width:0; border:0;padding:0; }
.ticket-sidebar { display:grid; gap:8px; min-width:0; align-self:start; }
.ticket-sidebar { border-left:1px solid var(--edge);padding-left:20px; } .ticket-sidebar .ticket-panel { padding:8px 0; }
.records { list-style:none; margin:16px 0 0; padding:0; }
.records li { position:relative; padding:0 0 17px 35px; }
.records li:not(:last-child)::before { position:absolute; inset:13px auto -13px 12px; content:''; width:1px; background:var(--edge); }
.timeline-icon { position:absolute; top:0; left:0; display:grid; place-items:center; width:25px; height:25px; border:1px solid var(--edge); border-radius:50%; color:var(--subtle); background:var(--soft); }
.timeline-icon svg { width:14px; height:14px; }
.timeline-icon.from-buyer { color:var(--subtle); background:var(--surface); }
.timeline-icon.from-staff { color:var(--purple); background:var(--field); border-color:var(--edge); }
.records li:last-child { padding-bottom:0; }
.system { padding:3px 0; color:var(--subtle); font-size:13px; }
.system p,.note p { margin-top:5px; white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.65; }
 .note { background:none; border-bottom:1px solid var(--edge); padding:3px 0 12px; font-size:14px; }
.note.staff strong {color:var(--purple);}
time { font-size:12px; }
.records-empty { margin-top:8px; }
.reply-area { margin-top:18px; padding:12px; background:var(--soft); border:1px solid var(--edge); border-radius:9px; font-size:14px; }
.reply-area label { font-weight:650; }
.waiting-reply { display:flex; align-items:flex-start; gap:10px; }
.waiting-icon { display:grid; place-items:center; flex:none; width:30px; height:30px; border-radius:8px; background:var(--field); color:var(--blue); }
.waiting-icon svg { width:17px; height:17px; }
.waiting-reply p { margin-top:4px; color:var(--subtle); font-size:13px; line-height:1.55; }
textarea { display:block; width:100%; margin-top:6px; padding:8px 10px; border:1px solid var(--strong-edge); border-radius:7px; font:inherit; resize:vertical; }
.actions { justify-content:flex-end; margin-top:9px; }
.button { min-height:38px; padding:7px 12px; border:1px solid var(--edge); background:var(--surface); color:var(--blue); border-radius:8px; cursor:pointer; font:inherit; font-size:13px; }
.back { display:inline-flex; align-items:center; text-decoration:none; }
.button:disabled { opacity:.58; cursor:default; }
.primary { color:var(--paper); background:var(--ink); border-color:var(--ink); }
.error { color:var(--orange); padding:8px; border-radius:7px; background:var(--field); margin-bottom:5px; }
.product { margin-top:12px; flex-wrap:nowrap; overflow-wrap:anywhere; }
.product strong { display:block; font-size:14px; }
.product-icon { display:grid; place-items:center; flex:none; width:42px; height:42px; border-radius:9px; background:var(--soft); color:var(--blue); }
.product svg { width:19px; }
.shipment-status { display:inline-block; margin-top:4px; padding:1px 6px; border-radius:5px; color:var(--subtle); background:var(--edge); font-size:11px; font-weight:650; }
.shipment-status[data-tone="blue"] { color:var(--blue); background:var(--soft); }
.shipment-status[data-tone="violet"] { color:var(--purple); background:var(--soft); }
.shipment-status[data-tone="green"] { color:var(--green); background:var(--soft); }
.shipment-status[data-tone="orange"] { color:var(--orange); background:var(--soft); }
dl { display:grid; grid-template-columns:minmax(0,1fr); gap:0; margin-top:9px; }
dl div { display:grid; grid-template-columns:max-content minmax(0,1fr); gap:12px; align-items:baseline; padding:6px 0; }
dl div + div { border-top:1px solid var(--edge); }
dd { margin:0; text-align:right; font-size:13px; overflow-wrap:anywhere; }
dd time { color:inherit; white-space:nowrap; font-variant-numeric:tabular-nums; }
.ticket-sidebar .link { display:inline-block; margin-top:8px; font-size:13px; }
.guidance p { color:var(--subtle); font-size:13px; margin-top:6px; }
@container(max-width:690px) { .columns { grid-template-columns:1fr; }.ticket-sidebar{border-left:0;padding-left:0;border-top:1px solid var(--edge);} }
</style>
