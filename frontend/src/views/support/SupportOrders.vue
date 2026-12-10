<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, RouterLink, useRoute, useRouter, type LocationQueryRaw } from 'vue-router'
import type { SupportOrderPage } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import Table from '../../components/tailadmin/ui/table/Table.vue'
import TableBody from '../../components/tailadmin/ui/table/TableBody.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import TableHeader from '../../components/tailadmin/ui/table/TableHeader.vue'
import TableRow from '../../components/tailadmin/ui/table/TableRow.vue'
import StaffLoading from './StaffLoading.vue'
import StaffSelect from './StaffSelect.vue'
import SupportDialog from './SupportDialog.vue'
import SupportOrderRecord from './SupportOrderRecord.vue'
import { restoreTicketListPosition, saveTicketListPosition, useTicketResource } from './ticketQueue'

const route = useRoute()
const router = useRouter()
const filterKeys = ['q', 'buyer', 'status', 'ordered_from', 'ordered_to', 'has_exception', 'has_ticket'] as const
const field = (key: string) => typeof route.query[key] === 'string' ? route.query[key] : ''
const filters = reactive({ q: '', buyer: '', status: 'any', ordered_from: '', ordered_to: '', has_exception: 'any', has_ticket: 'any' })
const statusOptions = [{ value: 'any', label: '全部状态' },
  ...['待发货', '运输中', '派送中', '待取件', '已签收', '运输异常'].map(value => ({ value, label: value }))]
const yesNoOptions = [{ value: 'any', label: '全部' }, { value: 'true', label: '有' }, { value: 'false', label: '无' }]
const columns = ['订单号／运单号', '商品', '买家（脱敏）', '下单日期', '包裹', '物流状态', '工单', '操作']
const selectKeys = new Set(['status', 'has_exception', 'has_ticket'])
const filterError = ref('')
const preview = ref<string>()
const pageNumber = computed(() => /^[1-9]\d{0,5}$/.test(field('page')) ? Number(field('page')) : 1)
const endpoint = computed(() => {
  const params = new URLSearchParams({ page: String(pageNumber.value) })
  for (const key of filterKeys) {
    const value = field(key)
    if (value) params.set(key, value)
  }
  return '/support/orders?' + params
})
const { data, responseFor, loading, error, load } = useTicketResource<SupportOrderPage>(() => endpoint.value, '订单列表读取失败。')
const result = computed(() => endpoint.value === responseFor.value ? data.value : undefined)
const totalPages = computed(() => Math.max(1, Math.ceil((result.value?.total ?? 0) / (result.value?.page_size ?? 20))))
const hasFilters = computed(() => filterKeys.some(key => Boolean(field(key))))

function submitFilters() {
  filterError.value = ''
  if (filters.ordered_from && filters.ordered_to && filters.ordered_from > filters.ordered_to) {
    filterError.value = '开始日期必须早于或等于结束日期。'
    return
  }
  const query: LocationQueryRaw = {}
  for (const key of filterKeys) {
    const value = filters[key].trim()
    if (value && !(selectKeys.has(key) && value === 'any')) query[key] = value
  }
  void router.replace({ query })
}

function setPage(page: number) {
  return router.replace({ query: { ...route.query, page: page === 1 ? undefined : page } })
}

function clearFilters() {
  for (const key of filterKeys) filters[key] = selectKeys.has(key) ? 'any' : ''
  submitFilters()
}

watch(() => route.fullPath, () => {
  if (route.path !== '/manage/orders') return
  for (const key of filterKeys) filters[key] = field(key) || (selectKeys.has(key) ? 'any' : '')
}, { immediate: true })
watch(result, async page => {
  if (!page || route.path !== '/manage/orders') return
  if (page.page !== pageNumber.value) {
    await setPage(page.page)
    return
  }
  await nextTick()
  restoreTicketListPosition(route.fullPath)
})
onBeforeRouteLeave(to => {
  if (to.path.startsWith('/manage/orders/')) saveTicketListPosition(route.fullPath)
})
</script>

