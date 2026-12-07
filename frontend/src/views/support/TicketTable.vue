<script setup lang="ts">
import { RouterLink, useRoute } from 'vue-router'
import type { SupportTicketSummary } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import Table from '../../components/tailadmin/ui/table/Table.vue'
import TableBody from '../../components/tailadmin/ui/table/TableBody.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import TableHeader from '../../components/tailadmin/ui/table/TableHeader.vue'
import TableRow from '../../components/tailadmin/ui/table/TableRow.vue'
import { ticketTone } from './ticketQueue'

defineProps<{ tickets: SupportTicketSummary[] }>()
const route = useRoute()
</script>

<template>
  <div class="max-w-full overflow-x-auto">
    <Table class="support-data-table" aria-label="工单">
      <TableHeader class="border-y border-gray-100">
        <TableRow>
          <TableCell v-for="column in ['工单号', '关联订单号', '状态', '操作']" :key="column" is-header scope="col">
            {{ column }}
          </TableCell>
        </TableRow>
      </TableHeader>
      <TableBody class="divide-y divide-gray-100">
        <TableRow v-for="ticket in tickets" :key="ticket.id">
          <TableCell is-header scope="row">#{{ ticket.id }}</TableCell>
          <TableCell>{{ ticket.order_number }}</TableCell>
          <TableCell><span class="ticket-badge" :data-tone="ticketTone(ticket.status)">{{ ticket.status }}</span>
            <small v-if="ticket.reopen_pending"> · 待审核重开</small>
          </TableCell>
          <TableCell>
            <Button :as="RouterLink" variant="outline" size="xs" :to="{ path: route.path,
              query: { ...route.query, ticket: ticket.id }, state: { ticketOverlay: true } }"
              :aria-label="'查看工单 #' + ticket.id">查看详情</Button>
          </TableCell>
        </TableRow>
      </TableBody>
    </Table>
  </div>
</template>
