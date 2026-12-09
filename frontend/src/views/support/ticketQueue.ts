import { onMounted, ref, watch } from 'vue'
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

export function needsSupport(ticket: SupportTicketSummary) {
  return ticket.reopen_pending || ['待核实', '核实中'].includes(ticket.status)
}

export function buyerFollowedUp(ticket: SupportTicketSummary) {
  return ticket.status === '核实中' && ticket.latest_event_kind === 'buyer_message'
}

function priority(ticket: SupportTicketSummary) {
  if (ticket.reopen_pending || buyerFollowedUp(ticket)) return 0
  return needsSupport(ticket) ? 1 : 2
}

export function compareTickets(left: SupportTicketSummary, right: SupportTicketSummary) {
  return priority(left) - priority(right)
    || (right.latest_event_id ?? 0) - (left.latest_event_id ?? 0)
    || right.id - left.id
}

export const updatedTicket = ref<SupportTicket>()

export function isPublicTicketEvent(event: TicketEvent) {
  return !['station_report', 'verification_note', 'verification_follow_up_result'].includes(event.kind)
}

export function useTicketQueue() {
  const tickets = ref<SupportTicketSummary[]>([])
  const loading = ref(false)
  const error = ref('')

  async function load() {
    if (loading.value) return
    loading.value = true
    error.value = ''
    try {
      tickets.value = await api<SupportTicketSummary[]>('/support/tickets')
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : '工单读取失败'
    } finally {
      loading.value = false
    }
  }

  onMounted(load)
  watch(updatedTicket, ticket => {
    if (!ticket) return
    const latest = ticket.events.filter(isPublicTicketEvent).at(-1)
    tickets.value = tickets.value.map(row => row.id === ticket.id ? {
      ...row, status: ticket.status, reopen_pending: ticket.reopen_pending,
      pending_follow_up_count: ticket.pending_follow_up_ids.length,
      latest_event_kind: latest?.kind ?? null, latest_event_at: latest?.occurred_at ?? null,
      latest_event_id: latest?.id ?? null,
    } : row)
  })
  return { tickets, loading, error, load }
}
