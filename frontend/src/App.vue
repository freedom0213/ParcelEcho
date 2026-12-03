<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { account, api } from './api/client'
import TicketDetail from './views/support/TicketDetail.vue'
import SupportLayout from './views/support/SupportLayout.vue'
import './support.css'

const router = useRouter()
const route = useRoute()
const loginPage = computed(() => ['/login', '/manage/login'].includes(route.path))
const error = ref('')
const buyerNav = [
  ['/buyer/home', '首页'], ['/buyer/assistant', '回音助手'], ['/buyer/orders', '我的订单'],
  ['/buyer/me', '我的'], ['/buyer/about', '关于'],
]
const openTicket = computed(() => {
  if (!['/manage/home', '/manage/tickets'].includes(route.path)) return
  if (typeof route.query.ticket === 'string' && route.query.ticket) return route.query.ticket
})
function closeTicket() {
  const previous = window.history.state?.back
  if (window.history.state?.ticketOverlay && typeof previous === 'string' && previous.split('?')[0] === route.path) {
    router.back()
  } else {
    void router.replace({ query: { ...route.query, ticket: undefined } })
  }
}
async function logout() {
  const destination = account.value?.role === 'support' ? '/manage/login' : '/login'
  try {
    await api('/auth/logout', {})
    account.value = null
    error.value = ''
    await router.replace(destination)
  } catch { error.value = '退出失败，请重试' }
}
</script>

<template>
  <SupportLayout v-if="account?.role === 'support' && !loginPage" :user="account" :logout-error="error" @logout="logout">
    <RouterView :key="$route.path === '/manage/assistant' ? $route.fullPath : $route.path" />
    <TicketDetail v-if="openTicket" :key="openTicket" :id="openTicket" @close="closeTicket" />
  </SupportLayout>
  <div v-else-if="account?.role === 'buyer' && !loginPage" class="desktop">
    <aside class="side">
      <div class="brand"><span class="mark">回</span><div>件有回音<small>ParcelEcho</small></div></div>
      <nav aria-label="主导航">
        <RouterLink v-for="[url, label] in buyerNav"
          :key="url" :to="url" :class="{ current: $route.path === url || $route.path.startsWith(url + '/') }">{{ label }}</RouterLink>
      </nav>
      <div class="identity"><strong>{{ account.display_name }}</strong><small>{{ account.username }}</small>
        <button class="textbtn" @click="logout">退出登录</button><p v-if="error" role="alert">{{ error }}</p></div>
    </aside>
    <main class="content"><RouterView :key="$route.fullPath" /></main>
  </div>
  <RouterView v-else />
</template>
