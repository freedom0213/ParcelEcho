<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, money, type Detail } from '../../api/client'

const props = defineProps<{ number: string }>()
const order = ref<Detail | null>(null)
const error = ref('')
onMounted(async () => {
  try { order.value = await api<Detail>('/orders/' + encodeURIComponent(props.number)) }
  catch (e) { error.value = e instanceof Error ? e.message : '读取订单失败' }
})
</script>
<template><div class="page">
  <RouterLink to="/buyer/orders">← 我的订单</RouterLink>
  <template v-if="order">
    <h1>{{ order.product }}</h1><p class="muted">模拟订单 · {{ order.number }}</p>
    <section class="panel"><div class="sectionhead"><h2>订单详情</h2><span class="status">{{ order.status }}</span></div>
      <dl><dt>订单编号</dt><dd>{{ order.number }}</dd><dt>商品规格</dt><dd>{{ order.specification }}</dd>
        <dt>数量</dt><dd>{{ order.quantity }}</dd><dt>实付金额</dt><dd>{{ money(order.total_cents) }}</dd>
        <dt>下单日期</dt><dd>{{ order.ordered_on }}</dd><dt>承运方</dt><dd>{{ order.carrier }}</dd>
        <dt>运单号</dt><dd>{{ order.tracking_number }}</dd></dl>
    </section>
  </template>
  <div v-else-if="error" role="alert" class="panel"><h2>{{ error }}</h2><p>请返回列表选择当前账号的订单。</p></div>
  <p v-else>正在读取详情…</p>
</div></template>
