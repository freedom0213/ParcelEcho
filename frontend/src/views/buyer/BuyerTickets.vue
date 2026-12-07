<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, ticketTime, type BuyerTicketSummary } from '../../api/client'
import BuyerIcon from './BuyerIcon.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'
import BuyerTicketBadge from './BuyerTicketBadge.vue'
import TicketCreateDialog from './TicketCreateDialog.vue'

const route = useRoute()
const order = computed(() => typeof route.query.order === 'string' ? route.query.order : '')
const tickets = ref<BuyerTicketSummary[]>([])
const loading = ref(true)
const error = ref('')
const keyword = ref('')
const filter = ref('')
const refresh = ref(0)
const createOpen = ref(false)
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
  <BuyerWorkspace title="服务工单" description="提交订单问题，查看客服回复和处理进度。">
    <template #actions>
      <RouterLink class="secondary" :to="{ path: '/buyer/assistant', query: order ? { order } : {} }"><BuyerIcon name="spark" /> 咨询回音助手</RouterLink>
      <button class="primary" type="button" @click="createOpen = true">＋ 创建工单</button>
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
        <button v-else class="link" type="button" @click="createOpen = true">创建工单</button>
      </div>
      <div v-else class="table-scroll">
        <table aria-label="服务工单">
          <thead><tr><th scope="col">工单信息</th><th scope="col" class="order-column">关联订单</th><th scope="col" class="wide-column">提交时间</th><th scope="col" class="wide-column">最近更新</th><th scope="col">状态</th><th scope="col"><span class="sr-only">操作</span></th></tr></thead>
          <tbody>
            <tr v-for="ticket in visible" :key="ticket.id">
              <th scope="row">
                <span class="ticket-title"><span>{{ ticket.title }}</span><small v-if="ticket.unread_reply" class="unread">未读回复</small></span>
                <small class="ticket-number">#{{ ticket.id }}</small>
                <span class="compact-meta">
                  <span class="compact-order">{{ ticket.product }} · {{ ticket.order_number }}</span>
                  <span v-if="ticket.created_at">提交 <time :datetime="ticket.created_at">{{ ticketTime(ticket.created_at) }}</time></span>
                  <span v-if="ticket.updated_at">更新 <time :datetime="ticket.updated_at">{{ ticketTime(ticket.updated_at) }}</time></span>
                </span>
              </th>
              <td class="order-column"><span class="product">{{ ticket.product }}</span><small>{{ ticket.order_number }}</small></td>
              <td class="wide-column"><time v-if="ticket.created_at" :datetime="ticket.created_at">{{ ticketTime(ticket.created_at) }}</time><span v-else>—</span></td>
              <td class="wide-column"><time v-if="ticket.updated_at" :datetime="ticket.updated_at">{{ ticketTime(ticket.updated_at) }}</time><span v-else>—</span></td>
              <td><BuyerTicketBadge :status="ticket.status" /></td>
              <td><RouterLink class="link detail-link" :to="{ path: '/buyer/tickets/' + ticket.id, query: order ? { order } : {} }"
                :aria-label="'查看工单 #' + ticket.id + ' 详情'">查看详情 <BuyerIcon name="arrow" /></RouterLink></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <TicketCreateDialog v-if="createOpen" :order-number="order" @close="createOpen = false" @created="refresh++" />
  </BuyerWorkspace>
</template>

<style scoped>
h2,p { margin:0; }
h2 { font-size:17px; }
.list-heading,.list-label { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.list-label span,.scope,small { color:#52617d; font-size:13px; }
.primary,.secondary { display:inline-flex; align-items:center; gap:6px; min-height:40px; border:1px solid #dbe3f3; border-radius:8px; padding:8px 13px; text-decoration:none; font:inherit; font-size:13px; font-weight:650; background:white; color:#2848be; cursor:pointer; }
.primary { color:white; background:#2748d6; border-color:#2748d6; }
.primary:hover { background:#1e39b5; }
svg { width:16px; flex:none; }
.register { container-type:inline-size; border:1px solid #dfe6f2; border-radius:14px; background:#fff; min-width:0; }
.list-heading { padding:16px 20px 10px; }
.search { display:flex; gap:7px; align-items:center; margin-left:auto; min-width:0; max-width:100%; width:245px; min-height:36px; padding:0 10px; color:#52617d; border:1px solid #dbe3f3; border-radius:8px; }
.search input { min-width:0; width:100%; font:inherit; font-size:13px; color:#162039; padding:6px 0; background:transparent; border:0; }
.scope { padding:0 20px 5px; }
.filters { display:flex; overflow:auto; gap:clamp(17px,2.5cqi,25px); padding-inline:20px; border-bottom:1px solid #e3e9f3; }
.filters button { padding:9px 2px; border:0; border-radius:0; border-bottom:2px solid transparent; background:transparent; color:#52617d; white-space:nowrap; font:inherit; font-size:13px; cursor:pointer; }
.filters button[aria-pressed=true] { border-color:#2748d6; color:#2443c0; font-weight:650; }
.table-scroll { overflow:auto; border-radius:0 0 14px 14px; }
table { width:100%; border-collapse:collapse; table-layout:auto; text-align:left; font-size:13px; }
th,td { padding:13px clamp(12px, 1.4vw, 20px); border-bottom:1px solid #e9eef6; }
thead th { color:#52617d; background:#f7f9fd; font-weight:600; white-space:nowrap; }
tbody tr:last-child > * { border-bottom:0; }
tbody tr:hover { background:#f8faff; }
tbody th { font-weight:650; min-width:132px; }
.order-column { min-width:116px; }
.product { display:block; overflow-wrap:anywhere; }
.ticket-title { display:flex; align-items:baseline; flex-wrap:wrap; gap:3px 8px; overflow-wrap:anywhere; }
.compact-meta,.compact-order { display:none; }
td small,.ticket-number { display:block; margin-top:3px; font-size:12px; font-weight:400; }
.unread { display:inline-flex; align-items:center; gap:4px; color:#2443c0; font-size:11px; font-weight:600; white-space:nowrap; }
.unread::before { content:''; width:5px; height:5px; border-radius:50%; background:currentColor; }
time { white-space:nowrap; font-variant-numeric:tabular-nums; }
.link { color:#2443c0; background:none; border:0; font:inherit; font-size:13px; font-weight:650; padding:0; cursor:pointer; text-decoration:none; }
.link:hover { text-decoration:underline; }
.detail-link { display:inline-flex; gap:5px; align-items:center; white-space:nowrap; min-height:34px; }
.empty { text-align:center; padding:32px 16px; color:#52617d; }
.empty button { margin-top:8px; }
@container (max-width:720px) {
  .wide-column { display:none; }
  .compact-meta { display:grid; gap:2px; margin-top:4px; color:#52617d; font-size:12px; font-weight:400; overflow-wrap:anywhere; }
}
@container (max-width:440px) {
  .search { margin-left:0; width:100%; }
  .order-column,.detail-link svg { display:none; }
  .compact-order { display:block; }
  th,td { padding:10px 8px; }
  tbody th { min-width:0; }
  .compact-meta time { white-space:normal; }
}
</style>
