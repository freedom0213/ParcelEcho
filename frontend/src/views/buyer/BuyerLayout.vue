<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ticketTime, type User } from '../../api/client'
import BuyerIcon from './BuyerIcon.vue'
import { notificationPresentation, provideBuyerNotifications } from './buyerNotifications'

defineProps<{ user: User; logoutError: string }>()
defineEmits<{ logout: [] }>()

const route = useRoute()
const profile = ref<HTMLDetailsElement>()
const notifications = ref<HTMLDetailsElement>()
const navOpen = ref(false)
const navToggle = ref<HTMLButtonElement>()
const navClose = ref<HTMLButtonElement>()
let compactNav: MediaQueryList | undefined
const { notices, unread, loading: noticeLoading, error: noticeError, load: loadNotices, marking, markError, markAllRead } = provideBuyerNotifications()
const navigation = [
  { label: '首页', icon: 'home', path: '/buyer/home' },
  { label: '我的订单', icon: 'box', path: '/buyer/orders' },
  { label: '物流追踪', icon: 'pin', path: '/buyer/tracking' },
  { label: 'AI 客服', icon: 'spark', path: '/buyer/assistant' },
  { label: '服务工单', icon: 'ticket', path: '/buyer/tickets' },
  { label: '消息中心', icon: 'bell', path: '/buyer/messages' },
]
const current = computed(() => navigation.find(item => route.path === item.path || route.path.startsWith(item.path + '/'))?.label
  ?? (route.path === '/buyer/me' ? '个人信息' : '关于'))

function closeMenus() {
  if (profile.value) profile.value.open = false
  if (notifications.value) notifications.value.open = false
}
async function openNav() {
  closeMenus()
  navOpen.value = true
  await nextTick()
  navClose.value?.focus()
}
async function closeNav(restoreFocus = false) {
  if (!navOpen.value) return
  navOpen.value = false
  if (restoreFocus) {
    await nextTick()
    navToggle.value?.focus()
  }
}
function handleEscape() {
  closeMenus()
  void closeNav(true)
}
const closeDesktopDrawer = () => { if (!compactNav?.matches) void closeNav() }
onMounted(() => {
  compactNav = window.matchMedia('(max-width:760px)')
  compactNav.addEventListener('change', closeDesktopDrawer)
})
onUnmounted(() => compactNav?.removeEventListener('change', closeDesktopDrawer))
watch(() => route.fullPath, () => { closeMenus(); void closeNav() })
</script>

