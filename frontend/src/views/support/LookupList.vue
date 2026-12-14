<script setup lang="ts" generic="Row">
import { computed, nextTick, onScopeDispose, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { PopoverRoot, PopoverTrigger, PopoverContent } from 'reka-ui'
import DeskIcon from './DeskIcon.vue'
import DeskSpinner from './DeskSpinner.vue'
import StaffSelect from './StaffSelect.vue'
import ShippingDot from './ShippingDot.vue'
import { useDeskRefresh } from './useDeskRefresh'
import { restoreTicketListPosition, saveTicketListPosition, useTicketResource } from './ticketQueue'
import './inbox.css'
import './lookup.css'

interface Page<T> { items: T[]; page: number; page_size: number; total: number }
const props = defineProps<{ kind: 'orders' | 'parcels'; columns: string[] }>()
const orders = props.kind === 'orders'
const title = orders ? '订单' : '物流'
const path = '/manage/' + props.kind
const route = useRoute()
const router = useRouter()
const field = (key: string) => typeof route.query[key] === 'string' ? route.query[key] : ''
const searchHint = orders ? '搜索订单号、运单号或商品' : '搜索运单号或订单号'
const states = ['待发货', ...(orders ? [] : ['已揽收']), '运输中', '派送中', '待取件', '已签收', '运输异常',
  ...(orders ? ['各包裹状态不同'] : [])]
const statuses = [{ value: 'any', label: '全部状态' }, ...states.map(value => ({ value, label: value }))]
const [party, from, to, exception] = orders
  ? ['buyer','ordered_from','ordered_to','has_exception'] : ['carrier','from','to','exception']
const binary = [{ value:'any', label:'全部' }, { value:'true', label:'有' }, { value:'false', label:'无' }]
const alerts = orders ? binary : [
  { value:'any', label:'全部' }, { value:'carrier', label:'承运方标记异常' }, { value:'stalled', label:'疑似停滞' },
  { value:'conflict', label:'状态与扫描不一致' }, { value:'proof', label:'签收凭证待核对' },
  { value:'dispute', label:'有未结束争议' },
]
const dateName = orders ? '下单' : '更新'
const labels: Record<string,string> = {
  [party]: orders ? '买家（脱敏）' : '承运商', [from]: dateName + '起始日期', [to]: dateName + '截止日期',
  [exception]: orders ? '运输异常' : '异常类型', has_ticket: '关联工单',
}
const keys = Object.keys(labels)
const applied = computed(() => keys.filter(key => field(key)))
const draft = reactive<Record<string,string>>({})
const open = ref(false)
const invalid = ref('')
const query = ref(field('q'))
const pageOptions = [10, 20, 50].map(value => ({ value, label: value + ' 条／页' }))
const pageSize = computed(() => pageOptions.find(o => o.value === Number(field('page_size')))?.value ?? 10)
const page = computed(() => /^[1-9]\d{0,5}$/.test(field('page')) ? Number(field('page')) : 1)
const endpoint = computed(() => {
  const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) })
  for (const key of ['q', 'status', ...applied.value]) {
    const value = field(key)
    if (!value) continue
    // Parcel updates use instants, while order dates are calendar dates.
    if (!orders && (key === from || key === to)) {
      const date = new Date(value + (key === from ? 'T00:00:00' : 'T23:59:59'))
      if (Number.isFinite(date.getTime())) params.set('updated_' + key, date.toISOString())
    } else params.set(key, value)
  }
  return '/support/' + props.kind + '?' + params
})
const { data, responseFor, loading, error, load } = useTicketResource<Page<Row>>(() => endpoint.value)
const result = computed(() => responseFor.value === endpoint.value ? data.value : undefined)
const pages = computed(() => result.value ? Math.ceil(result.value.total / result.value.page_size) : 0)
const { refreshing, refresh } = useDeskRefresh(load, () => loading.value)
let timer: ReturnType<typeof setTimeout>
function change(fields: Record<string,string | undefined> = {}) {
  clearTimeout(timer)
  void router.replace({query:{...route.query, page:undefined, q:query.value.trim() || undefined, ...fields}})
}
function search() {
  if (query.value.trim() !== field('q')) change()
}
watch(query, () => {
  clearTimeout(timer)
  if (query.value.trim() !== field('q')) timer = setTimeout(search, 280)
})
watch(() => route.query.q, () => { if (route.path === path) query.value = field('q') })
function restoreFilters() {
  invalid.value = ''
  for (const key of keys) draft[key] = field(key) || ([exception,'has_ticket'].includes(key) ? 'any' : '')
}
watch(open, visible => { if (visible) restoreFilters() }, {flush:'sync'})
function apply() {
  if (draft[to] && draft[from] > draft[to]) {
    invalid.value = '起始日期不能晚于截止日期。'
    return
  }
  change(Object.fromEntries(keys.map(key => [key, draft[key] === 'any' && key !== party ? undefined : draft[key].trim() || undefined])))
  open.value = false
}
function reset() {
  clearTimeout(timer)
  open.value = false
  query.value = ''
  void router.replace({query:{ page_size: field('page_size') || undefined }})
}
function description(key: string) {
  const options = key === exception ? alerts : key === 'has_ticket' ? binary : []
  return labels[key] + ' · ' + (options.find(o => o.value === field(key))?.label ?? field(key))
}
function jump(value: number) {
  return router.replace({query:{...route.query,page:value === 1 ? undefined : value}})
}
watch(result, async value => {
  if (!value || route.path !== path) return
  if (value.page !== page.value) return jump(value.page)
  await nextTick()
  restoreTicketListPosition(route.fullPath)
})
onBeforeRouteLeave(() => {
  clearTimeout(timer)
  saveTicketListPosition(route.fullPath)
})
onScopeDispose(() => clearTimeout(timer))
</script>

