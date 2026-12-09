<script setup lang="ts">
import { computed, ref } from 'vue'
import { account, ticketTime, type TicketQueuePage, type TicketWorkbench } from '../../api/client'
import TicketIcon from '../../components/tailadmin/TicketIcon.vue'
import TimeIcon from '../../components/tailadmin/TimeIcon.vue'
import PageIcon from '../../components/tailadmin/PageIcon.vue'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import TicketTable from './TicketTable.vue'
import StaffLoading from './StaffLoading.vue'
import { useTicketResource } from './ticketQueue'

const admin = computed(() => account.value?.role === 'admin')
const queue = ref<'active' | 'follow_up' | 'attention' | 'mine_active'>('active')
const listQuery = computed(() => queue.value === 'mine_active'
  ? { queue: 'active', assignee: 'me' } : { queue: queue.value })
const { data: workbench, loading, error, load } = useTicketResource<TicketWorkbench>(() => '/support/ticket-workbench')
const tasks = useTicketResource<TicketQueuePage>(() => '/support/ticket-queue?' + new URLSearchParams(
  queue.value === 'mine_active' ? { queue: 'active', assignee: 'me', page_size: '6' } : { queue: queue.value, page_size: '6' },
))
const tabs = computed(() => [
  { key: 'active', label: admin.value ? '全局待处理' : '我的待处理' },
  { key: 'follow_up', label: '待跟进' },
  { key: 'attention', label: '买家反馈与重开' },
  ...(admin.value ? [{ key: 'mine_active', label: '我的待处理' }] as const : []),
] as const)
const metrics = computed(() => [
  { key: 'claim', title: '公共待领取', icon: TicketIcon, color: 'neutral' },
  { key: 'active', title: admin.value ? '全局待处理' : '我的待处理', icon: TimeIcon, color: 'blue' },
  { key: 'follow_up', title: admin.value ? '全局待跟进' : '我的待跟进', icon: PageIcon, color: 'amber' },
  { key: 'attention', title: '买家反馈与重开', icon: TicketIcon, color: 'blue' },
  { key: admin.value ? 'mine_active' : 'waiting', title: admin.value ? '我的待处理' : '等待买家确认', icon: TimeIcon, color: 'neutral' },
  { key: 'resolved_today', title: '今日已解决', icon: PageIcon, color: 'neutral' },
] as const)
const date = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'long', timeZone: 'Asia/Shanghai' }).format(new Date())
</script>

