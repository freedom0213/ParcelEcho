<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { api, ApiError, ticketTime, type SupportTicket, type SupportTicketSummary } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import Table from '../../components/tailadmin/ui/table/Table.vue'
import TableBody from '../../components/tailadmin/ui/table/TableBody.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import TableHeader from '../../components/tailadmin/ui/table/TableHeader.vue'
import TableRow from '../../components/tailadmin/ui/table/TableRow.vue'
import { buyerFollowedUp, ticketTone, updatedTicket } from './ticketQueue'

defineProps<{ tickets: SupportTicketSummary[] }>()
const route = useRoute()
const claiming = ref<number>()
const claimError = ref('')
const claimNotice = ref('')

async function claim(id: number) {
  if (claiming.value !== undefined) return
  claiming.value = id
  claimError.value = ''
  claimNotice.value = ''
  const path = '/support/tickets/' + id
  try {
    updatedTicket.value = await api<SupportTicket>(path + '/claim', {})
    claimNotice.value = `已领取工单 #${id}。`
  } catch (cause) {
    claimError.value = cause instanceof Error ? cause.message : '领取失败，请重试。'
    if (cause instanceof ApiError && cause.code === 'ticket_assignment_changed') {
      try { updatedTicket.value = await api<SupportTicket>(path) } catch { /* 保留原有冲突提示。 */ }
    }
  } finally {
    claiming.value = undefined
  }
}
</script>

<template>
  <p v-if="claimError" class="support-message error" role="alert">{{ claimError }}</p>
  <p v-if="claimNotice" class="staff-notice" role="status">{{ claimNotice }}</p>
  <div class="max-w-full overflow-x-auto">
    <Table class="support-data-table" aria-label="工单">
      <TableHeader class="border-y border-gray-100">
        <TableRow>
          <TableCell v-for="column in ['工单', '关联订单', '状态', '优先级', '负责人', '最近公开进展', '操作']" :key="column" is-header scope="col">
            {{ column }}
          </TableCell>
        </TableRow>
      </TableHeader>
      <TableBody class="divide-y divide-gray-100">
        <TableRow v-for="ticket in tickets" :key="ticket.id">
          <TableCell is-header scope="row">
            <RouterLink class="staff-ticket-title" :to="{ path: '/manage/tickets/' + ticket.id, query: route.query }">{{ ticket.title }}</RouterLink>
            <small class="staff-ticket-index">#{{ ticket.id }} · {{ ticket.issue_type }}</small>
          </TableCell>
          <TableCell>{{ ticket.order_number }}</TableCell>
          <TableCell>
            <span class="ticket-badge" :data-tone="ticketTone(ticket.status)">{{ ticket.status }}</span>
            <small v-if="ticket.pending_follow_up_count" class="ticket-queue-progress">
              {{ ticket.pending_follow_up_count }} 条待跟进
            </small>
          </TableCell>
          <TableCell>{{ ticket.priority }}</TableCell>
          <TableCell>{{ ticket.assignee?.display_name ?? '未分配' }}</TableCell>
          <TableCell>
            <strong v-if="ticket.reopen_pending" class="ticket-queue-progress">待审核重开</strong>
            <strong v-else-if="buyerFollowedUp(ticket)" class="ticket-queue-progress">买家已补充</strong>
            <small v-if="ticket.latest_event_at">{{ ticketTime(ticket.latest_event_at) }}</small>
            <span v-else>暂无进展</span>
          </TableCell>
          <TableCell>
            <div class="ticket-row-actions">
              <Button v-if="ticket.can_claim" size="xs" :disabled="claiming !== undefined"
                :aria-label="'领取工单 #' + ticket.id" @click="claim(ticket.id)">{{ claiming === ticket.id ? '领取中…' : '领取' }}</Button>
              <Button :as="RouterLink" variant="outline" size="xs" :to="{ path: '/manage/tickets/' + ticket.id,
              query: route.query }"
                :aria-label="'查看工单 #' + ticket.id">{{ ticket.can_assign ? '查看与分派' : '查看详情' }}</Button>
            </div>
          </TableCell>
        </TableRow>
      </TableBody>
    </Table>
  </div>
</template>

<style scoped>
.ticket-queue-progress { display: block; font-size: 13px; }
.ticket-row-actions { display: flex; gap: 6px; white-space: nowrap; }
</style>
