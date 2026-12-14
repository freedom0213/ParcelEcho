<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { account, api, home, type User } from '../api/client'
import BuyerIcon from './buyer/BuyerIcon.vue'
import { buyerTheme, toggleBuyerTheme } from './buyer/buyerTheme'
const router = useRouter()
const username = ref('')
const password = ref('')
const visible = ref(false)
const error = ref('')
const busy = ref(false)
const demos = [['buyer01','林禾'], ['buyer02','周予']]
function fillDemo(name: string) {
  username.value = name
  password.value = 'ParcelDemo123'
  visible.value = false
  error.value = ''
}
async function submit() {
  if (busy.value || !username.value.trim() || !password.value) return
  error.value = ''
  busy.value = true
  try {
    const user = await api<User>('/auth/login', { username: username.value.trim(), password: password.value, expected_role: 'buyer' })
    account.value = user
    password.value = ''
    await router.replace(home(user))
  } catch (e) { error.value = e instanceof Error ? e.message : '登录失败，请重试' }
  finally { busy.value = false }
}
</script>
<template>
  <main class="buyer-login buyer-ui" :data-buyer-theme="buyerTheme">
    <header class="login-top"><span class="buyer-brand"><span class="brand-icon"><BuyerIcon name="box" /></span><b>ParcelEcho</b><span class="brand-context">件有回音</span></span>
      <button class="buyer-icon-button" type="button" :aria-label="buyerTheme === 'dark' ? '切换浅色主题' : '切换深色主题'" @click="toggleBuyerTheme"><BuyerIcon :name="buyerTheme === 'dark' ? 'sun' : 'moon'" /></button>
    </header>
    <div class="login-main">
      <section class="login-story" aria-labelledby="story-title">
        <span class="buyer-eyebrow">订单与物流服务</span>
        <h2 id="story-title">从发货到收件，<br>每一步都有回音。</h2>
        <svg class="login-route" viewBox="0 0 410 146" fill="none" aria-hidden="true">
          <path d="M8 112H85L133 56H205L250 84H300L350 25H401" stroke="currentColor" stroke-width="2"/>
          <circle cx="85" cy="112" r="8" fill="var(--surface)" stroke="currentColor" stroke-width="2"/>
          <circle cx="205" cy="56" r="8" fill="var(--surface)" stroke="currentColor" stroke-width="2"/>
          <circle cx="350" cy="25" r="14" fill="var(--blue)" fill-opacity=".16"/>
          <circle cx="350" cy="25" r="7" fill="var(--blue)" stroke="var(--surface)" stroke-width="2"/>
          <path d="M8 136H401" stroke="var(--edge)" stroke-dasharray="4 5"/>
        </svg>
        <p>查订单、追踪包裹，有问题也能直接找客服。</p>
      </section>
      <section class="buyer-sign-in" aria-labelledby="sign-in-title">
        <p class="buyer-eyebrow">买家服务</p><h1 id="sign-in-title">买家登录</h1><p>登录后查看你的订单和物流进度。</p>
        <form @submit.prevent="submit">
          <label for="buyer-user">账号</label><input id="buyer-user" v-model="username" required maxlength="100" autocomplete="username" placeholder="输入账号" :disabled="busy">
          <label for="buyer-password">密码</label><div class="password-field"><input id="buyer-password" v-model="password" required maxlength="256" :type="visible ? 'text' : 'password'" autocomplete="current-password" placeholder="输入密码" :disabled="busy"><button class="quiet-control" type="button" :aria-pressed="visible" @click="visible = !visible">{{ visible ? '隐藏' : '显示' }}</button></div>
          <p v-if="error" role="alert" class="error">{{ error }}</p>
          <button class="buyer-button primary" :disabled="busy">{{ busy ? '正在登录…' : '登录' }}<BuyerIcon name="arrow" /></button>
        </form>
        <div class="demo-sign-in"><p>填入演示账号</p><button v-for="[name, label] in demos" :key="name" type="button" class="buyer-button" :disabled="busy" @click="fillDemo(name)">{{ label }} · {{ name }}</button></div>
      </section>
    </div>
  </main>
</template>
