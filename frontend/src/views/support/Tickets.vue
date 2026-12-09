<script setup lang="ts">
import { computed, nextTick, onMounted, onScopeDispose, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter, type LocationQueryRaw } from 'vue-router'
import { account, api, type TicketQueuePage, type TicketStaff } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import TicketTable from './TicketTable.vue'
import StaffLoading from './StaffLoading.vue'
import StaffSelect from './StaffSelect.vue'
import { restoreTicketListPosition, saveTicketListPosition, ticketStatuses, useTicketResource } from './ticketQueue'

const route = useRoute()
const router = useRouter()
const queues = [
  ['claim', '待领取'], ['mine', '我的工单'], ['follow_up', '待跟进'], ['all', '全部工单'],
  ['feedback', '买家新反馈'], ['reopen', '重开申请'],
] as const
const otherQueues = { active: '待处理', attention: '买家反馈与重开', waiting: '待买家确认', resolved_today: '今日已解决' }
const validQueues = new Set([...queues.map(([value]) => value), ...Object.keys(otherQueues)])
const legacyQueues = { 待领取: 'claim', 待处理: 'active', 待跟进: 'follow_up' }
const sortOptions = [
  { value: 'task', label: '按任务优先' }, { value: 'updated_desc', label: '最近更新优先' },
  { value: 'created_desc', label: '最新创建优先' }, { value: 'created_asc', label: '最早创建优先' },
  { value: 'priority', label: '高优先级在前' },
]
const pageOptions = [10, 20, 50].map(value => ({ value, label: `${value} 条／页` }))
const textFields = [
  { key: 'ticket_id', label: '工单号', max: 18 }, { key: 'order', label: '订单号', max: 64 },
  { key: 'tracking', label: '运单号', max: 64 }, { key: 'title', label: '问题标题', max: 80 },
] as const
const dateFields = [
  { key: 'created_from', label: '创建日期从' }, { key: 'created_to', label: '创建日期至' },
  { key: 'updated_from', label: '更新日期从' }, { key: 'updated_to', label: '更新日期至' },
] as const
const staff = ref<TicketStaff[]>([])
const staffError = ref(false)
const options = (first: string, values: readonly (string | readonly [string, string])[]) => [
  { value: 'all_values', label: first },
  ...values.map(value => typeof value === 'string' ? { value, label: value } : { value: value[0], label: value[1] }),
]
const selectFields = computed(() => [
  { key: 'status', label: '业务状态', options: options('全部状态', ticketStatuses.map(item => item.label)) },
  { key: 'issue_type', label: '问题类型', options: options('全部类型', ['签收核实', '物流异常', '包裹破损', '订单问题', '其他订单问题']) },
  { key: 'source', label: '创建来源', options: options('全部来源', [['buyer', '买家创建'], ['assistant', 'AI 协助创建'], ['legacy', '历史工单']]) },
  { key: 'investigation', label: 'AI 调查', options: options('全部调查记录', [['none', '未调查'], ['recorded', '有调查记录'], ['failed', '调查失败']]) },
  { key: 'assignee', label: '负责人', options: options('全部负责人', [['me', '本人'], ['unassigned', '未分配'],
    ...staff.value.map(item => [String(item.id), `${item.display_name} · #${item.id}`] as const)]) },
  { key: 'priority', label: '优先级', options: options('全部优先级', ['高', '普通', '低']) },
  { key: 'has_follow_up', label: '待跟进事项', options: options('全部跟进情况', [['true', '有待跟进'], ['false', '无待跟进']]) },
])
const filterKeys = [...textFields.map(field => field.key), ...dateFields.map(field => field.key), ...selectFields.value.map(field => field.key)]
const form = reactive<Record<string, string>>(Object.fromEntries(filterKeys.map(key => [key, ''])))
const fieldValue = (field: string) => typeof route.query[field] === 'string' ? route.query[field] as string : ''
const oldQueue = computed(() => legacyQueues[fieldValue('status') as keyof typeof legacyQueues])
const queue = computed(() => validQueues.has(fieldValue('queue')) ? fieldValue('queue') : oldQueue.value || 'all')
const sort = computed(() => sortOptions.some(option => option.value === fieldValue('sort')) ? fieldValue('sort') : 'task')
const requestedPage = computed(() => /^\d{1,6}$/.test(fieldValue('page')) ? Math.max(1, Number(fieldValue('page'))) : 1)
const pageSize = computed(() => pageOptions.some(item => item.value === Number(fieldValue('page_size')))
  ? Number(fieldValue('page_size')) : 20)
