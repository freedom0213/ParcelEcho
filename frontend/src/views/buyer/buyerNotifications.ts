import { computed, inject, onMounted, onUnmounted, provide, ref, watch, type InjectionKey } from 'vue'
import { api, buyerTicketNotificationVersion, type TicketNotification } from '../../api/client'

const notificationsKey: InjectionKey<ReturnType<typeof provideBuyerNotifications>> = Symbol('buyerNotifications')

const messageKinds: Record<string, { icon: string; tone: string; summary: string }> = {
  reply: { icon: 'message', tone: 'blue', summary: '查看客服在工单中的回复。' },
  completed: { icon: 'check', tone: 'green', summary: '查看客服给出的处理结果。' },
  closed: { icon: 'ticket', tone: 'neutral', summary: '查看工单关闭说明和历史记录。' },
  reopened: { icon: 'ticket', tone: 'blue', summary: '该工单已恢复处理。' },
  reopen_rejected: { icon: 'alert', tone: 'amber', summary: '查看重新开启申请的审核说明。' },
}
const fallbackKind = { icon: 'ticket', tone: 'neutral', summary: '查看工单处理记录。' }

export function notificationPresentation(notice: TicketNotification) {
  return messageKinds[notice.kind] ?? fallbackKind
}

export function provideBuyerNotifications() {
  const notices = ref<TicketNotification[]>([])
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
        try {
          const result = await api<TicketNotification[]>('/buyer/ticket-notifications')
          notices.value = result.sort((a, b) => Date.parse(b.occurred_at) - Date.parse(a.occurred_at) || b.event_id - a.event_id)
          loaded.value = true
          error.value = false
        } catch {
          error.value = true
        }
      } while (requestAgain)
    })().finally(() => {
      loading.value = false
      request = undefined
    })
    return request
  }

  async function markAllRead() {
    if (marking.value || !unread.value) return
    marking.value = true
    markError.value = ''
    feedback.value = ''
    const cursors = new Map<number, number>()
    for (const notice of notices.value) {
      if (notice.unread) cursors.set(notice.ticket_id, Math.max(cursors.get(notice.ticket_id) ?? 0, notice.event_id))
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

  const state = { notices, unread, loading, error, loaded, load, marking, markError, feedback, markAllRead }
  provide(notificationsKey, state)
  return state
}

export function useBuyerNotifications() {
  const state = inject(notificationsKey)
  if (!state) throw new Error('消息中心需要买家布局')
  return state
}
