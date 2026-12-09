<script setup lang="ts">
import { RouterLink, useRoute } from 'vue-router'
import { ticketTime, type SupportTicketSummary } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import Table from '../../components/tailadmin/ui/table/Table.vue'
import TableBody from '../../components/tailadmin/ui/table/TableBody.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import TableHeader from '../../components/tailadmin/ui/table/TableHeader.vue'
import TableRow from '../../components/tailadmin/ui/table/TableRow.vue'
import { buyerFollowedUp, ticketTone } from './ticketQueue'

defineProps<{ tickets: SupportTicketSummary[] }>()
const route = useRoute()
</script>

<template>
  <div class="max-w-full overflow-x-auto">
    <Table class="support-data-table" aria-label="工单">
      <TableHeader class="border-y border-gray-100">
        <TableRow>
          <TableCell v-for="column in ['工单', '关联订单', '状态', '最近公开进展', '操作']" :key="column" is-header scope="col">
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
          <TableCell>
            <strong v-if="ticket.reopen_pending" class="ticket-queue-progress">待审核重开</strong>
            <strong v-else-if="buyerFollowedUp(ticket)" class="ticket-queue-progress">买家已补充</strong>
            <small v-if="ticket.latest_event_at">{{ ticketTime(ticket.latest_event_at) }}</small>
            <span v-else>暂无进展</span>
          </TableCell>
          <TableCell>
            <Button :as="RouterLink" variant="outline" size="xs" :to="{ path: '/manage/tickets/' + ticket.id,
              query: route.query }"
              :aria-label="'查看工单 #' + ticket.id">查看详情</Button>
          </TableCell>
        </TableRow>
      </TableBody>
    </Table>
  </div>
</template>

<style scoped>
.ticket-queue-progress { display: block; font-size: 13px; }
</style>
