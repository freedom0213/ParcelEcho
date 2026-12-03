<!-- Adapted from TailAdmin Vue AdminLayout, AppHeader, and SidebarMenuItem (MIT). -->
<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { User } from '../../api/client'
import InfoCircleIcon from '../../components/tailadmin/InfoCircleIcon.vue'
import LogOutIcon from '../../components/tailadmin/LogOutIcon.vue'
import MenuIcon from '../../components/tailadmin/MenuIcon.vue'
import PageIcon from '../../components/tailadmin/PageIcon.vue'
import SearchIcon from '../../components/tailadmin/SearchIcon.vue'
import SparkIcon from '../../components/tailadmin/SparkIcon.vue'
import TicketIcon from '../../components/tailadmin/TicketIcon.vue'
import XIcon from '../../components/tailadmin/XIcon.vue'

defineProps<{ user: User; logoutError: string }>()
const emit = defineEmits<{ logout: [] }>()
const route = useRoute()
const router = useRouter()
const narrowScreen = window.matchMedia('(max-width: 900px)')
const isNarrow = ref(narrowScreen.matches)
const sidebarHidden = ref(false)
const mobileOpen = ref(false)
const sidebarToggle = ref<HTMLButtonElement>()
const closeToggle = ref<HTMLButtonElement>()
const search = ref('')

const groups = [
  { label: '入门指南', icon: InfoCircleIcon, items: [['about', '欢迎与介绍'], ['guide', '使用必看']] },
  { label: '工单中心', icon: TicketIcon, items: [['home', '工作台'], ['tickets', '工单管理']] },
  { label: '知识库', icon: PageIcon, items: [['knowledge/documents', '知识文档'], ['knowledge/import', '导入文档'], ['knowledge/search', '检索测试']] },
  { label: 'AI 管理', icon: SparkIcon, items: [['assistant', '调查记录'], ['prompts', 'Prompt 配置'], ['model', '模型信息']] },
]
const expanded = ref<string[]>([])
function matches(path: string) {
  const base = '/manage/' + path
  return route.path === base || route.path.startsWith(base + '/')
}
function toggleGroup(label: string) {
  expanded.value = expanded.value.includes(label) ? expanded.value.filter(item => item !== label) : [...expanded.value, label]
}
watch(() => route.path, () => {
  const group = groups.find(group => group.items.some(([path]) => matches(path)))
  if (group && !expanded.value.includes(group.label)) expanded.value.push(group.label)
}, { immediate: true })

watch(() => route.path, () => { mobileOpen.value = false })
watch(() => route.query.q, value => { search.value = typeof value === 'string' ? value : '' }, { immediate: true })

function onResize(event: MediaQueryListEvent) {
  isNarrow.value = event.matches
  mobileOpen.value = false
}
onMounted(() => narrowScreen.addEventListener('change', onResize))
onBeforeUnmount(() => narrowScreen.removeEventListener('change', onResize))

async function toggleSidebar() {
  if (isNarrow.value) {
    if (mobileOpen.value) return closeSidebar()
    mobileOpen.value = true
    await nextTick()
    closeToggle.value?.focus()
  } else {
    sidebarHidden.value = !sidebarHidden.value
  }
}

async function closeSidebar() {
  if (!mobileOpen.value) return
  mobileOpen.value = false
  await nextTick()
  sidebarToggle.value?.focus()
}

function findTicket() {
  mobileOpen.value = false
  void router.push({ path: '/manage/tickets', query: { q: search.value.trim() || undefined } })
}
</script>

<template>
  <div class="support-shell" :class="{ 'sidebar-hidden': sidebarHidden, 'mobile-menu-open': mobileOpen }">
    <button v-if="mobileOpen" type="button" class="support-sidebar-overlay" tabindex="-1"
      aria-label="关闭导航" @click="closeSidebar" />
    <aside id="support-sidebar" class="support-sidebar" @keydown.esc="closeSidebar">
      <header class="support-sidebar-brand">
        <RouterLink to="/manage/about" class="support-brand" @click="closeSidebar">
          <span class="support-logo" aria-hidden="true"><TicketIcon /></span>
          件有回音
        </RouterLink>
        <button ref="closeToggle" type="button" class="support-sidebar-close support-icon-button"
          aria-label="关闭导航" @click="closeSidebar"><XIcon aria-hidden="true" /></button>
      </header>
      <nav aria-label="客服导航">
        <p class="support-menu-label">菜单</p>
        <div v-for="(group, index) in groups" :key="group.label">
          <button class="support-menu-item group-toggle" type="button" :aria-expanded="expanded.includes(group.label)"
            :aria-controls="'nav-group-' + index" @click="toggleGroup(group.label)">
            <component :is="group.icon" aria-hidden="true" />{{ group.label }}<i aria-hidden="true" />
          </button>
          <div v-show="expanded.includes(group.label)" :id="'nav-group-' + index" class="support-subnav">
            <RouterLink v-for="[path, label] in group.items" :key="path" :to="'/manage/' + path"
              class="support-menu-item" :class="{ active: matches(path) }" @click="closeSidebar">{{ label }}</RouterLink>
          </div>
        </div>
      </nav>
      <div class="support-account">
        <button type="button" class="support-menu-item" @click="emit('logout')"><LogOutIcon aria-hidden="true" />退出登录</button>
        <p v-if="logoutError" role="alert" class="error">{{ logoutError }}</p>
      </div>
    </aside>
    <div class="support-inset" :inert="mobileOpen">
      <header class="support-topbar">
        <button ref="sidebarToggle" type="button" class="support-icon-button"
          aria-label="切换导航" aria-controls="support-sidebar" :aria-expanded="isNarrow ? mobileOpen : !sidebarHidden"
          @click="toggleSidebar">
          <MenuIcon aria-hidden="true" />
        </button>
        <form class="support-global-search" role="search" aria-label="全局工单搜索" @submit.prevent="findTicket">
          <SearchIcon aria-hidden="true" />
          <input v-model="search" type="search" autocomplete="off" aria-label="搜索工单号或订单号"
            placeholder="搜索工单号或订单号">
          <button type="submit">搜索</button>
        </form>
        <div class="support-user">
          <span class="support-avatar" aria-hidden="true">{{ user.display_name.slice(-2) }}</span>
          <div><strong>{{ user.display_name }}</strong><small>{{ user.username }}</small></div>
        </div>
      </header>
      <main class="support-main"><slot /></main>
    </div>
  </div>
</template>
