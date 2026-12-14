<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ticketTime, type User } from '../../api/client'
import BuyerIcon from './BuyerIcon.vue'
import { buyerTheme, toggleBuyerTheme } from './buyerTheme'
import { notificationPresentation, provideBuyerNotifications } from './buyerNotifications'
defineProps<{ user: User; logoutError: string }>()
defineEmits<{ logout: [] }>()
const route = useRoute()
const profile = ref<HTMLDetailsElement>()
const notifications = ref<HTMLDetailsElement>()
const { notices, unread, loading: noticeLoading, error: noticeError, load: loadNotices, marking, markError, markAllRead, markShippingRead } = provideBuyerNotifications()
const navigation = [
  { label: '首页概览', icon: 'home', path: '/buyer/home' },
  { label: '订单管理', icon: 'receipt', path: '/buyer/orders' },
  { label: '物流追踪', icon: 'pin', path: '/buyer/tracking' },
  { label: 'AI 客服', icon: 'spark', path: '/buyer/assistant' },
  { label: '服务工单', icon: 'ticket', path: '/buyer/tickets' },
  { label: '消息中心', icon: 'bellFill', path: '/buyer/messages' },
]
const current = computed(() => navigation.find(item => route.path === item.path || route.path.startsWith(item.path + '/'))?.path)
function closeMenus(restore = false) {
  for (const menu of [notifications.value, profile.value]) {
    if (!menu?.open) continue
    menu.open = false
    if (restore) menu.querySelector('summary')?.focus()
  }
}
function onOutside(event: PointerEvent) {
  if (!(event.target instanceof HTMLElement || event.target instanceof SVGElement) || !event.target.closest('.top-menu')) closeMenus()
}
watch(() => route.fullPath, () => closeMenus())
</script>

<template>
  <div class="buyer-layout buyer-ui" :data-buyer-theme="buyerTheme" @keydown.esc="closeMenus(true)" @pointerdown="onOutside">
    <header class="buyer-top">
      <div class="buyer-top-inner">
        <RouterLink to="/buyer/home" class="buyer-brand" aria-label="ParcelEcho 首页">
          <span class="brand-icon"><BuyerIcon name="box" /></span><b>ParcelEcho</b><span class="brand-context">个人空间</span>
        </RouterLink>
        <nav class="buyer-nav" aria-label="用户端主导航">
          <RouterLink v-for="item in navigation" :key="item.path" :to="item.path" :aria-current="current === item.path ? 'page' : undefined"
            :class="{ active: current === item.path }"><BuyerIcon :name="item.icon" />{{ item.label }}</RouterLink>
        </nav>
        <div class="top-actions">
          <button class="buyer-icon-button" type="button" :aria-label="buyerTheme === 'dark' ? '切换浅色主题' : '切换深色主题'" @click="toggleBuyerTheme">
            <BuyerIcon :name="buyerTheme === 'dark' ? 'sun' : 'moon'" />
          </button>
          <details ref="notifications" class="top-menu" @toggle="notifications?.open && loadNotices()">
          <summary class="bell" :aria-label="unread ? '消息中心，' + unread + ' 条未读' : '消息中心'"
            @click="profile && (profile.open = false)"><BuyerIcon name="bell" /><span v-if="unread" class="notice-count" aria-hidden="true">{{ unread > 99 ? '99+' : unread }}</span></summary>
          <div class="menu-panel message-panel">
            <div class="notice-heading"><strong>消息中心</strong><small>{{ unread }} 条未读</small></div>
            <p v-if="noticeError" role="status">暂时无法读取通知。<button type="button" @click="loadNotices()">重试</button></p>
            <p v-else-if="!notices.length">{{ noticeLoading ? '正在读取通知…' : '暂无消息。' }}</p>
            <p v-if="markError" class="notice-error" role="alert">{{ markError }}</p>
            <ul v-if="notices.length" class="notice-list">
              <li v-for="notice in notices.slice(0, 5)" :key="notice.key">
                <RouterLink :to="notice.to" :class="{ unread: notice.unread }" @click="markShippingRead(notice); closeMenus()">
                  <span class="preview-title">{{ notice.title }}<small v-if="notice.unread" class="preview-unread">未读</small></span>
                  <small>{{ notificationPresentation(notice).summary }}</small>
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
      </div>
    </header>
    <main class="buyer-content"><slot /></main>
    <footer class="buyer-footer"><span>PARCELECHO / 件有回音</span><span>订单与物流服务</span></footer>
  </div>
</template>