<template>
  <section class="inbox lookup">
    <header class="inbox-head">
      <h1>{{ title }}</h1>
      <button class="square" :title="'刷新'+title" :disabled="loading || refreshing" @click="refresh"><DeskIcon name="refresh" /></button>
    </header>
    <div class="inbox-tools">
      <form class="desk-search" role="search" @submit.prevent="search">
        <button title="搜索"><DeskIcon name="search" /></button>
        <input v-model="query" type="search" maxlength="100" :aria-label="searchHint" :placeholder="searchHint">
      </form>
      <StaffSelect :model-value="field('status') || 'any'" label="物流状态" :options="statuses"
        @update:model-value="value => change({status:value === 'any' ? undefined : value})">
        <template #prefix="{value}"><ShippingDot :status="value" /></template>
      </StaffSelect>
      <PopoverRoot v-model:open="open">
        <PopoverTrigger class="tool"><DeskIcon name="filter" />筛选<span v-if="applied.length">{{ applied.length }}</span></PopoverTrigger>
        <PopoverContent class="desk-pop inbox-filters lookup-options" align="end" :side-offset="8" :collision-padding="12" :aria-label="'筛选'+title">
          <form @submit.prevent="apply">
            <header><strong>筛选{{ title }}</strong><button type="button" class="square" title="关闭筛选" @click="open = false"><DeskIcon name="close" /></button></header>
            <label>{{ labels[party] }}<input v-model="draft[party]" type="search" :maxlength="orders ? 80 : 60"></label>
            <div class="filter-fields">
              <label v-for="key in [from,to]" :key="key">{{ labels[key] }}<input v-model="draft[key]" type="date"></label>
              <StaffSelect v-model="draft[exception]" :label="labels[exception]" :options="alerts" />
              <StaffSelect v-model="draft.has_ticket" label="关联工单" :options="binary" />
            </div>
            <p v-if="invalid" role="alert" class="error">{{ invalid }}</p>
            <footer><button type="button" @click="reset">重置</button><button class="apply">应用筛选</button></footer>
          </form>
        </PopoverContent>
      </PopoverRoot>
    </div>
    <div v-if="applied.length || field('q') || field('status')" class="applied">
      <button v-for="key in applied" :key="key" @click="change({[key]:undefined})">{{ description(key) }} <DeskIcon name="close" /></button>
      <button @click="reset">清除筛选</button>
    </div>
    <DeskSpinner v-if="refreshing || (!result && loading)" />
    <p v-else-if="error" role="alert" class="error">{{ error }} <button @click="load">重试</button></p>
    <template v-else-if="result">
      <table v-if="result.items.length" :aria-label="title+'查询结果'" class="lookup-table">
        <thead><tr><th v-for="label in columns" :key="label" scope="col">{{ label }}</th></tr></thead>
        <tbody><slot :items="result.items" /></tbody>
      </table>
      <p v-else class="lookup-empty">没有符合条件的{{ orders ? '订单' : '运单' }}</p>
      <footer class="inbox-pages">
        <span aria-live="polite">共 {{ result.total }} {{ orders ? '张订单' : '件包裹' }}</span>
        <template v-if="result.total">
          <StaffSelect :model-value="pageSize" label="每页数量" :options="pageOptions"
            @update:model-value="value => change({ page_size: String(value) })" />
          <button class="square" title="上一页" :disabled="result.page <= 1" @click="jump(result.page - 1)"><DeskIcon name="left" /></button>
          {{ result.page }} / {{ pages }}
          <button class="square" title="下一页" :disabled="result.page >= pages" @click="jump(result.page + 1)"><DeskIcon name="right" /></button>
        </template>
      </footer>
    </template>
  </section>
</template>
