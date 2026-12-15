<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { DropdownMenuContent, DropdownMenuItem, DropdownMenuPortal, DropdownMenuRoot, DropdownMenuTrigger } from 'reka-ui'
import { account, api, type BuyerTicket, type Order, type TrackingView } from '../../api/client'
import { streamConversation } from '../../api/conversationStream'
import type { AssistantActivity, AssistantReply as Reply } from '../../api/assistantBusiness'
import BuyerIcon from './BuyerIcon.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'
import AssistantMarkdown from './AssistantMarkdown.vue'
import AssistantBusinessResult from './AssistantBusinessResult.vue'
import AssistantOrderNotice from './AssistantOrderNotice.vue'
import TicketCreateDialog from './TicketCreateDialog.vue'
import { shipmentTone } from './shipmentStatus'

interface Turn {
  role: 'user' | 'assistant'
  content: string
  reply?: Reply
}
interface Conversation {
  id: number
  order: string
  turns: Turn[]
  draft: string
  title: string
  revision: number
  loadedRevision: number
  updatedAt: string
}
interface SavedConversation { id: number; order_number: string | null; title: string; revision: number; updated_at: string }
interface SavedDetail extends SavedConversation { exchanges: { question: string; reply: Reply }[]; ticket_ids: Record<string, number> }
type TicketLink = Pick<BuyerTicket, 'id' | 'order_number'>
const conversationsEndpoint = '/assistant/conversations'

const toolLabels: Record<string, string> = {
  list_my_orders: '查询订单',
  query_tracking: '获取物流记录',
  investigate_signature: '核对签收争议',
  search_logistics_faq: '查询物流服务知识',
}
const suggestions = [
  { title: '查询我的订单', text: '帮我查看名下的订单', icon: 'box', tone: 'blue' },
  { title: '查看物流进度', text: '帮我查一下包裹运到哪里了', icon: 'truck', tone: 'green' },
  { title: '核对签收记录', text: '物流显示已签收或驿站代收，但我没收到，能帮我核实吗？', icon: 'alert', tone: 'orange' },
  { title: '了解人工核实', text: '包裹找不到时，我可以怎么申请人工核实？', icon: 'ticket', tone: 'violet' },
]

const route = useRoute()
const initialOrder = typeof route.query.order === 'string' ? route.query.order : ''
const conversations = ref<Conversation[]>([emptyConversation(-1, initialOrder)])
const activeId = ref(-1)
let nextId = -2
const active = computed(() => conversations.value.find(item => item.id === activeId.value)!)
const orders = ref<Order[]>([])
const listener = ref<HTMLDivElement>()
const textarea = ref<HTMLTextAreaElement>()
const historyMenu = ref<HTMLDetailsElement>()
function closeHistory(restore = false) {
  if (!historyMenu.value?.open) return
  historyMenu.value.open = false
  if (restore) historyMenu.value.querySelector('summary')?.focus()
}
const sessionDialog = ref<HTMLDialogElement>()
const sessionAction = ref<{ id: number; kind: 'rename' | 'delete' }>()
const sessionTitle = ref('')
const sessionActionError = ref('')
const savingSession = ref(false)
const panelOpen = ref(Boolean(initialOrder))
const busy = ref(false)
const confirming = ref('')
const ticketDraft = computed(() => active.value.turns.find(turn => turn.reply?.investigation_id === confirming.value)?.reply)
const error = ref('')
const orderError = ref('')
const historyError = ref('')
const historyLoading = ref(false)
const ordersLoading = ref(true)
const tickets = ref<Record<string, TicketLink>>({})
const tracking = ref<TrackingView>()
const contextError = ref('')
const contextLoading = ref(false)
const refreshContext = ref(0)
const streamingText = ref('')
const liveActivity = ref<AssistantActivity[]>([])
const followsLatest = ref(true)
const historyKey = 'parcel-echo-assistant:' + (account.value?.username ?? '') + ':' + initialOrder
let historyTimer: number | undefined
let refreshingHistory = false
let mounted = true

const latestReply = computed(() => [...active.value.turns].reverse().find(turn => turn.reply)?.reply)
const legacyActivity = computed(() => [...new Set((latestReply.value?.tools ?? []).flatMap(tool =>
  toolLabels[tool] ? [toolLabels[tool]] : [],
))])
const linkedNumber = computed(() => {
  const reply = latestReply.value
  const actual = reply?.query_context?.queried_orders ?? []
  return reply?.handoff_order || (actual.length === 1 ? actual[0].number : '') || (!reply ? active.value.order : '')
})
const activity = computed(() => busy.value ? liveActivity.value : (latestReply.value?.activity ?? []))
const hasBusiness = computed(() => Boolean(latestReply.value?.parcels?.length || latestReply.value?.signatures?.length
  || latestReply.value?.orders?.length || linkedNumber.value || legacyActivity.value.length))