const keyword = ref(fieldValue('q'))
const extraFilters = computed(() => filterKeys.filter(key => fieldValue(key) && !(key === 'status' && oldQueue.value)))
const filterOpen = ref(extraFilters.value.length > 0)
const filterError = ref('')
const namedQueue = computed(() => otherQueues[queue.value as keyof typeof otherQueues])
const endpoint = computed(() => {
  const params = new URLSearchParams({
    queue: queue.value, sort: sort.value, page: String(requestedPage.value), page_size: String(pageSize.value),
  })
  if (fieldValue('q')) params.set('q', fieldValue('q').slice(0, 100))
  extraFilters.value.forEach(key => params.set(key, fieldValue(key)))
  return '/support/ticket-queue?' + params
})
const { data, responseFor, loading, error, load } = useTicketResource<TicketQueuePage>(() => endpoint.value)
const pages = computed(() => data.value ? Math.max(1, Math.ceil(data.value.total / data.value.page_size)) : 1)
let debounce: ReturnType<typeof setTimeout> | undefined

function updateQuery(changes: LocationQueryRaw, resetPage = true) {
  const query = { ...route.query, ...(oldQueue.value ? { status: undefined } : {}), queue: queue.value, q: keyword.value.trim() || undefined,
    ...(resetPage ? { page: undefined } : {}), ...changes }
  return router.replace({ query })
}

function submitSearch() {
  clearTimeout(debounce)
  if (keyword.value.trim() !== fieldValue('q')) void updateQuery({ q: keyword.value.trim() || undefined })
}

function applyFilters() {
  filterError.value = ''
  if (form.ticket_id.trim() && !/^[1-9]\d{0,17}$/.test(form.ticket_id.trim())) {
    filterError.value = '请输入有效的工单号。'
    return
  }
  if ((form.created_to && form.created_from > form.created_to) || (form.updated_to && form.updated_from > form.updated_to)) {
    filterError.value = '开始日期必须早于或等于结束日期。'
    return
  }
  clearTimeout(debounce)
  void updateQuery({ ...Object.fromEntries(filterKeys.map(key => [key, form[key].trim() || undefined])),
    q: keyword.value.trim() || undefined })
}

function clearFilters() {
  clearTimeout(debounce)
  filterError.value = ''
  keyword.value = ''
  filterKeys.forEach(key => { form[key] = '' })
  void router.replace({ query: { queue: queue.value } })
}

watch(() => route.fullPath, () => {
  keyword.value = fieldValue('q')
  filterKeys.forEach(key => { form[key] = key === 'status' && oldQueue.value ? '' : fieldValue(key) })
}, { immediate: true })
watch(keyword, value => {
  clearTimeout(debounce)
  if (value.trim() !== fieldValue('q')) debounce = setTimeout(submitSearch, 220)
})
watch(data, async result => {
  if (!result || route.path !== '/manage/tickets' || responseFor.value !== endpoint.value) return
  if (result.page !== requestedPage.value) {
    await updateQuery({ page: result.page === 1 ? undefined : result.page }, false)
    return
  }
  await nextTick()
  restoreTicketListPosition(route.fullPath)
})
onBeforeRouteLeave(to => {
  clearTimeout(debounce)
  if (to.path.startsWith('/manage/tickets/')) saveTicketListPosition(route.fullPath)
})
onScopeDispose(() => clearTimeout(debounce))
onMounted(async () => {
  if (account.value?.role !== 'admin') return
  try { staff.value = await api<TicketStaff[]>('/support/ticket-assignees?include_inactive=true') }
  catch { staffError.value = true }
})
</script>

