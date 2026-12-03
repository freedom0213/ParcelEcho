<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { account, api, money, type Order } from '../../api/client'

defineProps<{ overview: boolean }>()
const orders = ref<Order[]>([])
const error = ref('')
const loading = ref(true)
const question = ref('')
const router = useRouter()

function ask() {
  if (question.value.trim()) {
    void router.push({ path: '/buyer/assistant', state: { parcelQuestion: question.value.trim() } })
  }
}
async function load() {
  loading.value = true
  error.value = ''
  try { orders.value = await api<Order[]>('/orders') }
  catch (e) { error.value = e instanceof Error ? e.message : '读取订单失败' }
  finally { loading.value = false }
}
onMounted(load)
</script>
<template>
  <div class="page">
    <small class="muted">买家工作区 · 模拟数据</small>
    <h1>{{ overview ? account?.display_name + '，你好' : '我的订单' }}</h1>
    <div v-if="overview" class="assist"><h2>回音助手</h2>
      <form @submit.prevent="ask">
        <label for="home-query">关于订单，你想了解什么？</label>
        <input id="home-query" v-model="question" maxlength="1200" placeholder="我的包裹运到哪了？">
        <button class="primary" :disabled="!question.trim()">问回音助手</button>
      </form>
    </div>
    <div class="sectionhead"><h2>{{ overview ? '最近订单' : '订单列表' }}</h2>
      <RouterLink v-if="overview" to="/buyer/orders">全部订单 →</RouterLink>
      <small v-else-if="!loading && !error">共 {{ orders.length }} 笔</small>
    </div>
    <p v-if="loading">正在读取订单…</p>
    <p v-else-if="error" role="alert">{{ error }} <button @click="load">重试</button></p>
    <p v-else-if="!orders.length" class="panel">当前账号暂无订单。</p>
    <div v-else class="orders"><RouterLink v-for="order in overview ? orders.slice(0, 3) : orders" :key="order.number"
      class="order" :to="'/buyer/orders/' + order.number">
      <div><small>{{ order.number }} · {{ order.ordered_on }}</small><h3>{{ order.product }}</h3></div>
      <span class="status">{{ order.status }}</span><strong>{{ money(order.total_cents) }}</strong><span aria-hidden="true">›</span>
    </RouterLink></div>
  </div>
</template>
