<script setup lang="ts">
import { computed, ref } from 'vue'
import { account } from '../../api/client'
import TicketIcon from '../../components/tailadmin/TicketIcon.vue'
import TimeIcon from '../../components/tailadmin/TimeIcon.vue'
import PageIcon from '../../components/tailadmin/PageIcon.vue'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import TicketTable from './TicketTable.vue'
import StaffLoading from './StaffLoading.vue'
import { buyerFollowedUp, compareTickets, needsSupport, ticketStatuses, useTicketQueue } from './ticketQueue'

const { tickets, error, loading, load } = useTicketQueue()
const queue = ref<'active' | 'follow-up'>('active')
const active = computed(() => tickets.value.filter(needsSupport).sort(compareTickets))
const followUp = computed(() => tickets.value.filter(item => item.pending_follow_up_count > 0).sort(compareTickets))
const attention = computed(() => active.value.filter(ticket => ticket.reopen_pending || buyerFollowedUp(ticket)))
const rows = computed(() => (queue.value === 'active' ? active.value : followUp.value).slice(0, 6))
const distribution = computed(() => ticketStatuses.map(status => ({
  ...status, count: tickets.value.filter(ticket => ticket.status === status.label).length,
})).filter(item => item.count > 0))
const metrics = computed(() => [
  { title: '待处理工单', count: active.value.length, icon: TimeIcon, filter: '待处理', color: 'blue' },
  { title: '有待跟进的工单', count: followUp.value.length, icon: PageIcon, filter: '待跟进', color: 'amber' },
  { title: '全部工单', count: tickets.value.length, icon: TicketIcon, filter: '', color: 'neutral' },
])
const date = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'long', timeZone: 'Asia/Shanghai' }).format(new Date())
</script>

<template>
  <article class="support-page staff-workbench">
    <header class="staff-workbench-head">
      <div><p class="staff-workbench-date">{{ date }}</p><h1>工作台</h1><p>{{ account?.display_name }}，在这里查看需要处理的工单。</p></div>
      <RouterLink class="support-button" to="/manage/tickets">进入工单管理 <span aria-hidden="true">→</span></RouterLink>
    </header>
    <StaffLoading v-if="loading" label="正在加载工作台…" />
    <div v-else-if="error" class="support-card support-message" role="alert">
      <p>{{ error }}</p><Button variant="outline" @click="load">重新加载</Button>
    </div>
    <template v-else>
      <div class="staff-dashboard-metrics" aria-label="工单概况">
        <RouterLink v-for="metric in metrics" :key="metric.title" class="staff-metric" :data-tone="metric.color"
          :to="{ path: '/manage/tickets', query: metric.filter ? { status: metric.filter } : {} }">
          <div><span>{{ metric.title }}</span><strong>{{ metric.count }}</strong></div>
          <component :is="metric.icon" aria-hidden="true" />
        </RouterLink>
      </div>
      <div class="staff-workbench-grid">
        <section class="support-card staff-queue-pane" aria-labelledby="staff-queue-heading">
          <header class="support-card-head"><h2 id="staff-queue-heading">处理队列</h2></header>
          <div class="staff-ticket-tabs staff-queue-tabs" role="group" aria-label="选择队列">
            <button type="button" :aria-pressed="queue === 'active'" @click="queue = 'active'">待处理 <span>{{ active.length }}</span></button>
            <button type="button" :aria-pressed="queue === 'follow-up'" @click="queue = 'follow-up'">待跟进 <span>{{ followUp.length }}</span></button>
          </div>
          <TicketTable v-if="rows.length" :tickets="rows" />
          <p v-else class="support-message">{{ queue === 'active' ? '当前没有待处理工单。' : '当前没有待跟进工单。' }}</p>
        </section>
        <aside class="staff-workbench-aside">
          <section class="support-card" aria-labelledby="staff-attention-heading">
            <header class="support-card-head"><h2 id="staff-attention-heading">需要关注</h2><span>{{ attention.length }}</span></header>
            <ul v-if="attention.length" class="staff-attention-list">
              <li v-for="ticket in attention.slice(0, 4)" :key="ticket.id">
                <RouterLink :to="'/manage/tickets/' + ticket.id">
                  <strong>{{ ticket.title }}</strong>
                  <small>{{ ticket.reopen_pending ? '待审核重开' : '买家已补充' }} · #{{ ticket.id }}</small>
                </RouterLink>
              </li>
            </ul>
            <p v-else class="support-message">暂无买家补充或待审核的重开申请。</p>
          </section>
          <section class="support-card" aria-labelledby="staff-distribution-heading">
            <header class="support-card-head"><h2 id="staff-distribution-heading">工单状态</h2></header>
            <ul v-if="distribution.length" class="staff-state-list">
              <li v-for="item in distribution" :key="item.label">
                <RouterLink :to="{ path: '/manage/tickets', query: { status: item.label } }">
                  <span>{{ item.label }}</span><strong>{{ item.count }}</strong>
                  <i aria-hidden="true" :style="{ '--state-share': (item.count / tickets.length * 100) + '%' }"></i>
                </RouterLink>
              </li>
            </ul>
            <p v-else class="support-message">暂无可统计的工单。</p>
          </section>
        </aside>
      </div>
    </template>
  </article>
</template>
