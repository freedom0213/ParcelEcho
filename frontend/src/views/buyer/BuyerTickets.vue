<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, ticketTime, type BuyerTicketSummary } from '../../api/client'
import BuyerIcon from './BuyerIcon.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'
import BuyerTicketBadge from './BuyerTicketBadge.vue'

const route = useRoute()
const order = computed(() => typeof route.query.order === 'string' ? route.query.order : '')
const tickets = ref<BuyerTicketSummary[]>([])
const loading = ref(true)
const error = ref('')
const keyword = ref('')
const filter = ref('')
const refresh = ref(0)
const newTicket = computed(() => ({ path: '/buyer/tickets/new', query: { order: order.value || undefined } }))
const filters = [
  { label: '全部', statuses: [] },
  { label: '待受理', statuses: ['待核实'] },
  { label: '处理中', statuses: ['核实中'] },
  { label: '待我补充', statuses: ['待买家补充'] },
  { label: '待我确认', statuses: ['待买家确认'] },
  { label: '已完成', statuses: ['已解决'] },
  { label: '已关闭', statuses: ['已关闭'] },
]
const visible = computed(() => {
  const needle = keyword.value.trim().toLowerCase()
  const statuses = filters.find(item => item.label === filter.value)?.statuses
  return tickets.value.filter(ticket => (!statuses?.length || statuses.includes(ticket.status)) &&
    ['#' + ticket.id, ticket.title, ticket.product, ticket.order_number, ticket.tracking_number]
      .some(value => value.toLowerCase().includes(needle)))
})
watch([order, refresh], async ([number], _, onCleanup) => {
  let current = true
  onCleanup(() => { current = false })
  loading.value = true
  error.value = ''
  try {
    const result = await api<BuyerTicketSummary[]>('/buyer/tickets' + (number ? '?order=' + encodeURIComponent(number) : ''))
    if (current) tickets.value = result
  } catch (cause) {
    if (current) error.value = cause instanceof Error ? cause.message : '读取工单失败，请重试。'
  } finally {
    if (current) loading.value = false
  }
}, { immediate: true })
</script>

<template>
  <BuyerWorkspace title="服务工单" description="提交订单问题，查看客服回复和处理进度。" eyebrow="售后服务">
    <template #actions>
      <RouterLink class="buyer-button" :to="{ path: '/buyer/assistant', query: order ? { order } : {} }"><BuyerIcon name="spark" /> 咨询回音助手</RouterLink>
      <RouterLink :to="newTicket" class="buyer-button primary">＋ 创建工单</RouterLink>
    </template>
    <div class="register">
      <div class="list-heading">
        <div class="list-label"><h2>{{ order ? '订单工单' : '我的工单' }}</h2><span v-if="!loading && !error">{{ tickets.length }} 张</span></div>
        <RouterLink v-if="order" :to="{ path: '/buyer/tickets' }" class="link">查看全部工单</RouterLink>
        <label class="search"><BuyerIcon name="search" /><input v-model="keyword" type="search" aria-label="搜索工单" placeholder="搜索标题、商品或编号"></label>
      </div>
      <div v-if="order" class="scope">关联订单 {{ order }}</div>
      <div class="filters" role="group" aria-label="筛选工单状态">
        <button v-for="item in filters" :key="item.label" type="button"
          :aria-pressed="filter === item.label || (!filter && item.label === '全部')" @click="filter = item.label">{{ item.label }}</button>
      </div>
      <p v-if="loading" class="empty" role="status">正在读取工单…</p>
      <p v-else-if="error" class="empty" role="alert">{{ error }} <button type="button" class="link" @click="refresh++">重试</button></p>
      <div v-else-if="!visible.length" class="empty">
        <p>{{ tickets.length ? '没有符合条件的工单。' : '暂无服务工单。' }}</p>
        <button v-if="tickets.length" class="link" type="button" @click="keyword = ''; filter = ''">清除筛选</button>
        <RouterLink v-else class="buyer-text-link" :to="newTicket">创建工单</RouterLink>
      </div>
      <div v-else class="table-scroll">
        <table aria-label="服务工单">
          <thead><tr><th scope="col">工单信息</th><th scope="col" class="wide-column">最新进展</th><th scope="col">状态</th><th scope="col"><span class="sr-only">操作</span></th></tr></thead>
          <tbody>
            <tr v-for="ticket in visible" :key="ticket.id">
              <th scope="row">
                <span class="ticket-title"><span>{{ ticket.title }}</span><small v-if="ticket.unread_reply" class="unread">未读回复</small></span>
                <small class="ticket-number">#{{ ticket.id }} · {{ ticket.order_number }} · {{ ticket.product }}</small>
                <span class="compact-meta">
                  <span class="compact-order">{{ ticket.product }} · {{ ticket.order_number }}</span>
                  <span v-if="ticket.created_at">提交 <time :datetime="ticket.created_at">{{ ticketTime(ticket.created_at) }}</time></span>
                  <span v-if="ticket.updated_at">更新 <time :datetime="ticket.updated_at">{{ ticketTime(ticket.updated_at) }}</time></span>
                </span>
              </th>
              <td class="wide-column"><span class="latest-reply">{{ ticket.latest_reply || '暂无客服回复' }}</span><small v-if="ticket.updated_at">{{ ticketTime(ticket.updated_at) }}</small></td>
              <td><BuyerTicketBadge :status="ticket.status" /></td>
              <td><RouterLink class="buyer-text-link detail-link" :to="{ path: '/buyer/tickets/' + ticket.id, query: order ? { order } : {} }"
                :aria-label="'查看工单 #' + ticket.id + ' 详情'">查看详情 <BuyerIcon name="arrow" /></RouterLink></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

  </BuyerWorkspace>
</template>
