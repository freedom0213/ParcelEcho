import { onMounted, ref, watch } from 'vue'
import { api, type Ticket } from '../../api/client'

export const ticketStatuses = [
  { label: '待核实', tone: 'amber' },
  { label: '核实中', tone: 'blue' },
  { label: '待买家确认', tone: 'violet' },
  { label: '已解决', tone: 'green' },
]

export function ticketTone(status: string) {
  return ticketStatuses.find(item => item.label === status)?.tone
}

export const updatedTicket = ref<Ticket>()

export function useTicketQueue() {
  const tickets = ref<Ticket[]>([])
  const loading = ref(false)
  const error = ref('')

  async function load() {
    if (loading.value) return
    loading.value = true
    error.value = ''
    try {
      tickets.value = await api<Ticket[]>('/support/tickets')
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : '工单读取失败'
    } finally {
      loading.value = false
    }
  }

  onMounted(load)
  watch(updatedTicket, ticket => {
    if (!ticket) return
    tickets.value = tickets.value.map(row => row.id === ticket.id ? { ...row, status: ticket.status } : row)
  })
  return { tickets, loading, error, load }
}
