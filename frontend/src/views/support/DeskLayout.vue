<script setup lang="ts">
import { computed, nextTick, onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { PopoverRoot, PopoverTrigger, PopoverContent } from 'reka-ui'
import type { User } from '../../api/client'
import DeskIcon from './DeskIcon.vue'


const props = defineProps<{ user: User; logoutError: string }>()
defineEmits<{ logout: [] }>()
const route = useRoute()
const router = useRouter()
const small = matchMedia('(max-width: 860px)')
const mobile = ref(small.matches)
const open = ref(false)
const toggle = ref<HTMLButtonElement>()
const dismiss = ref<HTMLButtonElement>()
watch(open, async visible => {
  await nextTick()
  if (mobile.value) (visible ? dismiss : toggle).value?.focus()
})
const collapsed = ref(localStorage.getItem('staff.compact') === 'true')
const compact = computed(() => !mobile.value && collapsed.value)
const profile = ref(false)
const search = ref('')
const themes = { sun: '浅色', moon: '深色', system: '跟随系统' }
const saved = localStorage.getItem('staff.theme')
const theme = ref<keyof typeof themes>(saved === 'sun' || saved === 'moon' ? saved : 'system')
watch(theme, value => localStorage.setItem('staff.theme', value))
watch(collapsed, value => localStorage.setItem('staff.compact', String(value)))
function resize() {
  mobile.value = small.matches
  open.value = false
}
small.addEventListener('change', resize)
onScopeDispose(() => small.removeEventListener('change', resize))
const groups = computed(() => [
  { title: '', entries: [['home','工作台'], ['tickets','工单']] },
  { title: '业务查询', entries: [['orders','订单'], ['parcels','物流']] },
  { title: '知识库', entries: [['knowledge/documents','知识文档'],
    ...(props.user.can_manage_configuration ? [['knowledge/search','检索测试']] : [])] },
  ...(props.user.can_manage_configuration ? [
    { title: 'AI 管理', entries: [['assistant','调查记录'], ['prompts','Prompt 配置'], ['model','模型信息']] },
  ] : []),
])
const parent = computed(() => groups.value.flatMap(group => group.entries)
  .find(([path]) => '/manage/' + path === route.meta.parent))
watch(() => route.fullPath, () => {
  open.value = profile.value = false
  search.value = ''
})
function findTicket() {
  void router.push({ path: '/manage/tickets', query: { q: search.value.trim() || undefined } })
  open.value = false
}
</script>

<template>
  <div class="staff-shell support-shell desk" :class="{ compact }" :data-theme="theme"
    @keydown.esc="open = false">
    <button v-if="open" class="desk-dim" aria-label="关闭导航" @click="open = false" />
    <aside v-show="!mobile || open" class="desk-side" aria-label="客服导航">
      <div class="desk-brand">
        <RouterLink v-if="!compact" to="/manage/home" @click="open = false">
          <svg width="28" height="30" viewBox="0 0 28 30" fill="var(--accent)" aria-hidden="true">
            <path d="M1 8 14 1l12 6.5-5 3L9 4.8l-3 1.7 12 6-4 2.2zM1 10.6l11.8 6.2V29L1 22.4zM15 16.8l5-2.7v5l3-1.7v-5l4-2V22l-12 7z"/>
          </svg>ParcelEcho
        </RouterLink>
        <button ref="dismiss" :title="mobile ? '关闭导航' : compact ? '展开导航' : '收起导航'"
          @click="mobile ? open = false : collapsed = !collapsed"><DeskIcon :name="mobile ? 'close' : 'panel'" /></button>
      </div>
      <nav>
        <div v-for="group in groups" :key="group.title" class="desk-group">
          <small v-if="group.title && !compact">{{ group.title }}</small>
          <RouterLink v-for="[path,label] in group.entries" :key="path" :to="'/manage/' + path" :title="compact ? label : undefined"
            :class="{ selected: parent?.[0] === path }" @click="open = false">
            <DeskIcon :name="path.split('/').pop()!" /><span v-if="!compact">{{ label }}</span>
          </RouterLink>
        </div>
      </nav>
      <form v-if="route.path !== '/manage/tickets' && !compact" class="desk-search" role="search" @submit.prevent="findTicket">
        <button title="搜索工单"><DeskIcon name="search" /></button>
        <input v-model="search" type="search" placeholder="搜索工单" maxlength="100" aria-label="搜索工单">
      </form>
      <RouterLink v-if="compact && route.path !== '/manage/tickets'" to="/manage/tickets" title="搜索工单"><DeskIcon name="search" /></RouterLink>
      <RouterLink to="/manage/guide" title="使用帮助" @click="open = false"><DeskIcon name="guide" /><span v-if="!compact">使用帮助</span></RouterLink>
      <PopoverRoot v-model:open="profile">
        <PopoverTrigger class="desk-account" :aria-label="user.display_name + '，账号与主题'">
          <b>{{ user.display_name.slice(-1) }}</b>
          <span v-if="!compact">{{ user.display_name }}<small>{{ user.role === 'admin' ? '管理员' : '普通客服' }}</small></span>
          <DeskIcon v-if="!compact" name="down" />
        </PopoverTrigger>
        <PopoverContent class="desk-pop desk-profile" side="top" align="start" :side-offset="8" :collision-padding="10" aria-label="账号与主题">
          <small>外观</small>
          <button v-for="(label,key) in themes" :key="key" :aria-pressed="theme === key" @click="theme = key">
            <DeskIcon :name="key" />{{ label }}<DeskIcon v-if="theme === key" name="check" />
          </button>
          <hr>
          <RouterLink to="/manage/about">客服端介绍</RouterLink>
          <RouterLink to="/manage/password">修改密码</RouterLink>
          <button @click="$emit('logout')">退出登录</button>
          <p v-if="logoutError" role="alert">{{ logoutError }}</p>
        </PopoverContent>
      </PopoverRoot>
    </aside>
    <main class="desk-main" :inert="open">
      <div v-if="mobile" class="desk-context">
        <button ref="toggle" aria-label="打开导航" @click="open = true"><DeskIcon name="panel" /></button>
        <strong>ParcelEcho</strong>
      </div>
      <slot />
    </main>
  </div>
</template>
