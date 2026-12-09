<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink, useRoute, type LocationQueryRaw } from 'vue-router'
import { api, ApiError, ticketTime, type SupportTicket, type TicketQueueRow } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import Table from '../../components/tailadmin/ui/table/Table.vue'
import TableBody from '../../components/tailadmin/ui/table/TableBody.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import TableHeader from '../../components/tailadmin/ui/table/TableHeader.vue'
import TableRow from '../../components/tailadmin/ui/table/TableRow.vue'
import { buyerFollowedUp, ticketTone, updatedTicket } from './ticketQueue'

const props = defineProps<{ tickets: TicketQueueRow[]; compact?: boolean; returnQuery?: LocationQueryRaw;
  emptyMessage?: string }>()
const route = useRoute()
const columns = computed(() => props.compact
  ? ['工单', '订单与运单', '状态', '优先级', '最近公开进展', '操作']
  : ['工单', '订单与运单', '来源与 AI 调查', '状态', '优先级', '负责人', '最近公开进展', '操作'])
const sourceLabels = { buyer: '买家创建', assistant: 'AI 协助创建', legacy: '历史工单' }
const investigationLabels = { none: '未调查', recorded: '有调查记录', failed: '调查失败' }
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
  <p v-if="!tickets.length" class="support-message">{{ emptyMessage || '没有匹配的工单。' }}</p>
  <div v-else class="max-w-full overflow-x-auto">
    <Table class="support-data-table" aria-label="工单">
      <TableHeader class="border-y border-gray-100">
        <TableRow>
          <TableCell v-for="column in columns" :key="column" is-header scope="col"
            :class="{ 'ticket-action-column': column === '操作' }">
            {{ column }}
          </TableCell>
        </TableRow>
      </TableHeader>
      <TableBody class="divide-y divide-gray-100">
        <TableRow v-for="ticket in tickets" :key="ticket.id">
          <TableCell is-header scope="row">
            <RouterLink class="staff-ticket-title" :to="{ path: '/manage/tickets/' + ticket.id, query: returnQuery ?? route.query }">{{ ticket.title }}</RouterLink>
            <small class="staff-ticket-index">#{{ ticket.id }} · {{ ticket.issue_type }}</small>
            <small v-if="ticket.created_at && !compact" class="staff-ticket-index">创建 {{ ticketTime(ticket.created_at) }}</small>
          </TableCell>
          <TableCell>{{ ticket.order_number }}<small class="staff-ticket-index">{{ ticket.tracking_number || '暂无运单' }}</small></TableCell>
          <TableCell v-if="!compact">
            {{ sourceLabels[ticket.source] }}
            <small class="staff-ticket-index">{{ ticket.investigation ? investigationLabels[ticket.investigation] : '—' }}</small>
          </TableCell>
          <TableCell>
            <span class="ticket-badge" :data-tone="ticketTone(ticket.status)">{{ ticket.status }}</span>
            <small v-if="ticket.pending_follow_up_count" class="ticket-queue-progress">
              {{ ticket.pending_follow_up_count }} 条待跟进
            </small>
          </TableCell>
          <TableCell>{{ ticket.priority }}</TableCell>
          <TableCell v-if="!compact">{{ ticket.assignee?.display_name ?? '未分配' }}</TableCell>
          <TableCell>
            <strong v-if="ticket.reopen_pending" class="ticket-queue-progress">待审核重开</strong>
            <strong v-else-if="buyerFollowedUp(ticket)" class="ticket-queue-progress">买家已补充</strong>
            <small v-if="ticket.latest_event_at">{{ ticketTime(ticket.latest_event_at) }}</small>
            <span v-else>暂无进展</span>
            <small v-if="!compact && ticket.latest_reply_at && ticket.latest_reply_at !== ticket.latest_event_at"
              class="staff-ticket-index">回复 {{ ticketTime(ticket.latest_reply_at) }}</small>
            <small v-if="!compact && ticket.updated_at && ticket.updated_at !== ticket.latest_event_at"
              class="staff-ticket-index">更新 {{ ticketTime(ticket.updated_at) }}</small>
          </TableCell>
          <TableCell class="ticket-action-column">
            <div class="ticket-row-actions">
              <Button v-if="ticket.can_claim" size="xs" :disabled="claiming !== undefined"
                :aria-label="'领取工单 #' + ticket.id" @click="claim(ticket.id)">{{ claiming === ticket.id ? '领取中…' : '领取' }}</Button>
              <Button :as="RouterLink" variant="outline" size="xs" :to="{ path: '/manage/tickets/' + ticket.id,
              query: returnQuery ?? route.query }"
                :aria-label="'查看工单 #' + ticket.id">{{ ticket.can_assign ? '查看与分派' : ticket.can_process ? '处理' : '查看详情' }}</Button>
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
.ticket-action-column { position: sticky; inset-inline-end: 0; z-index: 1; background: #f7f9fc; }
tbody .ticket-action-column { background: #fff; }
</style>