<template>
  <div class="support-page">
    <header class="support-page-head">
      <div><h1>工单管理</h1><p>按处理任务查找工单，核对材料并推进处理。</p></div>
      <Button variant="outline" :disabled="loading" @click="load">刷新列表</Button>
    </header>
    <section class="support-card support-queue" aria-label="工单列表">
      <div class="support-table-tools queue-tabs" role="group" aria-label="选择工单队列">
        <Button v-for="[value, label] in queues" :key="value" size="sm" :variant="queue === value ? 'default' : 'outline'"
          :aria-pressed="queue === value" @click="updateQuery({ queue: value })">{{ label }}</Button>
        <Button v-if="namedQueue" size="sm" aria-pressed="true" @click="load">{{ namedQueue }}</Button>
      </div>
      <div class="support-table-tools queue-toolbar">
        <form class="support-search" @submit.prevent="submitSearch">
          <input v-model="keyword" type="search" maxlength="100" aria-label="搜索工单号、订单号、运单号或标题"
            placeholder="搜索工单号、订单号、运单号或标题">
          <Button type="submit" variant="outline">搜索</Button>
        </form>
        <Button variant="outline" :aria-expanded="filterOpen" aria-controls="queue-filters" @click="filterOpen = !filterOpen">
          筛选{{ extraFilters.length ? `（${extraFilters.length}）` : '' }}
        </Button>
        <Button v-if="extraFilters.length || fieldValue('q')" variant="outline" @click="clearFilters">清除筛选</Button>
        <div class="queue-order">
          <StaffSelect :model-value="sort" label="排序" :options="sortOptions"
            @update:model-value="value => updateQuery({ sort: value })" />
        </div>
      </div>
      <form v-if="filterOpen" id="queue-filters" class="queue-filter-panel" @submit.prevent="applyFilters">
        <div class="queue-filter-fields">
          <label v-for="field in textFields" :key="field.key">{{ field.label }}
            <input v-model="form[field.key]" :maxlength="field.max" :inputmode="field.key === 'ticket_id' ? 'numeric' : 'text'">
          </label>
          <StaffSelect v-for="field in selectFields" :key="field.key" :model-value="form[field.key] || 'all_values'"
            :label="field.label" :options="field.options"
            @update:model-value="value => form[field.key] = value === 'all_values' ? '' : value" />
          <label v-for="field in dateFields" :key="field.key">{{ field.label }}<input v-model="form[field.key]" type="date"></label>
        </div>
        <p v-if="staffError" class="muted" role="status">未能读取客服名单，仍可筛选本人或未分配。</p>
        <p v-if="filterError" class="error" role="alert">{{ filterError }}</p>
        <Button type="submit" size="sm">应用筛选</Button>
      </form>
      <StaffLoading v-if="loading && !data" label="正在加载工单…" />
      <p v-if="error" class="support-message error" role="alert">{{ error }}</p>
      <div v-if="data" class="queue-results" :aria-busy="loading">
        <div class="queue-result-line">
          <p aria-live="polite">{{ loading ? '正在更新列表…' : `共 ${data.total} 张工单` }}</p>
        </div>
        <TicketTable :tickets="data.items" :empty-message="extraFilters.length || keyword ? '没有匹配的工单。' : '当前队列暂无工单。'" />
        <nav v-if="data.total" class="queue-pagination" aria-label="工单分页">
          <Button size="sm" variant="outline" :disabled="data.page <= 1 || loading"
            @click="updateQuery({ page: data.page - 1 }, false)">上一页</Button>
          <span>第 {{ data.page }} / {{ pages }} 页</span>
          <Button size="sm" variant="outline" :disabled="data.page >= pages || loading"
            @click="updateQuery({ page: data.page + 1 }, false)">下一页</Button>
          <StaffSelect :model-value="pageSize" label="每页数量" :options="pageOptions"
            @update:model-value="value => updateQuery({ page_size: value })" />
        </nav>
      </div>
    </section>
  </div>
</template>

<style scoped>
.queue-tabs { padding-bottom: 4px; }
.queue-toolbar { align-items: end; gap: 10px; }
.queue-toolbar form { flex: 1 1 290px; min-width: min(100%, 240px); margin: 0; }
.queue-toolbar .support-search input { width: 100%; min-width: 0; }
.queue-order { flex: 0 1 170px; min-width: 130px; }
.queue-filter-panel { display: block; margin: 0 16px 12px; padding: 14px; border-radius: 10px; background: #f2f6fb; }
.queue-filter-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 156px), 1fr)); gap: 12px; margin-bottom: 12px; }
.queue-filter-fields label { display: block; min-width: 0; color: #344054; font-size: 14px; }
.queue-filter-fields label input { width: 100%; min-height: 42px; margin-top: 5px; }
.queue-result-line { min-height: 37px; padding: 0 24px; color: var(--staff-muted); font-size: 13px; }
.queue-result-line p { margin: 0; padding: 8px 0; }
.queue-pagination { display: flex; flex-wrap: wrap; align-items: end; justify-content: end; gap: 10px; padding: 12px 16px; }
.queue-pagination span { align-self: end; padding-block: 6px; }
.queue-pagination .staff-select { width: 124px; }
</style>
