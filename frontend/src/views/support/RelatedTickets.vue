<script setup lang="ts">
import type { SupportOrderDetail } from '../../api/client'
import DeskIcon from './DeskIcon.vue'
import TicketMark from './TicketMark.vue'

defineProps<{ tickets: SupportOrderDetail['tickets']; compact?: boolean }>()
</script>

<template>
  <section class="record-group">
    <h2>关联工单 <small>{{ tickets.length }} 张</small></h2>
    <p v-if="!tickets.length" class="record-note">暂无关联工单</p>
    <RouterLink v-for="ticket in (compact ? tickets.slice(0, 4) : tickets)" :key="ticket.id"
      class="record-link" :to="'/manage/tickets/' + ticket.id">
      <span><strong>{{ ticket.title }}</strong><small>#{{ ticket.id }}</small></span>
      <span class="record-state"><TicketMark field="status" :value="ticket.status" />{{ ticket.status }}</span>
      <DeskIcon name="right" />
    </RouterLink>
    <p v-if="compact && tickets.length > 4" class="record-note">其余工单可在完整订单详情中查看。</p>
  </section>
</template>
