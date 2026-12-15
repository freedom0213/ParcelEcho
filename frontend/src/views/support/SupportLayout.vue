<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { User } from '../../api/client'
import InfoCircleIcon from '../../components/tailadmin/InfoCircleIcon.vue'
import MenuIcon from '../../components/tailadmin/MenuIcon.vue'
import PageIcon from '../../components/tailadmin/PageIcon.vue'
import SearchIcon from '../../components/tailadmin/SearchIcon.vue'
import SparkIcon from '../../components/tailadmin/SparkIcon.vue'
import TicketIcon from '../../components/tailadmin/TicketIcon.vue'
import XIcon from '../../components/tailadmin/XIcon.vue'

const props = defineProps<{ user: User; logoutError: string }>()
const emit = defineEmits<{ logout: [] }>()
const route = useRoute()
const router = useRouter()
const media = window.matchMedia('(max-width: 860px)')
const narrow = ref(media.matches)
const collapsed = ref(false)
const mobileOpen = ref(false)
const toggle = ref<HTMLButtonElement>()
const close = ref<HTMLButtonElement>()
const profile = ref<HTMLDetailsElement>()
const search = ref('')
const lastPage = ref<Record<string, string>>({})
interface ModulePage { path: string; label: string; admin?: boolean }
interface NavigationModule { id: string; label: string; icon: Component; admin?: boolean; pages: ModulePage[] }
const groups: NavigationModule[] = [
  { id: 'business', label: '业务中心', icon: TicketIcon, pages: [
    { path: '/manage/home', label: '工作台' }, { path: '/manage/tickets', label: '工单管理' },
    { path: '/manage/orders', label: '订单查询' }, { path: '/manage/parcels', label: '物流查询' },
  ] },
  { id: 'knowledge', label: '知识库', icon: PageIcon, pages: [
    { path: '/manage/knowledge/documents', label: '知识文档' },
    { path: '/manage/knowledge/search', label: '检索测试', admin: true },
  ] },
  { id: 'ai', label: 'AI 管理', icon: SparkIcon, admin: true, pages: [
    { path: '/manage/assistant', label: '调查记录' }, { path: '/manage/prompts', label: 'Prompt 配置' },
    { path: '/manage/model', label: '模型信息' },
  ] },
]
const allowedGroups = computed(() => groups.filter(group => !group.admin || props.user.can_manage_configuration))
const activeGroup = computed(() => allowedGroups.value.find(group => group.id === route.meta.module) ?? allowedGroups.value[0]!)
const pages = computed(() => activeGroup.value.pages.filter(page => !page.admin || props.user.can_manage_configuration))
const parent = computed(() => typeof route.meta.parent === 'string' ? route.meta.parent : null)
const parentPage = computed(() => pages.value.find(page => page.path === parent.value))
const heading = computed(() => route.params.id && parent.value === '/manage/tickets'
  ? '工单 #' + route.params.id
  : route.params.number && parent.value === '/manage/orders'
    ? String(route.params.number)
  : String(route.meta.label || '工作台'))
const showMenu = computed(() => narrow.value ? mobileOpen.value : !collapsed.value)

watch(() => route.path, path => {
  const group = allowedGroups.value.find(item => item.pages.some(page => page.path === path))
  if (group) lastPage.value[group.id] = path
  if (mobileOpen.value) void closeMenu()
  if (profile.value) profile.value.open = false
}, { immediate: true })
watch(() => route.query.q, value => { search.value = typeof value === 'string' ? value : '' }, { immediate: true })
watch(() => props.user.username, () => { lastPage.value = {} })

function resize(event: MediaQueryListEvent) {
  narrow.value = event.matches
  mobileOpen.value = false
}
onMounted(() => media.addEventListener('change', resize))
onBeforeUnmount(() => media.removeEventListener('change', resize))

async function toggleMenu() {
  if (!narrow.value) {
    collapsed.value = !collapsed.value
    return
  }
  if (mobileOpen.value) return closeMenu()
  mobileOpen.value = true
  await nextTick()
  close.value?.focus()
}

async function closeMenu() {
  if (!mobileOpen.value) return
  mobileOpen.value = false
  await nextTick()
  toggle.value?.focus()
}

function selectGroup(group: typeof groups[number]) {
  const target = group.pages.find(page => page.path === lastPage.value[group.id]
    && (!page.admin || props.user.can_manage_configuration))
  const path = target?.path ?? group.pages[0]!.path
  if (narrow.value) void closeMenu()
  if (group.id !== activeGroup.value.id) void router.push(path)
  else if (!narrow.value) collapsed.value = false
}

