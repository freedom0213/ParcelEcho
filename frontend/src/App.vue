<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { account, api } from './api/client'
import TicketDetail from './views/support/TicketDetail.vue'
import SupportLayout from './views/support/SupportLayout.vue'
import BuyerLayout from './views/buyer/BuyerLayout.vue'
import './support.css'

const router = useRouter()
const route = useRoute()
const loginPage = computed(() => ['/login', '/manage/login'].includes(route.path))
const error = ref('')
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
  <BuyerLayout v-else-if="account?.role === 'buyer' && !loginPage" :user="account" :logout-error="error" @logout="logout">
    <RouterView :key="['/buyer/home', '/buyer/tracking', '/buyer/tickets'].includes($route.path) ? $route.path : $route.fullPath" />
  </BuyerLayout>
  <RouterView v-else />
</template>