const latestTicket = computed(() => {
  const id = latestReply.value?.investigation_id
  return id ? tickets.value[id] : undefined
})
const ownedOrder = computed(() => orders.value.find(order => order.number === active.value.order))
const locked = computed(() => busy.value || !!confirming.value || historyLoading.value || savingSession.value)
const historyDay = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' })
const historyClock = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
const historyDate = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', month: 'numeric', day: 'numeric' })
const historyTimestamp = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: 'long', day: 'numeric',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
const historyGroups = computed(() => {
  const today = historyDay.format(Date.now())
  const recent = historyDay.format(Date.now() - 6 * 86_400_000)
  const groups = [
    { label: '未发送', items: [] as Conversation[] },
    { label: '今天', items: [] as Conversation[] },
    { label: '最近七天', items: [] as Conversation[] },
    { label: '更早', items: [] as Conversation[] },
  ]
  for (const item of [...conversations.value].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt) || b.id - a.id)) {
    const date = new Date(item.updatedAt).getTime()
    const day = Number.isFinite(date) ? historyDay.format(date) : ''
    groups[item.id < 0 ? 0 : day === today ? 1 : day >= recent ? 2 : 3].items.push(item)
  }
  return groups.filter(group => group.items.length)
})

function sessionTime(value: string, full = false) {
  const time = new Date(value).getTime()
  if (!Number.isFinite(time)) return ''
  if (full) return historyTimestamp.format(time)
  return historyDay.format(time) === historyDay.format(Date.now()) ? historyClock.format(time) : historyDate.format(time)
}

function emptyConversation(id: number, order: string): Conversation {
  return { id, order, turns: [], draft: '', title: '', revision: 0, loadedRevision: id < 0 ? 0 : -1, updatedAt: '' }
}

function title(item: Conversation) {
  return item.title || item.turns.find(turn => turn.role === 'user')?.content
    || orders.value.find(order => order.number === item.order)?.product
    || '新会话'
}

async function pickConversation(id: number) {
  if (locked.value) return
  activeId.value = id
  followsLatest.value = true
  liveActivity.value = []
  error.value = ''
  confirming.value = ''
  if (id > 0) {
    window.sessionStorage.setItem(historyKey, String(id))
    const conversation = active.value
    if (conversation.loadedRevision !== conversation.revision) {
      historyLoading.value = true
      try { await loadConversation(conversation) }
      catch { error.value = '暂时无法读取会话记录，请重新打开这条会话。' }
      finally { historyLoading.value = false }
    }
  } else window.sessionStorage.removeItem(historyKey)
  panelOpen.value = hasBusiness.value
  void nextTick(jumpToLatest)
}

function newConversation(order = '') {
  if (locked.value) return
  const id = nextId--
  conversations.value.unshift(emptyConversation(id, order))
  void pickConversation(id)
}

async function changeOrder(event: Event) {
  const select = event.target as HTMLSelectElement
  const conversation = active.value
  const order = select.value
  if (order === conversation.order) return
  error.value = ''
  if (conversation.id > 0) {
    savingSession.value = true
    try {
      const saved = await api<SavedConversation>(
        conversationsEndpoint + '/' + conversation.id, { order_number: order || null }, 'PATCH',
      )
      conversation.order = saved.order_number ?? ''
      conversation.updatedAt = saved.updated_at
    } catch (cause) {
      select.value = conversation.order
      error.value = cause instanceof Error ? cause.message : '暂时无法修改关联订单'
    } finally { savingSession.value = false }
  } else {
    conversation.order = order
    panelOpen.value = Boolean(order)
  }
}

function openSessionAction(item: Conversation, kind: 'rename' | 'delete') {
  sessionAction.value = { id: item.id, kind }
  sessionTitle.value = title(item).slice(0, 60)
  sessionActionError.value = ''
  void nextTick(() => { if (!sessionDialog.value?.open) sessionDialog.value?.showModal() })
}

function removeSession(id: number) {
  if (activeId.value === id) newConversation()
  conversations.value = conversations.value.filter(item => item.id !== id)
}

async function applySessionAction() {
  const action = sessionAction.value
  const item = conversations.value.find(conversation => conversation.id === action?.id)
  if (!action || !item || locked.value) return
  savingSession.value = true
  sessionActionError.value = ''
  try {
    if (action.kind === 'delete') {
      await api(conversationsEndpoint + '/' + item.id, undefined, 'DELETE')
    } else {
      const saved = await api<SavedConversation>(
        conversationsEndpoint + '/' + item.id, { title: sessionTitle.value.trim() }, 'PATCH',
      )
      item.title = saved.title
      item.updatedAt = saved.updated_at
    }
  } catch (cause) {
    sessionActionError.value = cause instanceof Error ? cause.message : '操作失败，请重试'
    return
  } finally { savingSession.value = false }
  if (action.kind === 'delete') removeSession(item.id)
  sessionDialog.value?.close()
}

async function loadConversation(conversation: Conversation) {
  const detail = await api<SavedDetail>(conversationsEndpoint + '/' + conversation.id)
  if (!mounted) return
  if (conversation.loadedRevision !== detail.revision) {
    conversation.turns = detail.exchanges.flatMap(exchange => [
      { role: 'user', content: exchange.question },
      { role: 'assistant', content: exchange.reply.answer, reply: exchange.reply },
    ])
    conversation.loadedRevision = detail.revision
  }
  conversation.title = detail.title
  conversation.revision = detail.revision
  conversation.order = detail.order_number ?? ''
  conversation.updatedAt = detail.updated_at
  for (const { reply } of detail.exchanges) {
    const id = detail.ticket_ids[reply.investigation_id]
    if (id && reply.handoff_order) tickets.value[reply.investigation_id] = { id, order_number: reply.handoff_order }
  }
}

