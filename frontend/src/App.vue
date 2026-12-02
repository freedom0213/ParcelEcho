<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { account, api } from './api/client'

const router = useRouter()
const error = ref('')
const buyerNav = [
  ['/buyer/home', '首页'], ['/buyer/assistant', '回音助手'], ['/buyer/orders', '我的订单'],
  ['/buyer/me', '我的'], ['/buyer/about', '关于'],
]
async function logout() {
  try {
    await api('/auth/logout', {})
    account.value = null
    error.value = ''
    await router.replace('/login')
  } catch { error.value = '退出失败，请重试' }
}
</script>

<template>
  <div v-if="account && $route.path !== '/login'" class="desktop">
    <aside class="side">
      <div class="brand"><span class="mark">回</span><div>件有回音<small>ParcelEcho</small></div></div>
      <nav aria-label="主导航">
        <RouterLink v-for="[url, label] in account.role === 'buyer' ? buyerNav : [['/manage/tickets','工单管理']]"
          :key="url" :to="url" :class="{ current: $route.path === url || $route.path.startsWith(url + '/') }">{{ label }}</RouterLink>
      </nav>
      <div class="identity"><strong>{{ account.display_name }}</strong><small>{{ account.username }}</small>
        <button class="textbtn" @click="logout">退出登录</button><p v-if="error" role="alert">{{ error }}</p></div>
    </aside>
    <main class="content"><RouterView :key="$route.fullPath" /></main>
  </div>
  <RouterView v-else />
</template>
