import { onScopeDispose, ref, shallowRef, watch } from 'vue'
import { api, type SupportTicket, type SupportTicketSummary, type TicketEvent } from '../../api/client'

export const ticketStatuses = [
  { label: '待核实', tone: 'amber' },
  { label: '核实中', tone: 'blue' },
  { label: '待买家确认', tone: 'violet' },
  { label: '待买家补充', tone: 'violet' },
  { label: '已解决', tone: 'green' },
  { label: '已关闭', tone: 'gray' },
]

export function ticketTone(status: string) {
  return ticketStatuses.find(item => item.label === status)?.tone
}

export function buyerFollowedUp(ticket: SupportTicketSummary) {
  return ticket.status === '核实中' && ticket.latest_event_kind === 'buyer_message'
}

export const updatedTicket = ref<SupportTicket>()
let listPosition: { path: string; top: number } | undefined

export function saveTicketListPosition(path: string) {
  listPosition = { path, top: window.scrollY }
}

export function restoreTicketListPosition(path: string) {
  if (listPosition?.path !== path) return
  window.scrollTo({ top: listPosition.top })
  listPosition = undefined
}

const publicKinds = new Set(['submitted', 'buyer_message', 'started', 'reply', 'completed', 'resolved',
  'closed', 'reopen_requested', 'reopened', 'reopen_rejected'])

export function isPublicTicketEvent(event: TicketEvent) {
  return publicKinds.has(event.kind)
}

export function useTicketResource<T>(endpoint: () => string, fallback = '工单读取失败') {
  const data = shallowRef<T>()
  const responseFor = ref('')
  const loading = ref(true)
  const error = ref('')
  let request = 0

  async function load() {
    const current = ++request
    const path = endpoint()
    loading.value = true
    error.value = ''
    try {
      const response = await api<T>(path)
      if (current === request && path === endpoint()) {
        responseFor.value = path
        data.value = response
      }
    } catch (cause) {
      if (current === request && path === endpoint()) {
        error.value = cause instanceof Error ? cause.message : fallback
      }
    } finally {
      if (current === request) loading.value = false
    }
  }

  watch([endpoint, updatedTicket], load, { immediate: true })
  onScopeDispose(() => { request++ })
  return { data, responseFor, loading, error, load }
}