<template>
  <div class="support-page">
    <header class="support-page-head">
      <div><h1>订单查询</h1><p>按订单号或运单号查找订单，查看包裹和关联工单。</p></div>
      <Button type="button" variant="outline" :disabled="loading" @click="load">刷新列表</Button>
    </header>
    <section class="support-card" aria-label="订单列表">
      <form class="order-filters" @submit.prevent="submitFilters">
        <label class="order-keyword">订单号、运单号或商品
          <input v-model="filters.q" type="search" maxlength="100" placeholder="例如 PE-1002">
        </label>
        <label>买家（脱敏）<input v-model="filters.buyer" type="search" maxlength="80" placeholder="例如 林**"></label>
        <StaffSelect v-model="filters.status" label="物流状态" :options="statusOptions" />
        <label>下单起始日期<input v-model="filters.ordered_from" type="date"></label>
        <label>下单截止日期<input v-model="filters.ordered_to" type="date"></label>
        <StaffSelect v-model="filters.has_exception" label="运输异常" :options="yesNoOptions" />
        <StaffSelect v-model="filters.has_ticket" label="关联工单" :options="yesNoOptions" />
        <div class="order-filter-actions">
          <Button type="submit">查询</Button>
          <Button type="button" variant="outline" @click="clearFilters">清除筛选</Button>
        </div>
        <p v-if="filterError" class="error order-filter-error" role="alert">{{ filterError }}</p>
      </form>
      <StaffLoading v-if="loading && !result" label="正在查询订单…" />
      <p v-if="error" class="support-message error" role="alert">{{ error }}</p>
      <div v-if="result" :aria-busy="loading">
        <p class="support-message muted" aria-live="polite">共 {{ result.total }} 张订单</p>
        <p v-if="!result.items.length" class="support-message">{{ hasFilters ? '没有符合筛选条件的订单。' : '暂无订单。' }}</p>
        <div v-else class="order-table-scroll" tabindex="0" aria-label="订单结果表格">
          <Table class="support-data-table order-data-table" aria-label="订单查询结果">
            <TableHeader class="border-y border-gray-100">
              <TableRow><TableCell v-for="column in columns" :key="column" is-header scope="col">{{ column }}</TableCell></TableRow>
            </TableHeader>
            <TableBody class="divide-y divide-gray-100">
              <TableRow v-for="order in result.items" :key="order.number">
                <TableCell is-header scope="row">
                  <RouterLink class="staff-ticket-title" :to="{ path: '/manage/orders/' + encodeURIComponent(order.number), query: route.query }">
                    {{ order.number }}
                  </RouterLink>
                  <small class="staff-ticket-index">{{ order.tracking_number || '暂无运单' }}</small>
                </TableCell>
                <TableCell>{{ order.product }}</TableCell>
                <TableCell>{{ order.buyer_label }}</TableCell>
                <TableCell>{{ order.ordered_on }}</TableCell>
                <TableCell>{{ order.package_count }}</TableCell>
                <TableCell><span class="ticket-badge" :data-tone="order.has_exception ? 'amber' : order.status === '已签收' ? 'green' : 'blue'">
                  {{ order.status }}
                </span></TableCell>
                <TableCell>{{ order.ticket_count }}</TableCell>
                <TableCell class="order-actions">
                  <Button type="button" variant="outline" size="sm" :aria-label="'预览订单 ' + order.number"
                    @click="preview = order.number">快速预览</Button>
                </TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </div>
        <nav v-if="totalPages > 1" class="order-pagination" aria-label="订单分页">
          <Button type="button" variant="outline" size="sm" :disabled="loading || result.page <= 1"
            @click="setPage(result.page - 1)">上一页</Button>
          <span>第 {{ result.page }} / {{ totalPages }} 页</span>
          <Button type="button" variant="outline" size="sm" :disabled="loading || result.page >= totalPages"
            @click="setPage(result.page + 1)">下一页</Button>
        </nav>
      </div>
    </section>
    <SupportDialog v-if="preview" drawer :title="'订单 ' + preview" description="订单快速预览" @close="preview = undefined">
      <SupportOrderRecord :number="preview" compact />
      <template #actions>
        <Button :as="RouterLink" :to="{ path: '/manage/orders/' + encodeURIComponent(preview), query: route.query }">查看完整详情</Button>
      </template>
    </SupportDialog>
  </div>
</template>

<style scoped>
.order-filters { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 144px), 1fr));
  align-items: end; gap: 12px; padding: 16px; background: #f7f9fc; border-bottom: 1px solid var(--staff-line); }
.order-filters label { min-width: 0; color: var(--staff-muted); font-size: 13px; }
.order-filters input { display: block; width: 100%; min-width: 0; min-height: 42px; margin-top: 5px; }
.order-filter-actions, .order-pagination { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.order-filter-error { grid-column: 1 / -1; margin: 0; }
.order-table-scroll { max-width: 100%; overflow-x: auto; }
.order-data-table { min-width: 800px; }
.order-actions { position: sticky; inset-inline-end: 0; background: white; }
.order-pagination { justify-content: end; padding: 12px 16px; }
@media (min-width: 720px) { .order-keyword { grid-column: span 2; } }
</style>
