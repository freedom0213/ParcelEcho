<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, type BuyerTicket, type Order } from '../../api/client'

interface Turn { role: 'user' | 'assistant'; content: string; tools?: string[]; investigationId?: string; handoffOrder?: string | null }
interface Reply { answer: string; tools: string[]; investigation_id: string; handoff_order: string | null }

const route = useRoute()
const orderNumber = ref(typeof route.query.order === 'string' ? route.query.order : '')
const orders = ref<Order[]>([])
const turns = ref<Turn[]>([])
const draft = ref('')
const busy = ref(false)
const error = ref('')
const orderError = ref('')
const confirming = ref<string>()
const submitting = ref(false)
const tickets = ref<Record<string, BuyerTicket>>({})
const labels: Record<string, string> = {
  list_my_orders: '查看我的订单', query_tracking: '查询物流', investigate_signature: '调查签收争议',
}

async function send() {
  const question = draft.value.trim()
  if (!question || busy.value) return
  busy.value = true
  error.value = ''
  const endpoint = orderNumber.value
    ? '/orders/' + encodeURIComponent(orderNumber.value) + '/messages'
    : '/assistant/messages'
  const history = turns.value.slice(-8).map(({ role, content }) => ({ role, content: content.slice(0, 3000) }))
  turns.value.push({ role: 'user', content: question })
  draft.value = ''
  try {
    const reply = await api<Reply>(endpoint, { message: question, history })
    turns.value.push({ role: 'assistant', content: reply.answer, tools: reply.tools,
      investigationId: reply.investigation_id, handoffOrder: reply.handoff_order })
  } catch (cause) {
    turns.value.pop()
    draft.value = question
    error.value = cause instanceof Error ? cause.message : '发送失败，请重试'
  } finally { busy.value = false }
}

async function submitInvestigation(id: string) {
  if (submitting.value || tickets.value[id]) return
  submitting.value = true
  error.value = ''
  try {
    tickets.value[id] = await api<BuyerTicket>('/investigations/' + encodeURIComponent(id) + '/ticket', {})
    confirming.value = undefined
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '提交核实失败' }
  finally { submitting.value = false }
}

onMounted(async () => {
  const { parcelQuestion, ...navigation } = window.history.state ?? {}
  if (typeof parcelQuestion === 'string') {
    window.history.replaceState(navigation, '')
    draft.value = parcelQuestion
    void send()
  }
  try { orders.value = await api<Order[]>('/orders') }
  catch { orderError.value = '暂时无法载入订单列表。' }
})
</script>

<template>
  <div class="page">
    <h1>回音助手</h1>
    <section class="panel">
      <label for="assistant-order">关联订单</label>
      <select id="assistant-order" v-model="orderNumber" :disabled="busy || submitting" @change="turns = []; error = ''; confirming = undefined">
        <option value="">先不选订单</option>
        <option v-if="orderNumber && !orders.some(o => o.number === orderNumber)" :value="orderNumber">{{ orderNumber }}</option>
        <option v-for="order in orders" :key="order.number" :value="order.number">{{ order.product }} · {{ order.number }}</option>
      </select>
      <p v-if="orderError" role="status">{{ orderError }}</p>
      <p v-if="!turns.length" class="muted">可以问包裹到哪了，或查看最新签收记录。</p>
      <div v-for="(turn, index) in turns" :key="index" class="turn" :class="turn.role">
        <strong>{{ turn.role === 'user' ? '你' : '回音助手' }}</strong>
        <p>{{ turn.content }}</p>
        <small v-if="turn.tools?.length">本次查询：{{ turn.tools.map(name => labels[name] || name).join('、') }}</small>
        <div v-if="turn.tools?.includes('investigate_signature')"><small>调查编号 {{ turn.investigationId }}</small></div>
        <div v-if="turn.handoffOrder && turn.investigationId">
          <RouterLink v-if="tickets[turn.investigationId]"
            :to="{ path: '/buyer/orders/' + turn.handoffOrder, hash: '#verification' }">
            查看工单 #{{ tickets[turn.investigationId].id }} 的核实进度 →
          </RouterLink>
          <template v-else-if="confirming === turn.investigationId">
            <p>确认后，客服会收到这笔订单、你刚才的问题和 AI 查到的证据。</p>
            <button type="button" :disabled="submitting" @click="submitInvestigation(turn.investigationId)">确认提交</button>
            <button type="button" :disabled="submitting" @click="confirming = undefined">取消</button>
          </template>
          <button v-else type="button" :disabled="submitting" @click="confirming = turn.investigationId">提交人工核实</button>
        </div>
      </div>
      <p v-if="busy" role="status">正在查询…</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <form @submit.prevent="send">
        <label for="assistant-question">你的问题</label>
        <textarea id="assistant-question" v-model="draft" maxlength="1200" rows="3" :disabled="busy" placeholder="这个包裹到哪里了？"></textarea>
        <button class="primary" :disabled="busy || !draft.trim()">发送</button>
      </form>
    </section>
  </div>
</template>

<style scoped>
select,textarea { width:100%; font:inherit; padding:10px; margin-top:6px; border:1px solid #b2c3b6; border-radius:8px; color:inherit; background:white; }
.turn { margin:16px 0; padding:12px 15px; background:#eef4eb; border-radius:10px; }
.turn.user { background:#f1f0e7; }
.turn p { white-space:pre-wrap; overflow-wrap:anywhere; margin:4px 0; }
form { margin-bottom:0; gap:8px; }
form button { justify-self:start; }
</style>
