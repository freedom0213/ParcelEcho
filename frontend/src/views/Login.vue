<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { account, api, home, type User } from '../api/client'

const router = useRouter()
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)
const demos = [['buyer01','买家 · 林禾'], ['buyer02','买家 · 周予'], ['support01','后台 · 小舟']]

function fillDemo(name: string) {
  username.value = name
  password.value = 'ParcelDemo123'
  error.value = ''
}
async function submit() {
  error.value = ''
  busy.value = true
  try {
    const user = await api<User>('/auth/login', { username: username.value.trim(), password: password.value })
    account.value = user
    password.value = ''
    await router.replace(home(user))
  } catch (e) { error.value = e instanceof Error ? e.message : '登录失败，请重试' }
  finally { busy.value = false }
}
</script>
<template>
  <main class="login">
    <div class="loginbox">
      <div class="brand"><span class="mark">回</span><div>件有回音<small>ParcelEcho</small></div></div>
      <h1>登录工作区</h1><p class="muted">登录后查看自己的订单，或进入客服管理端。</p>
      <form @submit.prevent="submit">
        <label>账号<input v-model="username" required maxlength="100" autocomplete="username" placeholder="输入账号"></label>
        <label>密码<input v-model="password" required maxlength="256" type="password" autocomplete="current-password" placeholder="输入密码"></label>
        <p v-if="error" role="alert" class="error">{{ error }}</p>
        <button class="primary" :disabled="busy">{{ busy ? '正在登录…' : '登录' }}</button>
      </form>
      <div class="demo"><p>填入演示账号</p><div class="choices">
        <button v-for="[name, label] in demos" :key="name" type="button" @click="fillDemo(name)">{{ label }}</button>
      </div></div>
    </div>
  </main>
</template>
