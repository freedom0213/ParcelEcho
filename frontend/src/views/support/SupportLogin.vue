<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { account, api, home, type User } from '../../api/client'
import './support-sign-in.css'

const props = defineProps<{ changePassword?: boolean }>()
const router = useRouter()
const username = ref('')
const password = ref('')
const newPassword = ref('')
const confirmation = ref('')
const busy = ref(false)
const showPassword = ref(false)
const theme = localStorage.getItem('staff.theme') ?? 'system'
const error = ref('')

async function submit() {
  if (busy.value) return
  if (props.changePassword && newPassword.value !== confirmation.value) {
    error.value = '两次输入的新密码不一致。'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const user = props.changePassword
      ? await api<User>('/auth/password', { current_password: password.value, new_password: newPassword.value })
      : await api<User>('/auth/login', { username: username.value.trim(), password: password.value, expected_role: 'support' })
    account.value = user
    await router.replace(home(user))
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '提交失败，请重试'
  } finally {
    busy.value = false
  }
}

async function logout() {
  try {
    await api('/auth/logout', {})
    account.value = null
    await router.replace('/manage/login')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '退出失败，请重试'
  }
}
</script>

<template>
  <main class="staff-sign-in" :data-theme="theme">
    <header class="sign-in-brand">
      <svg width="29" height="31" viewBox="0 0 28 30" fill="currentColor" aria-hidden="true">
        <path d="M1 8 14 1l12 6.5-5 3L9 4.8l-3 1.7 12 6-4 2.2zM1 10.6l11.8 6.2V29L1 22.4zM15 16.8l5-2.7v5l3-1.7v-5l4-2V22l-12 7z"/>
      </svg><strong>ParcelEcho</strong>
    </header>
    <section class="sign-in-body" aria-labelledby="support-login-title">
      <h1 id="support-login-title">{{ changePassword ? '修改密码' : '登录客服工作台' }}</h1>
      <p>{{ changePassword
        ? account?.must_change_password ? '首次登录请先修改临时密码。' : '保存新密码后，此账号的其他会话将退出。'
        : '使用客服或管理员账号登录。' }}</p>
      <form @submit.prevent="submit">
        <label v-if="!changePassword" for="staff-username">账号</label>
        <input v-if="!changePassword" id="staff-username" v-model="username" autocomplete="username"
          autocapitalize="none" spellcheck="false" required maxlength="100" :disabled="busy">
        <label for="staff-password">{{ changePassword ? '当前密码' : '密码' }}</label>
        <div class="sign-in-password">
          <input id="staff-password" v-model="password" :type="showPassword ? 'text' : 'password'"
            autocomplete="current-password" required maxlength="256" :disabled="busy">
          <button type="button" :aria-pressed="showPassword" :disabled="busy" @click="showPassword = !showPassword">
            {{ showPassword ? '隐藏' : '显示' }}
          </button>
        </div>
        <template v-if="changePassword">
          <label for="staff-new-password">新密码</label>
          <input id="staff-new-password" v-model="newPassword" type="password" autocomplete="new-password"
            required minlength="12" maxlength="256" aria-describedby="password-length" :disabled="busy">
          <small id="password-length">至少 12 个字符。</small>
          <label for="staff-confirm-password">确认新密码</label>
          <input id="staff-confirm-password" v-model="confirmation" type="password" autocomplete="new-password"
            required minlength="12" maxlength="256" :disabled="busy">
        </template>
        <p v-if="error" class="sign-in-error" role="alert">{{ error }}</p>
        <button class="sign-in-submit" :disabled="busy">{{ busy ? '正在提交…' : changePassword ? '保存密码' : '登录' }}</button>
        <button v-if="changePassword" class="sign-in-logout" type="button" :disabled="busy" @click="logout">退出登录</button>
      </form>
    </section>
  </main>
</template>