async function syncHistory(restore = false) {
  if (!mounted || refreshingHistory || locked.value || document.hidden) return
  refreshingHistory = true
  const knownIds = new Set(conversations.value.filter(item => item.id > 0).map(item => item.id))
  const summaryRequest = api<SavedConversation[]>(conversationsEndpoint)
  try {
    const saved = await summaryRequest
    if (!mounted || locked.value) return
    for (const item of saved) {
      const local = conversations.value.find(conversation => conversation.id === item.id)
      if (local && item.revision >= local.revision) {
        local.title = item.title
        local.revision = item.revision
        local.order = item.order_number ?? ''
        local.updatedAt = item.updated_at || ''
      } else if (!local) {
        conversations.value.push({ ...emptyConversation(item.id, item.order_number ?? ''), title: item.title,
          revision: item.revision, updatedAt: item.updated_at || '' })
      }
    }
    const savedIds = new Set(saved.map(item => item.id))
    for (const id of knownIds) {
      if (!savedIds.has(id)) removeSession(id)
    }
    const current = active.value
    if (restore) {
      const last = Number(window.sessionStorage.getItem(historyKey))
      const previous = saved.find(item => item.id === last)
        ?? saved.find(item => (item.order_number ?? '') === initialOrder)
      if (previous && current.id < 0 && !current.draft && !current.turns.length) {
        await pickConversation(previous.id)
        if (activeId.value === previous.id) conversations.value = conversations.value.filter(item => item.id !== current.id)
      }
    } else if (current.id > 0 && (current.loadedRevision !== current.revision ||
      current.turns.some(turn => turn.reply?.handoff_order && !tickets.value[turn.reply.investigation_id]))) {
      historyLoading.value = true
      try { await loadConversation(current) }
      finally { historyLoading.value = false }
    }
    historyError.value = ''
  } catch { if (mounted) historyError.value = '暂时无法同步会话历史。' }
  finally { refreshingHistory = false }
}

function refreshOnFocus() { void syncHistory() }

function useSuggestion(text: string) {
  active.value.draft = text
  textarea.value?.focus()
}

function jumpToLatest() {
  followsLatest.value = true
  if (listener.value) listener.value.scrollTop = listener.value.scrollHeight
}

function updateScrollPosition() {
  const chat = listener.value
  if (chat) followsLatest.value = chat.scrollHeight - chat.scrollTop - chat.clientHeight < 48
}
async function loadOrders() {
  ordersLoading.value = true
  orderError.value = ''
  try { orders.value = await api<Order[]>('/orders') }
  catch { orderError.value = '暂时无法载入订单列表。' }
  finally { ordersLoading.value = false }
}

watch([linkedNumber, refreshContext], ([number], _previous, onCleanup) => {
  tracking.value = undefined
  contextError.value = ''
  contextLoading.value = Boolean(number)
  if (!number) return
  let current = true
  onCleanup(() => { current = false })
  void api<TrackingView>('/orders/' + encodeURIComponent(number) + '/tracking').then(result => {
    if (current) tracking.value = result
  }).catch(() => {
    if (current) contextError.value = '暂时无法读取这笔订单的物流。'
  }).finally(() => {
    if (current) contextLoading.value = false
  })
}, { immediate: true })

watch([() => active.value.turns.length, streamingText], async () => {
  await nextTick()
  if (followsLatest.value) jumpToLatest()
})

async function send() {
  const conversation = active.value
  const question = conversation.draft.trim()
  if (!question || locked.value || conversation.loadedRevision !== conversation.revision) return
  busy.value = true
  followsLatest.value = true
  liveActivity.value = []
  error.value = ''
  conversation.turns.push({ role: 'user', content: question })
  conversation.draft = ''
  streamingText.value = ''
  try {
    if (conversation.id < 0) {
      const saved = await api<SavedConversation>(conversationsEndpoint, { order_number: conversation.order || null })
      conversation.id = saved.id
      activeId.value = saved.id
      conversation.updatedAt = saved.updated_at || ''
      window.sessionStorage.setItem(historyKey, String(saved.id))
    }
    const { reply, revision, title: savedTitle } = await streamConversation<Reply>(conversation.id, question, conversation.revision, text => {
      streamingText.value = text === null ? '' : streamingText.value + text
    }, entry => {
      const index = liveActivity.value.findIndex(item => item.id === entry.id)
      if (index >= 0) liveActivity.value[index] = entry
      else {
        if (!liveActivity.value.length && entry.status === 'running') panelOpen.value = true
        liveActivity.value.push(entry)
      }
    })
    conversation.turns.push({ role: 'assistant', content: reply.answer, reply })
    if (savedTitle) conversation.title = savedTitle
    conversation.revision = revision
    conversation.loadedRevision = revision
    conversation.updatedAt = new Date().toISOString()
    panelOpen.value = hasBusiness.value
    if (linkedNumber.value) refreshContext.value++
  } catch (cause) {
    conversation.turns.pop()
    conversation.draft = question
    error.value = cause instanceof Error ? cause.message : '发送失败，请重试'
    if (conversation.id > 0) {
      const lastRevision = conversation.revision
      try {
        await loadConversation(conversation)
        if (conversation.revision > lastRevision && conversation.turns[conversation.turns.length - 2]?.content === question) {
          conversation.draft = ''
        }
      } catch { /* The draft is still available for retry. */ }
    }
  } finally {
    busy.value = false
    streamingText.value = ''
  }
}

