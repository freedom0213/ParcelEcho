<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { account, api, home, type User } from '../../api/client'

const router = useRouter()
const username = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')

async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const user = await api<User>('/auth/login', {
      username: username.value.trim(), password: password.value, expected_role: 'support',
    })
    account.value = user
    await router.replace(home(user))
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '登录失败，请重试'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="support-login">
    <section class="support-login-box" aria-labelledby="support-login-title">
      <header>
        <span class="login-mark" aria-hidden="true">回</span>
        <h1 id="support-login-title">客服登录</h1>
        <p>件有回音</p>
      </header>
      <form @submit.prevent="submit">
        <label>账号<input v-model="username" autocomplete="username" required maxlength="100"></label>
        <label>密码<input v-model="password" type="password" autocomplete="current-password" required maxlength="256"></label>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <button :disabled="busy">{{ busy ? '正在登录…' : '登录' }}</button>
      </form>
    </section>
  </main>
</template>

<style scoped>
.support-login { min-height: 100dvh; display: grid; place-items: center; padding: 24px; background: #fff; color: #242323; }
.support-login-box { width: min(100%, 390px); padding: clamp(24px, 6vw, 40px); border: 1px solid #eee5de; border-radius: 14px;
  background: #fff; box-shadow: 0 14px 44px #59371910; }
header { text-align: center; }
.login-mark { display: inline-grid; place-items: center; width: 40px; aspect-ratio: 1; border-radius: 10px; background: #fff0e5; color: #aa4115; font-weight: 750; }
h1 { margin: 12px 0 2px; font-size: 27px; letter-spacing: 0; }
header p { margin: 0; color: #6e625b; font-size: 14px; }
form { margin: 28px 0 0; font-size: 14px; }
input { border-color: #dbd4ce; min-height: 42px; }
input:focus-visible, button:focus-visible { outline-color: #b94c1b; }
form p { margin: 0; }
button { margin-top: 4px; min-height: 42px; background: #ad4319; color: #fff; border: 0; font-weight: 650; }
button:hover { background: #913712; }
button:disabled { opacity: .65; }
</style>
