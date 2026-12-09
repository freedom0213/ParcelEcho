<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import TicketTable from './TicketTable.vue'
import StaffLoading from './StaffLoading.vue'
import { compareTickets, needsSupport, ticketStatuses, useTicketQueue } from './ticketQueue'

const route = useRoute()
const router = useRouter()
const { tickets, loading, error, load } = useTicketQueue()
const query = computed(() => typeof route.query.q === 'string' ? route.query.q : '')
const status = computed(() => typeof route.query.status === 'string' ? route.query.status : '')
const search = ref(query.value)
const filters = computed(() => Array.from(new Set([
  '待领取', '待处理', '待跟进', ...ticketStatuses.map(item => item.label), ...tickets.value.map(ticket => ticket.status),
])))
const matching = computed(() => {
  const needle = query.value.trim().toLowerCase().replace(/^#/, '')
  return tickets.value.filter(ticket => {
    const matchesStatus = status.value === '待领取' ? ticket.can_claim
      : status.value === '待处理' ? needsSupport(ticket)
      : status.value === '待跟进' ? ticket.pending_follow_up_count > 0
      : !status.value || ticket.status === status.value
    return matchesStatus && (!needle || String(ticket.id).includes(needle)
      || ticket.order_number.toLowerCase().includes(needle) || ticket.title.toLowerCase().includes(needle))
  }).sort(compareTickets)
})

function updateFilters(nextStatus: string, nextQuery: string) {
  return router.replace({ query: { status: nextStatus || undefined, q: nextQuery.trim() || undefined } })
}

watch(query, value => { search.value = value })
watch(loading, async busy => {
  const position = window.history.state?.ticketListScroll
  if (busy || error.value || typeof position !== 'number') return
  window.history.replaceState({ ...window.history.state, ticketListScroll: undefined }, '')
  await nextTick()
  window.scrollTo({ top: position })
})
onBeforeRouteLeave(() => {
  window.history.replaceState({ ...window.history.state, ticketListScroll: window.scrollY }, '')
})
</script>

<template>
  <div class="support-page">
    <header class="support-page-head">
      <div><h1>工单管理</h1><p>查找工单、核对材料并推进处理。</p></div>
      <Button variant="outline" :disabled="loading" @click="load">刷新列表</Button>
    </header>
    <section class="support-card support-queue" aria-label="工单列表">
      <div class="support-table-tools">
        <div class="support-filters" role="group" aria-label="筛选工单">
          <Button v-for="filter in ['', ...filters]" :key="filter" size="sm"
            :variant="status === filter ? 'default' : 'outline'" :aria-pressed="status === filter"
            @click="updateFilters(filter, query)">{{ filter || '全部' }}</Button>
        </div>
      </div>
      <div class="support-table-tools support-query-row">
        <form class="support-search" @submit.prevent="updateFilters(status, search)">
          <input v-model="search" type="search" aria-label="工单号、订单号或标题" placeholder="搜索工单号、订单号或标题"
            @search="search === '' && updateFilters(status, '')">
          <Button type="submit" variant="outline">搜索</Button>
        </form>
        <p v-if="!loading && !error" class="support-table-count" aria-live="polite">
          {{ matching.length }} / {{ tickets.length }} 张工单
        </p>
      </div>
      <StaffLoading v-if="loading" label="正在加载工单…" />
      <p v-else-if="error" class="support-message error" role="alert">{{ error }}</p>
      <template v-else>
        <TicketTable v-if="matching.length" :tickets="matching" />
        <div v-else class="support-message">
          <p>{{ status || query ? '没有匹配的工单。' : '目前还没有工单。' }}</p>
          <Button v-if="status || query" variant="outline" @click="updateFilters('', '')">清除筛选</Button>
        </div>
      </template>
    </section>
  </div>
</template>