function composerKey(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault()
    void send()
  }
}

function recordCreated(ticket: BuyerTicket) {
  tickets.value[confirming.value] = ticket
  panelOpen.value = true
}

function ticketLink(ticket: TicketLink) {
  return { path: '/buyer/tickets/' + ticket.id, query: { order: ticket.order_number } }
}

onMounted(() => {
  const { parcelQuestion, ...navigation } = window.history.state ?? {}
  if (typeof parcelQuestion === 'string') {
    window.history.replaceState(navigation, '')
    active.value.draft = parcelQuestion.slice(0, 1200)
    void send().then(() => syncHistory())
  } else {
    void syncHistory(true)
  }
  void loadOrders()
  historyTimer = window.setInterval(refreshOnFocus, 5000)
  window.addEventListener('focus', refreshOnFocus)
  document.addEventListener('visibilitychange', refreshOnFocus)
})

onUnmounted(() => {
  mounted = false
  window.clearInterval(historyTimer)
  window.removeEventListener('focus', refreshOnFocus)
  document.removeEventListener('visibilitychange', refreshOnFocus)
})
</script>

<template>
  <BuyerWorkspace title="AI 客服" description="查询订单和物流进度，遇到签收争议也可以请回音助手核实。" eyebrow="物流咨询">
    <template #actions>
      <details ref="historyMenu" class="history-launch" @keydown.esc.stop="closeHistory(true)"><summary class="buyer-button"><BuyerIcon name="clock" /> 历史会话</summary>      <div class="sessions" aria-label="历史会话">
      <h2>会话历史</h2>
      <nav aria-label="切换会话">
        <section v-for="group in historyGroups" :key="group.label" class="session-group">
          <h3>{{ group.label }}</h3>
          <div v-for="item in group.items" :key="item.id" class="session-row" :class="{ 'has-actions': item.id > 0 }">
            <button type="button" class="session-select" :class="{ chosen: activeId === item.id }"
              :aria-pressed="activeId === item.id" :title="title(item)" :disabled="locked" @click="pickConversation(item.id); closeHistory()">
              <BuyerIcon name="spark" /><span><b>{{ title(item) }}</b><small v-if="item.order">{{ item.order }}</small></span>
            </button>
            <div v-if="item.id > 0" class="session-tools">
              <time v-if="sessionTime(item.updatedAt)" class="session-time" :datetime="item.updatedAt"
                :title="'更新于 ' + sessionTime(item.updatedAt, true)">{{ sessionTime(item.updatedAt) }}</time>
              <DropdownMenuRoot :modal="false">
                <DropdownMenuTrigger type="button" class="session-trigger" :disabled="locked"
                  :aria-label="'管理会话：' + title(item)" @click.stop>⋯</DropdownMenuTrigger>
                <DropdownMenuPortal>
                  <DropdownMenuContent class="parcel-assistant-session-popover" align="end" :side-offset="5" :collision-padding="8"
                    @close-auto-focus="sessionAction && $event.preventDefault()">
                    <DropdownMenuItem class="session-menu-item" @select="openSessionAction(item, 'rename')">重命名</DropdownMenuItem>
                    <DropdownMenuItem class="session-menu-item delete-item" @select="openSessionAction(item, 'delete')">删除会话</DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenuPortal>
              </DropdownMenuRoot>
            </div>
          </div>
        </section>
      </nav>
      <p v-if="historyError" class="history-error" role="status">{{ historyError }} <button type="button" @click="syncHistory()">重试</button></p>
      </div></details>
      <button type="button" class="buyer-button primary" :disabled="locked" @click="closeHistory(); newConversation()">＋ 新建会话</button>
    </template>
    <div class="assistant-workspace" :class="{ 'with-context': panelOpen }">


    <section class="conversation" :class="{ 'new-conversation': !active.turns.length && !historyLoading }" aria-labelledby="assistant-title">
      <header class="chat-header">
        <div><h2 id="assistant-title">回音助手</h2><p>{{ active.order ? '会话关联 · ' + (ownedOrder?.product ?? active.order) : '订单与物流客服' }}</p></div>
        <button type="button" class="subtle-button" :aria-expanded="panelOpen" aria-controls="assistant-context" @click="panelOpen = !panelOpen">
          <BuyerIcon name="layers" /> {{ panelOpen ? '收起详情' : '服务详情' }}
        </button>
      </header>

      <div ref="listener" class="chat-scroll" @scroll.passive="updateScrollPosition">
        <p v-if="historyLoading && !active.turns.length" class="history-loading" role="status">正在读取会话…</p>
        <div v-else-if="!active.turns.length" class="welcome">
          <span class="welcome-symbol"><BuyerIcon name="spark" /></span>
          <h2>今天要查哪件包裹？</h2>
          <p>我可以帮你查订单、追踪包裹，也可以核对签收争议。</p>
          <div class="suggestions">
            <button v-for="item in suggestions" :key="item.title" type="button" @click="useSuggestion(item.text)">
              <span class="suggestion-icon" :class="item.tone"><BuyerIcon :name="item.icon" /></span>
              <span>{{ item.title }}</span><BuyerIcon name="arrow" class="suggestion-arrow" />
            </button>
          </div>
        </div>

        <div v-else class="chat-turns" aria-live="polite">
          <article v-for="(turn, index) in active.turns" :key="index" class="chat-turn" :class="turn.role">
            <span v-if="turn.role === 'assistant'" class="reply-icon"><BuyerIcon name="spark" /></span>
            <div>
              <strong v-if="turn.role === 'assistant'">回音助手</strong>
              <AssistantOrderNotice v-if="turn.reply" :reply="turn.reply" />
              <AssistantMarkdown v-if="turn.role === 'assistant'" :text="turn.content" />
              <p v-else class="message-text">{{ turn.content }}</p>
              <AssistantBusinessResult v-if="turn.reply" :reply="turn.reply" />
              <p v-if="turn.reply?.sources?.length" class="sources">
                参考：{{ [...new Set(turn.reply.sources.map(source => source.title))].join('、') }}
              </p>
              <div v-if="turn.reply?.handoff_order" class="handoff-card">
                <div class="handoff-title"><BuyerIcon name="ticket" /><strong>人工核实工单</strong></div>
                <template v-if="tickets[turn.reply.investigation_id]">
                  <p>工单 #{{ tickets[turn.reply.investigation_id].id }} 已提交。客服会在工单里更新处理进度。</p>
                  <RouterLink class="handoff-link" :to="ticketLink(tickets[turn.reply.investigation_id])">查看工单进度 <BuyerIcon name="arrow" /></RouterLink>
                </template>
                <template v-else>
                  <p class="handoff-status">待确认 · {{ turn.reply.handoff_preview?.issue_type || '签收核实' }}</p>
                  <p>{{ turn.reply.handoff_preview?.order.product }} {{ turn.reply.handoff_order }}<template v-if="turn.reply.handoff_preview"> · {{ turn.reply.handoff_preview.tracking_number }}</template></p>
                  <p v-if="turn.reply.handoff_preview" class="quoted-issue">{{ turn.reply.handoff_preview.summary }}</p>
                  <p v-else>可以提交给人工客服进一步核实这笔订单。</p>
                  <button type="button" class="subtle-button" :disabled="locked" @click="confirming = turn.reply.investigation_id">提交人工核实</button>
                </template>
              </div>
            </div>
          </article>
          <article v-if="busy && streamingText" class="chat-turn assistant">
            <span class="reply-icon"><BuyerIcon name="spark" /></span>
            <div><strong>回音助手</strong><AssistantMarkdown :text="streamingText" /></div>
          </article>
          <p v-else-if="busy" class="waiting" role="status"><span></span> 正在查询与整理答复…</p>
        </div>
      </div>

      <form class="composer" @submit.prevent="send">
        <button v-if="!followsLatest && active.turns.length" type="button" class="subtle-button jump-latest" @click="jumpToLatest">
          <BuyerIcon name="down" /> 查看最新消息
        </button>
        <p v-if="error" class="chat-error" role="alert">{{ error }}</p>
        <div class="compose-box">
          <textarea ref="textarea" v-model="active.draft" maxlength="1200" rows="2" aria-label="你的问题"
            placeholder="输入订单或物流问题…" :disabled="busy" @keydown="composerKey"></textarea>
          <div class="compose-actions">
            <label><BuyerIcon name="box" /><select :value="active.order" aria-label="关联订单"
              :disabled="locked || ordersLoading" @change="changeOrder">
              <option value="">选择关联订单（可选）</option>
              <option v-if="active.order && !ownedOrder" :value="active.order">{{ active.order }}</option>
              <option v-for="order in orders" :key="order.number" :value="order.number">{{ order.product }} · {{ order.number }}</option>
            </select></label>
            <button type="submit" class="send-button" aria-label="发送问题"
              :disabled="locked || active.loadedRevision !== active.revision || !active.draft.trim()"><BuyerIcon name="send" /></button>
          </div>
        </div>
        <div v-if="orderError" class="order-error" role="status">{{ orderError }} <button type="button" @click="loadOrders">重试</button></div>
      </form>
    </section>

    <aside id="assistant-context" v-if="panelOpen" class="context" aria-label="服务详情">
      <h2>服务详情</h2>
      <AssistantBusinessResult v-if="latestReply && !busy" :reply="latestReply" compact />
      <section v-if="linkedNumber && (!latestReply?.parcels?.some(parcel => parcel.number === linkedNumber))" class="context-card">
        <h3><BuyerIcon name="box" /> {{ latestReply?.handoff_order ? '核实工单关联包裹' : latestReply ? '本轮查询包裹' : '会话关联包裹' }}</h3>
        <p v-if="contextLoading" role="status">正在读取物流资料…</p>
        <p v-else-if="contextError" role="status">{{ contextError }} <button type="button" @click="refreshContext++">重试</button></p>
        <template v-else-if="tracking">
          <strong>{{ tracking.order.product }}</strong>
          <small>{{ tracking.order.number }} · {{ tracking.order.tracking_number }}</small>
          <span class="shipment-badge" :class="shipmentTone(tracking.order.status)">{{ tracking.order.status }}</span>
          <p v-if="tracking.events[0]">最近扫描 · {{ tracking.events[0].location }}</p>
          <small v-if="tracking.events[0]">{{ tracking.events[0].occurred_at.slice(0,16).replace('T',' ') }}</small>
          <RouterLink :to="{ path: '/buyer/tracking', query: { order: tracking.order.number } }">查看物流 <BuyerIcon name="arrow" /></RouterLink>
        </template>
      </section>
      <section v-if="activity.length" class="context-card">
        <details open class="activity-group"><summary><BuyerIcon name="layers" /> 本轮执行记录</summary>
          <ul><li v-for="step in activity" :key="step.id">
          <BuyerIcon :name="step.status === 'failed' ? 'alert' : step.status === 'done' ? 'check' : 'layers'" />
          <span>{{ step.label }}</span>
          <small>{{ step.status === 'running' ? '进行中' : step.status === 'failed' ? '失败' : '已完成' }}</small>
          </li></ul>
        </details>
      </section>
      <section v-else-if="!busy && legacyActivity.length" class="context-card">
        <h3><BuyerIcon name="layers" /> 本轮调用</h3>
        <ul><li v-for="label in legacyActivity" :key="label"> {{ label }}</li></ul>
      </section>
      <section v-if="latestTicket" class="context-card">
        <h3><BuyerIcon name="ticket" /> 工单 #{{ latestTicket.id }}</h3>
        <RouterLink :to="ticketLink(latestTicket)">查看工单进度 <BuyerIcon name="arrow" /></RouterLink>
      </section>
      <p v-if="!hasBusiness && !activity.length" class="context-empty">查询订单或物流后，这里会显示本轮的业务资料。</p>
    </aside>
    <dialog ref="sessionDialog" class="history-dialog" aria-labelledby="history-dialog-title"
      @cancel="savingSession && $event.preventDefault()" @close="sessionAction = undefined">
      <form v-if="sessionAction" @submit.prevent="applySessionAction">
        <h2 id="history-dialog-title">{{ sessionAction.kind === 'rename' ? '重命名会话' : '删除这条会话？' }}</h2>
        <label v-if="sessionAction.kind === 'rename'">
          会话名称<input v-model="sessionTitle" maxlength="60" required autofocus>
        </label>
        <p v-else>删除后，这条会话将从历史列表移除。已提交的工单可继续在服务工单页查看。</p>
        <p v-if="sessionActionError" class="chat-error" role="alert">{{ sessionActionError }}</p>
        <div class="handoff-actions">
          <button type="button" class="subtle-button" :disabled="savingSession" @click="sessionDialog?.close()">取消</button>
          <button type="submit" class="confirm-button" :disabled="savingSession || (sessionAction.kind === 'rename' && !sessionTitle.trim())">
            {{ sessionAction.kind === 'rename' ? '保存名称' : '删除会话' }}
          </button>
        </div>
      </form>
    </dialog>
    </div>
  </BuyerWorkspace>
  <TicketCreateDialog v-if="ticketDraft?.handoff_order" :investigation-id="ticketDraft.investigation_id"
    :order-number="ticketDraft.handoff_order" :initial-description="ticketDraft.handoff_preview?.summary"
    @close="confirming = ''" @created="recordCreated" />
