<script setup lang="ts">
import { computed } from 'vue'
import PieChartIcon from '../../components/tailadmin/PieChartIcon.vue'
import TicketIcon from '../../components/tailadmin/TicketIcon.vue'
import TimeIcon from '../../components/tailadmin/TimeIcon.vue'
import SupportMetricCard from './SupportMetricCard.vue'
import TicketTable from './TicketTable.vue'
import { compareTickets, needsSupport, ticketStatuses, useTicketQueue } from './ticketQueue'

const { tickets, error, loading, load } = useTicketQueue()
const distribution = computed(() => [
  ...ticketStatuses,
  ...Array.from(new Set(tickets.value.map(ticket => ticket.status)))
    .filter(label => !ticketStatuses.some(status => status.label === label))
    .map(label => ({ label, tone: 'neutral' })),
].map(status => ({
  ...status,
  count: tickets.value.filter(ticket => ticket.status === status.label).length,
})))
const pending = computed(() => tickets.value.filter(needsSupport).sort(compareTickets))
</script>

<template>
  <div class="support-page">
    <header class="support-page-head">
      <h1>工作台</h1>
      <RouterLink class="support-button" to="/manage/tickets">全部工单 <span aria-hidden="true">→</span></RouterLink>
    </header>

    <p v-if="loading" class="support-message" role="status">正在加载工单…</p>
    <div v-else-if="error" class="support-message" role="alert">
      <p>{{ error }}</p><button type="button" @click="load">重新加载</button>
    </div>
    <div v-else class="support-home-grid">
        <section class="support-metrics" aria-label="工单概况">
          <SupportMetricCard title="全部工单" :value="tickets.length" to="/manage/tickets">
            <template #icon><TicketIcon /></template>
          </SupportMetricCard>
          <SupportMetricCard title="待处理工单" :value="pending.length" to="/manage/tickets?status=待处理">
            <template #icon><TimeIcon /></template>
          </SupportMetricCard>
        </section>
        <section class="support-card support-home-distribution">
            <header class="support-card-head">
              <h2>工单状态分布</h2><PieChartIcon aria-hidden="true" />
            </header>
            <template v-if="tickets.length">
              <div class="support-composition" aria-hidden="true">
                <i v-for="status in distribution" :key="status.label" :data-tone="status.tone"
                  :style="{ flexGrow: status.count }" />
              </div>
              <ul class="support-distribution">
                <li v-for="status in distribution" :key="status.label">
                  <RouterLink class="support-button small" :to="{ path: '/manage/tickets', query: { status: status.label } }">
                    <i class="status-dot" :data-tone="status.tone" /><span>{{ status.label }}</span><strong>{{ status.count }}</strong>
                  </RouterLink>
                </li>
              </ul>
            </template>
            <p v-else class="support-message">暂无可统计的工单。</p>
        </section>
        <section class="support-card support-home-queue">
          <header class="support-card-head">
            <h2>待处理工单</h2>
            <RouterLink class="support-button" to="/manage/tickets?status=待处理">查看全部待办</RouterLink>
          </header>
          <TicketTable v-if="pending.length" :tickets="pending.slice(0, 6)" />
          <p v-else class="support-message">当前没有待处理工单。</p>
        </section>
        <nav class="support-quick" aria-label="快捷入口">
          <RouterLink class="support-button" to="/manage/assistant">查看 AI 调查 <span aria-hidden="true">→</span></RouterLink>
          <RouterLink class="support-button" to="/manage/guide">使用必看 <span aria-hidden="true">→</span></RouterLink>
          <RouterLink class="support-button" to="/manage/about">客服端介绍 <span aria-hidden="true">→</span></RouterLink>
        </nav>
    </div>
  </div>
</template>