function findTicket() {
  void router.push({ path: '/manage/tickets', query: { q: search.value.trim() || undefined } })
}
</script>

<template>
  <div class="support-shell staff-shell" :class="{ 'staff-menu-collapsed': !showMenu, 'staff-menu-open': mobileOpen }">
    <button v-if="mobileOpen" type="button" class="staff-mobile-overlay" tabindex="-1" aria-label="关闭导航" @click="closeMenu" />
    <aside class="staff-navigation" aria-label="客服导航" @keydown.esc="closeMenu">
      <nav class="staff-rail" aria-label="一级模块">
        <RouterLink class="staff-brand" to="/manage/home" aria-label="件有回音工作台"><TicketIcon aria-hidden="true" /></RouterLink>
        <button v-for="group in allowedGroups" :key="group.id" type="button" class="staff-rail-action"
          :class="{ 'is-active': activeGroup.id === group.id && Boolean(route.meta.module) }"
          :aria-pressed="activeGroup.id === group.id && Boolean(route.meta.module)" @click="selectGroup(group)">
          <component :is="group.icon" aria-hidden="true" /><span>{{ group.label }}</span>
        </button>
        <RouterLink class="staff-rail-action staff-rail-help" to="/manage/guide"><InfoCircleIcon aria-hidden="true" /><span>帮助</span></RouterLink>
      </nav>
      <nav id="staff-module-menu" class="staff-module-menu" aria-label="二级页面" :inert="!showMenu">
        <div class="staff-module-title"><strong>{{ activeGroup.label }}</strong>
          <button v-if="mobileOpen" ref="close" type="button" class="support-icon-button" aria-label="关闭导航" @click="closeMenu"><XIcon aria-hidden="true" /></button>
        </div>
        <Transition name="staff-tab">
          <div :key="activeGroup.id" class="staff-module-links">
            <RouterLink v-for="page in pages" :key="page.path" :to="page.path" class="staff-menu-link"
              :class="{ 'is-active': route.path === page.path || parent === page.path }"
              :aria-current="route.path === page.path ? 'page' : undefined" @click="closeMenu">{{ page.label }}</RouterLink>
          </div>
        </Transition>
      </nav>
    </aside>
    <div class="support-inset" :inert="mobileOpen">
      <header class="support-topbar staff-topbar">
        <button ref="toggle" type="button" class="support-icon-button" aria-label="切换导航"
          aria-controls="staff-module-menu" :aria-expanded="showMenu" @click="toggleMenu"><MenuIcon aria-hidden="true" /></button>
        <nav class="staff-breadcrumb" aria-label="当前位置">
          <RouterLink :to="activeGroup.pages[0]!.path">{{ activeGroup.label }}</RouterLink>
          <template v-if="parentPage">
            <span aria-hidden="true">/</span>
            <RouterLink :to="{ path: parentPage.path, query: ['/manage/tickets', '/manage/orders', '/manage/parcels'].includes(parentPage.path)
              ? route.query : undefined }">{{ parentPage.label }}</RouterLink>
          </template>
          <span aria-hidden="true">/</span><span aria-current="page">{{ heading }}</span>
        </nav>
        <form class="support-global-search staff-search" role="search" aria-label="全局工单搜索" @submit.prevent="findTicket">
          <SearchIcon aria-hidden="true" />
          <input v-model="search" type="search" autocomplete="off" aria-label="搜索工单号或订单号" placeholder="搜索工单号或订单号">
          <button type="submit">搜索</button>
        </form>
        <details ref="profile" class="staff-profile" @keydown.esc="profile && (profile.open = false)">
          <summary :aria-label="user.display_name + '，账号菜单'">
            <span class="staff-avatar" aria-hidden="true">{{ user.display_name.slice(-2) }}</span>
            <span class="staff-profile-name">{{ user.display_name }}<small>{{ user.role === 'admin' ? '管理员' : '普通客服' }}</small></span>
          </summary>
          <div class="staff-profile-popover">
            <RouterLink to="/manage/password">修改密码</RouterLink>
            <RouterLink to="/manage/guide">使用帮助</RouterLink>
            <button type="button" @click="emit('logout')">退出登录</button>
            <p v-if="logoutError" class="error" role="alert">{{ logoutError }}</p>
          </div>
        </details>
      </header>
      <main class="support-main"><slot /></main>
    </div>
  </div>
</template>