</template>

<style scoped>
.assistant-workspace { --sub:var(--subtle); --assistant-height:clamp(420px,calc(100dvh - 250px),760px); display:grid; grid-template-columns:minmax(0,1fr); gap:22px; align-items:start; border-top:1px solid var(--strong-edge); }
.with-context { grid-template-columns:minmax(0,1fr) minmax(220px,28%); }
.sessions,.conversation,.context { min-width:0; }
.history-launch {position:relative; z-index:6;}.history-launch summary {list-style:none;cursor:pointer;}.history-launch summary::-webkit-details-marker {display:none;}
.history-launch .sessions {position:absolute;right:0;top:calc(100% + 7px);width:min(315px,calc(100vw - 32px));max-height:min(52vh,390px);border:1px solid var(--edge);border-radius:12px;background:var(--surface);box-shadow:0 12px 36px #0002;}
@media(max-width:690px){.history-launch .sessions{right:auto;left:0}}
.context {border-left:1px solid var(--edge);}
.context { padding:14px; min-height:0; max-height:var(--assistant-height); }
.sessions h2,.context h2 { margin:9px 0; font-size:13px; color:var(--sub); }
.context { overflow-y:auto; overscroll-behavior:contain; }
.sessions { display:flex; flex-direction:column; min-height:0; max-height:var(--assistant-height); padding:12px; background:var(--surface); }
.sessions nav { min-height:0; overflow:hidden auto; overscroll-behavior:contain; }
.session-group { display:grid; grid-template-columns:minmax(0,1fr); gap:4px; padding:2px 0 8px; }
.session-group h3 { margin:4px 6px 2px; color:var(--subtle); font-size:11px; font-weight:600; }
.session-row { --session-tools-width:44px; position:relative; }
.session-tools { position:absolute; inset-inline-end:5px; top:50%; transform:translateY(-50%); display:grid; grid-template-areas:"tools"; justify-items:end; align-items:center; width:var(--session-tools-width); pointer-events:none; }
.session-time,.session-trigger { grid-area:tools; }
.session-time { color:var(--subtle); font-size:10px; line-height:1; white-space:nowrap; font-variant-numeric:tabular-nums; }
.session-trigger { display:grid; place-items:center; width:28px; height:28px; padding:0; border:0; border-radius:6px; color:var(--subtle); background:transparent; font-size:17px; line-height:1; opacity:0; }
.session-row:hover .session-trigger,.session-row:focus-within .session-trigger,.session-trigger[data-state='open'] { opacity:1; pointer-events:auto; }
.session-row:hover .session-time,.session-row:focus-within .session-time,.session-tools:has(.session-trigger[data-state='open']) .session-time { opacity:0; }
.session-trigger:hover,.session-trigger[data-state='open'] { background:var(--field); }
/* Reka renders this menu in a portal outside the scoped assistant layout. */
:global(.parcel-assistant-session-popover) { z-index:40; min-width:112px; padding:4px; border:1px solid var(--portal-edge,#e5e8ed); border-radius:9px; background:var(--portal-surface,#fff); color:var(--portal-ink,#15171d); box-shadow:0 7px 20px #22385626; font-size:12px; outline:none; }
:global(.parcel-assistant-session-popover .session-menu-item) { padding:6px 8px; border-radius:5px; cursor:pointer; outline:none; }
:global(.parcel-assistant-session-popover .session-menu-item[data-highlighted]) { background:var(--portal-field,#eff1f4); }
:global(.parcel-assistant-session-popover .session-menu-item.delete-item) { color:#a33442; }
@media (hover:none),(pointer:coarse) {
  .session-row { --session-tools-width:70px; }
  .session-tools { display:flex; justify-content:flex-end; gap:3px; }
  .session-tools .session-time { opacity:1; }
  .session-trigger { opacity:1; pointer-events:auto; flex:none; }
}
.new-session,.session-select { display:flex; width:100%; align-items:center; gap:6px; padding:7px 8px; text-align:left; border-radius:8px; color:var(--sub); background:var(--surface); border:1px solid transparent; font-size:12px; }
.session-row.has-actions .session-select { padding-inline-end:calc(var(--session-tools-width) + 7px); }
.new-session { border-color:var(--blue); background:var(--blue); color:white; font-weight:750; min-height:37px; flex:none; }
.new-session:hover:not(:disabled) { background:#203fbe; }
.session-select.chosen,.session-row:hover .session-select { border-color:var(--edge); background:var(--field); color:var(--blue); }
.session-select { min-width:0; max-width:100%; }
.sessions nav span { display:grid; flex:1 1 0; min-width:0; }
.sessions nav b { overflow:hidden; white-space:nowrap; text-overflow:ellipsis; font-weight:600; }
.sessions nav small { color:var(--subtle); font-size:10px; }
.sessions nav svg { width:14px; flex:none; }
.history-loading,.history-error { padding:0 12px; color:var(--sub); font-size:12px; }
.history-error button { padding:2px 4px; font-size:inherit; }
.conversation { display:grid; grid-template-rows:auto minmax(0,1fr) auto; height:var(--assistant-height); min-height:0; }
.conversation.new-conversation { grid-template-rows:auto minmax(0,1fr) auto; }
.new-conversation .chat-scroll { display:flex; }
.new-conversation .welcome { margin:auto; }
.chat-header { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:12px 16px; border-bottom:1px solid var(--line); }
.chat-header h2 { margin:0; font-size:19px; }
.chat-header p { margin:2px 0 0; color:var(--sub); font-size:12px; overflow-wrap:anywhere; }
.subtle-button,.handoff-link { display:inline-flex; align-items:center; gap:6px; padding:5px 8px; border:1px solid var(--edge); border-radius:8px; color:var(--blue); background:var(--surface); text-decoration:none; font-size:12px; white-space:nowrap; }
.subtle-button svg,.handoff-link svg,.context-card a svg { width:14px; }
.subtle-button:hover,.handoff-link:hover { border-color:var(--strong-edge); }
.chat-scroll { overflow:auto; overscroll-behavior:contain; }
.welcome { width:min(100%,570px); margin:auto; padding:clamp(18px,6vh,55px) 16px 18px; text-align:center; }
.welcome-symbol,.reply-icon { display:grid; place-items:center; width:44px; height:44px; margin:0 auto 10px; border-radius:13px; color:var(--purple); background:var(--field); }
.welcome-symbol svg { width:25px; }
.welcome h2 { font-size:clamp(19px,2.8vw,28px); line-height:1.25; }
.welcome p { margin:7px 0 16px; color:var(--sub); font-size:13px; }
.suggestions { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }
.suggestions button { display:flex; align-items:center; gap:6px; min-width:0; border:1px solid var(--line); border-radius:9px; color:var(--ink); padding:7px; text-align:left; font-size:12px; font-weight:650; }
.suggestions button:hover { border-color:var(--strong-edge); background:var(--soft); }
.suggestion-icon { display:grid; place-items:center; width:28px; height:28px; flex:none; border-radius:7px; }
.suggestion-icon svg { width:16px; }
.blue { color:var(--blue); background:var(--soft); }.green { color:var(--green); background:var(--soft); }
.violet { color:var(--purple); background:var(--soft); }.orange { color:var(--orange); background:var(--soft); }
.suggestion-arrow { width:13px; flex:none; margin-left:auto; color:var(--subtle); }
.chat-turns { display:grid; gap:15px; width:min(100%,760px); margin:auto; padding:18px clamp(12px,2vw,22px); }
.chat-turn { display:flex; align-items:flex-start; gap:9px; font-size:14px; min-width:0; }
.chat-turn > div { min-width:0; }
.chat-turn.user { justify-content:flex-end; }
.chat-turn.user > div { max-width:84%; padding:7px 12px; border-radius:12px 12px 3px 12px; background:var(--field); }
.reply-icon { width:28px; height:28px; margin:1px 0 0; flex:none; border-radius:8px; }
.reply-icon svg { width:17px; }
.message-text { margin:3px 0; white-space:pre-wrap; overflow-wrap:anywhere; }
.sources { margin:8px 0 0; color:var(--sub); font-size:12px; }
.handoff-card { margin-top:9px; padding:10px; border:1px solid var(--edge); border-radius:10px; background:var(--soft); }
.handoff-title,.handoff-actions { display:flex; align-items:center; gap:6px; }
.handoff-title svg { width:16px; color:var(--purple); }
.handoff-card p { margin:5px 0 8px; color:var(--subtle); font-size:12px; }
.quoted-issue { padding:5px 8px; border-inline-start:2px solid var(--purple); overflow-wrap:anywhere; }
.handoff-card .handoff-status { font-weight:700; color:var(--purple); }
.history-dialog { width:min(calc(100vw - 24px),360px); padding:15px; border:1px solid var(--line); border-radius:12px; color:var(--ink); background:var(--surface); }
.history-dialog::backdrop { background:#16254263; }
.history-dialog form { margin:0; gap:12px; }
.history-dialog h2 { font-size:17px; }
.history-dialog p { margin:0; font-size:13px; }
.activity-group summary { display:flex; align-items:center; gap:5px; cursor:pointer; font-weight:700; font-size:13px; }
.activity-group summary svg { width:15px; color:var(--blue); }
.activity-group summary::after { margin-left:auto; content:'+'; }
.activity-group[open] summary::after { content:'−'; }
.activity-group ul { margin-top:7px; }
.confirm-button,.send-button { border:1px solid var(--ink); border-radius:8px; color:var(--paper); background:var(--ink); }
.confirm-button { padding:5px 8px; font-size:12px; }
.waiting { margin:0; color:var(--sub); font-size:13px; }
.waiting span { display:inline-block; width:7px; height:7px; border-radius:50%; background:var(--blue); }
.composer { display:grid; gap:5px; width:min(100%,760px); margin:0 auto; padding:9px 14px 13px; }
.compose-box { border:1px solid var(--edge); border-radius:16px; background:var(--surface); box-shadow:0 4px 16px #1835670d; }
.compose-box:focus-within { border-color:var(--strong-edge); }
.compose-box textarea { display:block; width:100%; min-height:44px; max-height:138px; field-sizing:content; overflow:auto; resize:none; padding:10px 12px 3px; border:0; border-radius:16px; outline:0; color:var(--ink); background:var(--surface); font:inherit; font-size:14px; }
.jump-latest { justify-self:end; }
.compose-box textarea::placeholder { color:var(--sub); }
.compose-actions { display:flex; align-items:center; justify-content:space-between; gap:7px; padding:4px 7px 7px; }
.compose-actions label { display:flex; min-width:0; align-items:center; gap:4px; color:var(--sub); }
.compose-actions label svg { width:16px; flex:none; }
.compose-actions select { min-width:0; padding:4px; border:1px solid var(--line); border-radius:6px; background:var(--surface); color:var(--subtle); font:inherit; font-size:12px; }
.send-button { display:grid; place-items:center; width:34px; height:34px; flex:none; padding:0; }
.send-button svg { width:17px; }
:is(.send-button,.confirm-button):disabled { color:var(--subtle); background:var(--soft); border-color:var(--soft); }
.chat-error,.order-error { margin:0; color:var(--orange); font-size:12px; }
.order-error button,.context-card button { padding:2px 5px; color:var(--blue); }
.context-card { display:grid; gap:5px; margin-top:8px; padding:9px 0; border-top:1px solid var(--line); overflow-wrap:anywhere; }
.context-card h3 { display:flex; align-items:center; gap:5px; margin:0; font-size:13px; }
.context-card h3 svg,.context-card li svg { width:15px; flex:none; color:var(--blue); }
.context-card strong { font-size:14px; }
.context-card small,.context-card p,.context-empty { margin:0; color:var(--sub); font-size:12px; }
.context-card a { display:inline-flex; align-items:center; gap:4px; width:fit-content; color:var(--blue); font-size:12px; text-decoration:none; }
.context-card a:hover { text-decoration:underline; }
.context-card ul { display:grid; gap:5px; margin:0; padding:0; list-style:none; }
.context-card li { display:flex; align-items:center; gap:5px; color:var(--subtle); font-size:12px; }
.context-card li small { margin-left:auto; white-space:nowrap; font-size:10px; }
.shipment-badge { width:fit-content; padding:2px 6px; border-radius:5px; font-size:11px; font-weight:700; }
.shipment-badge.neutral { color:var(--sub); background:var(--soft); }
@container(max-width:735px) { .assistant-workspace,.with-context { grid-template-columns:minmax(0,1fr); } .context { max-height:none; } }
@media(max-width:420px) { .suggestion-arrow { display:none; } }
</style>
