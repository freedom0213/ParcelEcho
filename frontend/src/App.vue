<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { account, api } from './api/client'
import SupportLayout from './views/support/DeskLayout.vue'
import BuyerLayout from './views/buyer/BuyerLayout.vue'
import './support.css'
import './staff-theme.css'
import './views/support/desk.css'

const router = useRouter()
const route = useRoute()
const loginPage = computed(() => ['/login', '/manage/login', '/manage/password'].includes(route.path))
const error = ref('')
async function logout() {
  const destination = account.value?.role === 'buyer' ? '/login' : '/manage/login'
  try {
    await api('/auth/logout', {})
    account.value = null
    error.value = ''
    await router.replace(destination)
  } catch { error.value = '退出失败，请重试' }
}
</script>

<template>
  <SupportLayout v-if="account && account.role !== 'buyer' && !loginPage" :user="account" :logout-error="error" @logout="logout">
    <RouterView v-slot="{ Component }">
      <Transition name="staff-page">
        <component :is="Component" :key="$route.path === '/manage/assistant' ? $route.fullPath : $route.path" />
      </Transition>
    </RouterView>
  </SupportLayout>
  <BuyerLayout v-else-if="account?.role === 'buyer' && !loginPage" :user="account" :logout-error="error" @logout="logout">
    <RouterView :key="['/buyer/home', '/buyer/tracking', '/buyer/tickets'].includes($route.path) ? $route.path : $route.fullPath" />
  </BuyerLayout>
  <RouterView v-else />
</template>
