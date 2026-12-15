<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, money, type Order, type ParcelChoice } from '../../api/client'
import BuyerIcon from './BuyerIcon.vue'
import BuyerProduct from './BuyerProduct.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'
import { shipmentTone } from './shipmentStatus'
const orders = ref<Order[]>([])
const parcels = ref<Record<string, ParcelChoice[]>>({})
const loading = ref(true), partial = ref(false)
const error = ref(''), query = ref(''), status = ref('')
const rows = computed(() => [...orders.value].sort((a,b) => b.ordered_on.localeCompare(a.ordered_on)))
const statuses = computed(() => [...new Set(rows.value.map(row => row.status))])
const filtered = computed(() => {
  const term = query.value.trim().toLowerCase()
  return rows.value.filter(row => (!status.value || row.status === status.value)
    && [row.product,row.number,row.tracking_number ?? '', ...(parcels.value[row.number] ?? []).map(s => s.tracking_number)]
      .some(v => v.toLowerCase().includes(term)))
})
async function load() {
  loading.value = true
  error.value = ''
  partial.value = false
  try {
    orders.value = await api<Order[]>('/orders')
    const results = await Promise.allSettled(orders.value.map(async row => [
      row.number, await api<ParcelChoice[]>('/orders/' + encodeURIComponent(row.number) + '/parcels'),
    ] as const))
    parcels.value = Object.fromEntries(results.flatMap(r => r.status === 'fulfilled' ? [r.value] : []))
    partial.value = results.some(r => r.status === 'rejected')
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '无法读取订单' }
  finally { loading.value = false }
}
onMounted(load)
</script>
<template>
  <BuyerWorkspace title="订单管理" description="搜索商品或单号，查看关联包裹与售后服务。" eyebrow="我的订单">
    <div class="buyer-list-head">
      <div class="buyer-tabs" aria-label="筛选订单状态"><button :aria-pressed="!status" @click="status = ''">全部</button><button v-for="item in statuses" :key="item" :aria-pressed="status === item" @click="status = item">{{ item }}</button></div>
      <label class="buyer-search"><BuyerIcon name="search" /><input v-model="query" type="search" aria-label="搜索订单" placeholder="商品名称、订单号或运单号"></label>
    </div>
    <p v-if="loading" class="buyer-state" role="status">正在读取订单…</p>
    <p v-else-if="error" class="buyer-state" role="alert">{{ error }} <button class="buyer-button" @click="load">重试</button></p>
    <p v-else-if="!orders.length" class="buyer-state">当前账号暂无订单。</p>
    <div v-else-if="!filtered.length" class="buyer-state">没有符合条件的订单。 <button class="buyer-button" @click="query = ''; status = ''">清除筛选</button></div>
    <template v-else>
      <p v-if="partial" class="buyer-state" role="status">部分运单暂不可读。 <button class="buyer-button" @click="load">重试</button></p>
      <div class="buyer-order-list">
        <div class="buyer-order-header"><span>商品与订单号</span><span>下单日期</span><span>实付</span><span>状态</span><span></span></div>
        <RouterLink v-for="row in filtered" :key="row.number" class="buyer-order-row" :to="'/buyer/orders/' + encodeURIComponent(row.number)">
          <span class="buyer-order-object"><BuyerProduct :product="row.product" /><span><b>{{ row.product }}</b><small>{{ row.number }}<template v-if="parcels[row.number]?.length"> · {{ parcels[row.number]?.length }} 个包裹</template></small></span></span>
          <time :datetime="row.ordered_on">{{ row.ordered_on }}</time><strong class="total">{{ money(row.total_cents) }}</strong><span class="buyer-status" :class="shipmentTone(row.status)">{{ row.status }}</span><BuyerIcon name="chevron" />
        </RouterLink>
        <p class="buyer-list-count" aria-live="polite">共 {{ filtered.length }} 笔订单</p>
      </div>
    </template>
  </BuyerWorkspace>
</template>