<template>
  <div class="buyer-layout" @keydown.esc="handleEscape">
    <div v-if="navOpen" class="rail-backdrop" aria-hidden="true" @click="closeNav(true)"></div>
    <aside id="buyer-rail" class="buyer-rail" :class="{ 'rail-open': navOpen }">
      <div class="rail-header">
        <RouterLink to="/buyer/home" class="rail-brand" aria-label="件有回音首页" @click="closeNav(true)">
          <span class="brand-icon"><BuyerIcon name="box" /></span>
          <span class="rail-brand-name">件有回音 <small>ParcelEcho</small></span>
        </RouterLink>
        <button ref="navClose" type="button" class="rail-close" aria-label="关闭导航" @click="closeNav(true)">×</button>
      </div>
      <nav class="buyer-nav" aria-label="用户端主导航">
        <RouterLink v-for="item in navigation" v-slot="{ href, navigate }" :key="item.label" :to="item.path" custom>
          <a :href="href" :class="{ active: current === item.label }" :aria-current="current === item.label ? 'page' : undefined"
            @click="navigate($event); closeNav(true)">
            <BuyerIcon :name="item.icon" /><span>{{ item.label }}</span>
          </a>
        </RouterLink>
      </nav>
    </aside>
    <header class="buyer-top" :inert="navOpen">
      <button ref="navToggle" type="button" class="rail-toggle" aria-label="打开导航" aria-controls="buyer-rail" :aria-expanded="navOpen" @click="openNav">
        <BuyerIcon name="menu" />
      </button>
      <RouterLink class="wordmark" to="/buyer/home">件有回音 <small>ParcelEcho</small></RouterLink>
      <span class="top-divider" aria-hidden="true"></span>
      <span class="top-location">{{ current }}</span>
      <div class="top-actions">
        <details ref="notifications" class="top-menu" @toggle="notifications?.open && loadNotices()">
          <summary class="bell" :aria-label="unread ? '消息中心，' + unread + ' 条未读' : '消息中心'"
            @click="profile && (profile.open = false)"><BuyerIcon name="bell" /><span v-if="unread" class="notice-count" aria-hidden="true">{{ unread > 99 ? '99+' : unread }}</span></summary>
          <div class="menu-panel message-panel">
            <div class="notice-heading"><strong>消息中心</strong><small>{{ unread }} 条未读</small></div>
            <p v-if="noticeError" role="status">暂时无法读取通知。<button type="button" @click="loadNotices()">重试</button></p>
            <p v-else-if="!notices.length">{{ noticeLoading ? '正在读取通知…' : '暂无消息。' }}</p>
            <p v-if="markError" class="notice-error" role="alert">{{ markError }}</p>
            <ul v-if="notices.length" class="notice-list">
              <li v-for="notice in notices.slice(0, 5)" :key="notice.event_id">
                <RouterLink :to="{ path: '/buyer/tickets/' + notice.ticket_id }" :class="{ unread: notice.unread }" @click="closeMenus">
                  <span class="preview-title">{{ notice.title }}<small v-if="notice.unread" class="preview-unread">未读</small></span>
                  <small>工单 #{{ notice.ticket_id }} · {{ notificationPresentation(notice).summary }}</small>
                  <time :datetime="notice.occurred_at">{{ ticketTime(notice.occurred_at) }}</time>
                </RouterLink>
              </li>
            </ul>
            <div class="notice-actions">
              <button type="button" :disabled="!unread || marking" @click="markAllRead">{{ marking ? '正在标记…' : '全部标为已读' }}</button>
              <RouterLink to="/buyer/messages" @click="closeMenus">查看全部消息 <BuyerIcon name="arrow" /></RouterLink>
            </div>
          </div>
        </details>
        <details ref="profile" class="top-menu">
          <summary class="profile" aria-label="用户菜单" @click="notifications && (notifications.open = false)">
            <span class="avatar">{{ user.display_name.slice(0, 1) }}</span><b>{{ user.display_name }}</b><BuyerIcon name="down" />
          </summary>
          <div class="menu-panel profile-panel">
            <RouterLink to="/buyer/me">个人信息</RouterLink>
            <RouterLink to="/buyer/about">关于件有回音</RouterLink>
            <button type="button" @click="$emit('logout')">退出登录</button>
            <p v-if="logoutError" role="alert">{{ logoutError }}</p>
          </div>
        </details>
      </div>
    </header>
    <main class="home-content" :inert="navOpen"><slot /></main>
  </div>
</template>

