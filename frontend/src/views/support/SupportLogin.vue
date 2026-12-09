<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { account, api, home, type User } from '../../api/client'
import TicketIcon from '../../components/tailadmin/TicketIcon.vue'

const props = defineProps<{ changePassword?: boolean }>()
const router = useRouter()
const username = ref('')
const password = ref('')
const newPassword = ref('')
const confirmation = ref('')
const busy = ref(false)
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
  <main class="staff-gate">
    <aside class="staff-gate-brand">
      <div class="staff-gate-wordmark"><span><TicketIcon /></span><div>件有回音<small>ParcelEcho</small></div></div>
      <div class="staff-gate-intro">
        <h2>客服工作台</h2>
        <p>集中查看待处理工单，核对物流证据，并把处理进展同步给买家。</p>
        <ul aria-label="工作台功能"><li>处理工单</li><li>核对证据</li><li>追踪跟进</li></ul>
      </div>
    </aside>
    <section class="staff-gate-main" aria-labelledby="support-login-title">
      <div class="staff-gate-form">
        <h1 id="support-login-title">{{ changePassword ? '修改密码' : '登录客服工作台' }}</h1>
        <p>{{ changePassword
          ? account?.must_change_password ? '首次登录请先修改临时密码。' : '修改密码后，此账号的其他会话将退出。'
          : '使用分配给你的客服或管理员账号登录。' }}</p>
        <form @submit.prevent="submit">
          <label v-if="!changePassword">账号
            <input v-model="username" autocomplete="username" required maxlength="100" :disabled="busy">
          </label>
          <label>{{ changePassword ? '当前密码' : '密码' }}
            <input v-model="password" type="password" autocomplete="current-password" required maxlength="256" :disabled="busy">
          </label>
          <template v-if="changePassword">
            <label>新密码
              <input v-model="newPassword" type="password" autocomplete="new-password" required minlength="12" maxlength="256"
                aria-describedby="password-length" :disabled="busy">
            </label>
            <small id="password-length">至少 12 个字符。</small>
            <label>确认新密码
              <input v-model="confirmation" type="password" autocomplete="new-password" required minlength="12" maxlength="256" :disabled="busy">
            </label>
          </template>
          <p v-if="error" class="error" role="alert">{{ error }}</p>
          <button class="staff-gate-primary" :disabled="busy">{{ busy ? '正在提交…' : changePassword ? '保存密码' : '登录' }}</button>
          <button v-if="changePassword" class="staff-gate-secondary" type="button" :disabled="busy" @click="logout">退出登录</button>
        </form>
      </div>
    </section>
  </main>
</template>
