import { onMounted, ref, watch } from 'vue'
import { api, type SupportTicketSummary } from '../../api/client'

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

export const updatedTicket = ref<SupportTicketSummary>()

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
    tickets.value = tickets.value.map(row => row.id === ticket.id ? { ...row, status: ticket.status, reopen_pending: ticket.reopen_pending } : row)
  })
  return { tickets, loading, error, load }
}