<style scoped>
.buyer-layout { --ink:#151e34; --secondary:#52607a; --blue:#274cdd; --border:#e4e9f2; --nav-width:228px; display:grid; min-height:100vh; grid-template:66px 1fr / var(--nav-width) minmax(0,1fr); color:var(--ink); background:#f8faff; }
.buyer-rail { grid-row:1/-1; position:sticky; top:0; height:100dvh; background:#fff; border-right:1px solid var(--border); overflow:auto; z-index:3; }
.rail-header { display:flex; align-items:center; justify-content:space-between; gap:6px; padding:15px 14px 19px; }
.rail-brand { display:flex; align-items:center; gap:10px; min-width:0; color:var(--ink); text-decoration:none; }
.rail-brand-name { display:grid; font-weight:800; white-space:nowrap; font-size:15px; }
.rail-brand-name small { font-size:11px; color:var(--secondary); font-weight:650; }
.brand-icon { display:grid; place-items:center; flex:none; width:38px; height:38px; color:white; background:#294de0; border-radius:11px; box-shadow:0 4px 8px #2544b52e; }
.brand-icon svg { width:23px; }
.buyer-nav { display:grid; width:100%; gap:5px; padding:0 12px 16px; }
.buyer-nav a { display:flex; align-items:center; gap:12px; min-height:44px; padding:8px 12px; border-radius:9px; color:var(--secondary); text-decoration:none; font-size:14px; font-weight:650; white-space:nowrap; }
.buyer-nav svg { width:19px; height:19px; flex:none; }
.buyer-nav a:hover { color:var(--blue); background:#f1f4ff; }
.buyer-nav a.active { color:var(--blue); background:#eaf0ff; }
.rail-close,.rail-toggle,.rail-backdrop { display:none; }
.buyer-top { position:sticky; top:0; z-index:2; display:flex; align-items:center; gap:16px; padding:0 28px; border-bottom:1px solid var(--border); background:white; }
.wordmark { display:flex; align-items:baseline; gap:8px; color:var(--ink); text-decoration:none; font-size:17px; font-weight:800; white-space:nowrap; }
.wordmark small { color:var(--secondary); font-size:11px; font-weight:650; }
.top-divider { width:1px; height:17px; background:var(--border); }
.top-location { color:var(--secondary); font-size:13px; }
.top-actions { display:flex; gap:12px; align-items:center; margin-left:auto; }
.top-menu { position:relative; }
.top-menu summary { display:flex; align-items:center; cursor:pointer; list-style:none; }
.top-menu summary::-webkit-details-marker { display:none; }
.top-menu summary:hover { background:#f4f6fa; }
.bell { width:36px; height:36px; justify-content:center; border:1px solid var(--border); border-radius:10px; color:#485876; }
.bell svg { width:18px; }
.profile { gap:8px; border-radius:10px; padding:4px 6px; font-size:13px; white-space:nowrap; }
.avatar { display:grid; place-items:center; width:30px; height:30px; border-radius:50%; color:#3453b9; background:#e9efff; font-weight:750; }
.profile svg { width:14px; color:var(--secondary); }
.menu-panel { position:absolute; top:calc(100% + 12px); right:0; z-index:1; padding:12px; color:var(--ink); border:1px solid var(--border); border-radius:12px; background:#fff; box-shadow:0 12px 30px #192f5424; font-size:13px; }
.bell { position:relative; }
.notice-count { position:absolute; top:-5px; right:-7px; min-width:16px; padding:0 3px; box-sizing:border-box; border:1px solid white; border-radius:10px; background:#294bd7; color:white; font-size:10px; line-height:14px; text-align:center; }
.message-panel { width:min(320px, 76vw); }
.notice-heading,.notice-actions,.preview-title { display:flex; align-items:center; justify-content:space-between; gap:6px; }
.notice-heading small,.notice-list time { color:#516484; font-size:11px; }
.notice-list { list-style:none; max-height:280px; overflow:auto; padding:0; margin:6px 0 0; }
.notice-list a { display:grid; gap:3px; border-radius:6px; }
.notice-list .unread { background:#f0f4ff; }
.notice-list small { color:#516484; font-size:11px; }
.notice-list .preview-unread { color:#294bd7; white-space:nowrap; }
.menu-panel p { margin:5px 0 9px; color:var(--secondary); }
.profile-panel { display:grid; min-width:145px; }
.menu-panel a,.menu-panel button { display:flex; align-items:center; gap:5px; padding:6px; color:var(--blue); text-decoration:none; border:0; background:none; text-align:left; }
.menu-panel :is(a,button):hover { background:#f1f4ff; border-radius:5px; }
.menu-panel svg { width:14px; }
.notice-actions { border-top:1px solid var(--border); margin-top:8px; padding-top:6px; flex-wrap:wrap; }
.notice-actions a { font-weight:650; }
.notice-actions button:disabled { color:#52607a; background:transparent; cursor:default; }
.message-panel .notice-error { color:#92283b; }
.home-content { min-width:0; }
.buyer-layout :deep(.map-floating-surface) {
  border:1px solid #fff;
  background:rgb(var(--map-glass-rgb, 250 252 255));
  box-shadow:var(--map-glass-shadow, 0 6px 18px #263d5d26);
}
@supports ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))) {
  .buyer-layout :deep(.map-floating-surface) {
    border-color:rgb(255 255 255 / 65%);
    background:rgb(var(--map-glass-rgb, 250 252 255) / var(--map-glass-alpha, 48%));
    -webkit-backdrop-filter:blur(11px) saturate(120%);
    backdrop-filter:blur(11px) saturate(120%);
  }
}
.buyer-layout :is(a,button,summary):focus-visible { outline-color:var(--blue); }
@media(max-width:760px) {
  .buyer-layout { grid-template:55px 1fr / minmax(0,1fr); }
  .buyer-top { grid-row:1; padding:0 14px; gap:8px; }
  .buyer-rail { display:none; position:fixed; inset:0 auto 0 0; width:min(var(--nav-width),88vw); }
  .buyer-rail.rail-open { display:block; }
  .rail-backdrop { display:block; position:fixed; inset:0; z-index:3; background:#16254260; }
  .rail-toggle,.rail-close { display:grid; place-items:center; flex:none; width:34px; height:34px; padding:0; color:#405272; border:1px solid var(--border); cursor:pointer; }
  .rail-toggle svg { width:18px; height:18px; }
  .rail-close { font-size:22px; }
  .top-divider,.top-location { display:none; }
}
@media(max-width:360px) { .wordmark small { display:none; } .top-actions { gap:4px; } }
</style>
