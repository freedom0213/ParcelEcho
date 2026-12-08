import { computed, inject, onMounted, onUnmounted, provide, ref, watch, type InjectionKey } from 'vue'
import { api, buyerTicketNotificationVersion, type TicketNotification } from '../../api/client'

interface ShippingNoticeData {
  id: string
  order_number: string
  title: string
  summary: string
  status: string
  occurred_at: string
  unread: boolean
}
export type BuyerNotice = (
  | (TicketNotification & { source: 'ticket' })
  | (ShippingNoticeData & { source: 'shipping' })
) & { key: string; to: string }

const notificationsKey: InjectionKey<ReturnType<typeof provideBuyerNotifications>> = Symbol('buyerNotifications')

const messageKinds: Record<string, { icon: string; tone: string; summary: string }> = {
  reply: { icon: 'message', tone: 'blue', summary: '查看客服在工单中的回复。' },
  completed: { icon: 'check', tone: 'green', summary: '查看客服给出的处理结果。' },
  closed: { icon: 'ticket', tone: 'neutral', summary: '查看工单关闭说明和历史记录。' },
  reopened: { icon: 'ticket', tone: 'blue', summary: '该工单已恢复处理。' },
  reopen_rejected: { icon: 'alert', tone: 'amber', summary: '查看重新开启申请的审核说明。' },
}
const fallbackKind = { icon: 'ticket', tone: 'neutral', summary: '查看工单处理记录。' }

export function notificationPresentation(notice: BuyerNotice) {
  if (notice.source === 'shipping') {
    const icon = notice.status === '运输异常' ? 'alert' : notice.status === '已签收' ? 'check' : 'box'
    const tone = notice.status === '运输异常' ? 'amber' : notice.status === '已签收' ? 'green' : 'blue'
    return { icon, tone, summary: notice.summary }
  }
  const presentation = messageKinds[notice.kind] ?? fallbackKind
  return { ...presentation, summary: '工单 #' + notice.ticket_id + ' · ' + presentation.summary }
}

export function provideBuyerNotifications() {
  const tickets = ref<BuyerNotice[]>([])
  const shipping = ref<BuyerNotice[]>([])
  const notices = computed(() => [...tickets.value, ...shipping.value]
    .sort((a, b) => Date.parse(b.occurred_at) - Date.parse(a.occurred_at)))
  const loading = ref(false)
  const error = ref(false)
  const loaded = ref(false)
  const unread = computed(() => notices.value.filter(notice => notice.unread).length)
  const marking = ref(false)
  const markError = ref('')
  const feedback = ref('')
  let timer: number | undefined
  let request: Promise<void> | undefined
  let requestAgain = false

  function load(afterPending = false): Promise<void> {
    if (request) {
      requestAgain ||= afterPending
      return request
    }
    loading.value = true
    request = (async () => {
      do {
        requestAgain = false
        const [ticketResult, shippingResult] = await Promise.allSettled([
          api<TicketNotification[]>('/buyer/ticket-notifications'),
          api<ShippingNoticeData[]>('/buyer/logistics-notifications'),
        ])
        if (ticketResult.status === 'fulfilled') {
          tickets.value = ticketResult.value.map(item => ({
            ...item, source: 'ticket', key: 'ticket-' + item.event_id, to: '/buyer/tickets/' + item.ticket_id,
          }))
        }
        if (shippingResult.status === 'fulfilled') {
          shipping.value = shippingResult.value.map(item => ({
            ...item, source: 'shipping', key: 'shipping-' + item.id,
            to: '/buyer/tracking?order=' + encodeURIComponent(item.order_number),
          }))
        }
        loaded.value ||= ticketResult.status === 'fulfilled' || shippingResult.status === 'fulfilled'
        error.value = ticketResult.status === 'rejected' || shippingResult.status === 'rejected'
      } while (requestAgain)
    })().finally(() => {
      loading.value = false
      request = undefined
    })
    return request
  }

  async function markShippingRead(notice: BuyerNotice) {
    if (notice.source !== 'shipping' || !notice.unread) return
    try {
      await api<void>('/buyer/logistics-notifications/read', { ids: [notice.id] })
    } catch {
      markError.value = '未能标记这条物流通知，可在消息中心重试。'
    } finally {
      await load(true)
    }
  }

  async function markAllRead() {
    if (marking.value || !unread.value) return
    marking.value = true
    markError.value = ''
    feedback.value = ''
    const cursors = new Map<number, number>()
    const shippingIds: string[] = []
    for (const notice of notices.value) {
      if (!notice.unread) continue
      if (notice.source === 'ticket') cursors.set(notice.ticket_id, Math.max(cursors.get(notice.ticket_id) ?? 0, notice.event_id))
      else shippingIds.push(notice.id)
    }
    let failed = 0
    try {
      for (const [ticketId, eventId] of cursors) {
        try {
          await api<void>('/buyer/tickets/' + ticketId + '/read', { event_id: eventId })
        } catch {
          failed++
        }
      }
      for (let index = 0; index < shippingIds.length; index += 200) {
        try {
          await api<void>('/buyer/logistics-notifications/read', { ids: shippingIds.slice(index, index + 200) })
        } catch {
          failed++
        }
      }
      await load(true)
      if (failed) markError.value = '有消息未能标为已读，请重试。'
      else if (!error.value) feedback.value = '已将操作前的未读消息标为已读。'
    } finally {
      marking.value = false
    }
  }

  const refreshOnFocus = () => { void load() }
  watch(buyerTicketNotificationVersion, () => { void load(true) })
  onMounted(() => {
    void load()
    window.addEventListener('focus', refreshOnFocus)
    timer = window.setInterval(() => { if (!document.hidden) void load() }, 30000)
  })
  onUnmounted(() => {
    window.removeEventListener('focus', refreshOnFocus)
    window.clearInterval(timer)
  })

  const state = { notices, unread, loading, error, loaded, load, marking, markError, feedback, markAllRead, markShippingRead }
  provide(notificationsKey, state)
  return state
}

export function useBuyerNotifications() {
  const state = inject(notificationsKey)
  if (!state) throw new Error('消息中心需要买家布局')
  return state
}
