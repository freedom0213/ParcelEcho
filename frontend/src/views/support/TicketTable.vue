<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRoute, type LocationQueryRaw } from 'vue-router'
import { api, ApiError, ticketTime, type SupportTicket, type TicketQueueRow } from '../../api/client'
import DeskIcon from './DeskIcon.vue'
import './ticket-rows.css'
import { buyerFollowedUp, updatedTicket } from './ticketQueue'
import TicketMark from './TicketMark.vue'

const props = defineProps<{ tickets: TicketQueueRow[]; compact?: boolean; returnQuery?: LocationQueryRaw;
  emptyMessage?: string }>()
const route = useRoute()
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

const dateFormat = new Intl.DateTimeFormat('zh-CN', {
  month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Shanghai',
})
function detail(id: number) {
  return { path: '/manage/tickets/' + id, query: props.returnQuery ?? route.query }
}
</script>

<template>
  <p v-if="claimError" class="error" role="alert">{{ claimError }}</p>
  <p v-if="claimNotice" role="status">{{ claimNotice }}</p>
  <div v-if="!tickets.length" class="ticket-empty">
    <DeskIcon name="tickets" />{{ emptyMessage || '没有匹配的工单。' }}
  </div>
  <div v-else class="ticket-rows">
    <table aria-label="工单">
      <thead><tr>
        <th>问题与编号</th><th>状态</th><th>优先级</th><th>订单 / 运单</th>
        <th v-if="!compact">来源与调查</th><th v-if="!compact">负责人</th><th>最近公开进展</th><th>操作</th>
      </tr></thead>
      <tbody>
        <tr v-for="t in tickets" :key="t.id">
          <th scope="row" class="subject">
            <RouterLink :to="detail(t.id)">{{ t.title }}</RouterLink>
            <small>#{{ t.id }} · {{ t.issue_type }}
              <time v-if="!compact && t.created_at" :title="ticketTime(t.created_at)"> · {{ dateFormat.format(new Date(t.created_at)) }} 创建</time>
            </small>
          </th>
          <td class="state">
            <span><TicketMark field="status" :value="t.status" />{{ t.status }}</span>
            <small v-if="t.pending_follow_up_count">{{ t.pending_follow_up_count }} 条待跟进</small>
          </td>
          <td class="priority"><TicketMark field="priority" :value="t.priority" />{{ t.priority }}</td>
          <td class="numbers">
            <RouterLink :to="'/manage/orders/' + encodeURIComponent(t.order_number)">{{ t.order_number }}</RouterLink>
            <small>{{ t.tracking_number || '暂无运单' }}</small>
          </td>
          <td v-if="!compact" class="source">{{ sourceLabels[t.source] }}
            <small v-if="t.investigation" :class="{error:t.investigation === 'failed'}">{{ investigationLabels[t.investigation] }}</small>
          </td>
          <td v-if="!compact" class="owner">
            <DeskIcon name="user" />{{ t.assignee?.display_name ?? '未分配' }}
          </td>
          <td class="latest">
            <strong v-if="t.reopen_pending">待审核重开</strong>
            <strong v-else-if="buyerFollowedUp(t)">买家已补充</strong>
            <time v-if="t.latest_event_at" :title="ticketTime(t.latest_event_at)">{{ dateFormat.format(new Date(t.latest_event_at)) }}</time>
            <span v-else>暂无进展</span>
            <small v-if="!compact && t.latest_reply_at && t.latest_reply_at !== t.latest_event_at"
              :title="ticketTime(t.latest_reply_at)">回复 {{ dateFormat.format(new Date(t.latest_reply_at)) }}</small>
            <small v-if="!compact && t.updated_at && t.updated_at !== t.latest_event_at"
              :title="ticketTime(t.updated_at)">更新 {{ dateFormat.format(new Date(t.updated_at)) }}</small>
          </td>
          <td class="actions">
            <button v-if="t.can_claim" :disabled="claiming !== undefined" :aria-label="'领取工单 #' + t.id"
              @click="claim(t.id)">{{ claiming === t.id ? '领取中…' : '领取' }}</button>
            <RouterLink :to="detail(t.id)" :aria-label="'查看工单 #' + t.id"
              :title="t.can_assign ? '查看与分派' : t.can_process ? '处理' : '查看详情'"><DeskIcon name="right" /></RouterLink>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