<template>
  <article class="support-page staff-workbench">
    <header class="staff-workbench-head">
      <div>
        <p class="staff-workbench-date">{{ date }} · {{ admin ? '管理员' : '普通客服' }}</p>
        <h1>工作台</h1>
        <p>{{ account?.display_name }}，{{ admin ? '查看全局工单并安排处理。' : '查看你的待处理任务或领取新工单。' }}</p>
      </div>
      <RouterLink class="support-button" to="/manage/tickets">进入工单管理 <span aria-hidden="true">→</span></RouterLink>
    </header>
    <StaffLoading v-if="loading && !workbench" label="正在加载工作台…" />
    <div v-if="error" class="support-card support-message" role="alert">
      <p>{{ error }}</p><Button variant="outline" @click="load">重新加载</Button>
    </div>
    <template v-if="workbench">
      <div class="staff-dashboard-metrics" aria-label="工单概况" :aria-busy="loading">
        <RouterLink v-for="metric in metrics" :key="metric.key" class="staff-metric" :data-tone="metric.color"
          :to="{ path: '/manage/tickets', query: metric.key === 'mine_active' ? { queue: 'active', assignee: 'me' } : { queue: metric.key } }">
          <div><span>{{ metric.title }}</span><strong>{{ workbench.counts[metric.key] }}</strong></div>
          <component :is="metric.icon" aria-hidden="true" />
        </RouterLink>
      </div>
      <div class="staff-workbench-grid">
        <section class="support-card staff-queue-pane" aria-labelledby="staff-queue-heading" :aria-busy="tasks.loading.value">
          <header class="support-card-head task-heading">
            <h2 id="staff-queue-heading">处理队列</h2>
            <RouterLink :to="{ path: '/manage/tickets', query: listQuery }">查看完整队列</RouterLink>
          </header>
          <div class="staff-ticket-tabs staff-queue-tabs" role="group" aria-label="选择工作台队列">
            <button v-for="tab in tabs" :key="tab.key" type="button" :aria-pressed="queue === tab.key" @click="queue = tab.key">
              {{ tab.label }} <span>{{ workbench.counts[tab.key] }}</span>
            </button>
          </div>
          <p class="task-sort muted">优先处理重开申请、买家新反馈和待跟进工单。同类任务按优先级和等待时间排列。</p>
          <p v-if="tasks.error.value" class="support-message error" role="alert">{{ tasks.error.value }}</p>
          <StaffLoading v-if="tasks.loading.value && !tasks.data.value" label="正在加载队列…" />
          <TicketTable v-if="tasks.data.value" :tickets="tasks.data.value.items" :return-query="listQuery" compact
            empty-message="当前队列暂无工单。" />
        </section>
        <aside class="staff-workbench-aside">
          <section class="support-card" aria-labelledby="staff-attention-heading">
            <header class="support-card-head"><h2 id="staff-attention-heading">需要关注</h2><span>{{ workbench.counts.attention }}</span></header>
            <ul v-if="workbench.attention.length" class="staff-attention-list">
              <li v-for="ticket in workbench.attention" :key="ticket.id">
                <RouterLink :to="{ path: '/manage/tickets/' + ticket.id, query: { queue: 'attention' } }">
                  <strong>{{ ticket.title }}</strong>
                  <small>{{ ticket.reopen_pending ? '待审核重开' : '买家已补充' }} · #{{ ticket.id }}</small>
                </RouterLink>
              </li>
            </ul>
            <p v-else class="support-message">暂无买家补充或待审核的重开申请。</p>
          </section>
          <section class="support-card" aria-labelledby="staff-follow-up-heading">
            <header class="support-card-head"><h2 id="staff-follow-up-heading">近期跟进</h2></header>
            <ul v-if="workbench.follow_ups.length" class="staff-attention-list">
              <li v-for="ticket in workbench.follow_ups" :key="ticket.id">
                <RouterLink :to="{ path: '/manage/tickets/' + ticket.id, query: { queue: 'follow_up' } }">
                  <strong>{{ ticket.title }}</strong>
                  <small>{{ ticket.pending_follow_up_count }} 条待跟进 · {{ ticket.assignee?.display_name ?? '未分配' }}</small>
                </RouterLink>
              </li>
            </ul>
            <p v-else class="support-message">暂无待跟进事项。</p>
          </section>
          <section v-if="admin" class="support-card" aria-labelledby="staff-assignment-heading">
            <header class="support-card-head"><h2 id="staff-assignment-heading">近期分派</h2></header>
            <ul v-if="workbench.recent_assignments.length" class="staff-attention-list">
              <li v-for="item in workbench.recent_assignments" :key="item.ticket_id + ':' + item.occurred_at">
                <RouterLink :to="'/manage/tickets/' + item.ticket_id">
                  <strong>{{ item.title }}</strong>
                  <small>{{ item.action === 'transfer' ? '转派给' : '分配给' }} {{ item.assignee }} · {{ ticketTime(item.occurred_at) }}</small>
                </RouterLink>
              </li>
            </ul>
            <p v-else class="support-message">暂无分派记录。</p>
          </section>
        </aside>
      </div>
    </template>
  </article>
</template>

<style scoped>
.task-heading { display: flex; justify-content: space-between; gap: 12px; align-items: baseline; }
.task-heading a { font-size: 13px; }
.task-sort { padding: 8px 16px; margin: 0; font-size: 13px; }
</style>
