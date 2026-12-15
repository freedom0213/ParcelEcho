<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import BuyerIcon from './BuyerIcon.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'
import { notificationPresentation, useBuyerNotifications, type BuyerNotice } from './buyerNotifications'

const categories = [
  { id: 'all', label: '全部消息', icon: 'layers' },
  { id: 'unread', label: '未读消息', icon: 'bell' },
  { id: 'shipping', label: '物流动态', icon: 'truck' },
  { id: 'ticket', label: '工单通知', icon: 'ticket' },
  { id: 'system', label: '系统消息', icon: 'message' },
] as const
const { notices, unread, loading, error, loaded, load, marking, feedback, markError, markAllRead, markShippingRead } = useBuyerNotifications()
const category = ref<typeof categories[number]['id']>('all')
const current = computed(() => categories.find(item => item.id === category.value)!)
const dateOptions = { timeZone: 'Asia/Shanghai' }
const day = new Intl.DateTimeFormat('sv-SE', dateOptions)
const time = new Intl.DateTimeFormat('zh-CN', { ...dateOptions, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const visible = computed(() => notices.value.filter(notice =>
  category.value === 'all' || (category.value === 'unread' ? notice.unread : notice.source === category.value)))
const unreadCounts = computed(() => ({
  all: 0, unread: unread.value, system: 0,
  ticket: notices.value.filter(notice => notice.unread && notice.source === 'ticket').length,
  shipping: notices.value.filter(notice => notice.unread && notice.source === 'shipping').length,
}))
const groups = computed(() => {
  const grouped = new Map<string, BuyerNotice[]>()
  for (const notice of visible.value) {
    const key = day.format(new Date(notice.occurred_at))
    const group = grouped.get(key)
    if (group) group.push(notice)
    else grouped.set(key, [notice])
  }
  return [...grouped.entries()].sort(([a], [b]) => b.localeCompare(a))
})
const emptyText = computed(() => ({
  all: '暂无消息', unread: '暂无未读消息', shipping: '暂无物流动态',
  system: '暂无系统消息', ticket: '暂无工单通知',
})[category.value])

onMounted(() => { void load() })
</script>

<template>
  <BuyerWorkspace title="消息中心" description="查看物流动态、工单通知和系统消息。" width="compact" eyebrow="站内通知">
    <template #actions><button class="buyer-button" type="button" :disabled="!unread || marking" @click="markAllRead"><BuyerIcon name="check" /> {{ marking ? '正在标记…' : '全部标为已读' }}</button></template>
    <div class="inbox">
      <nav class="buyer-tabs categories" aria-label="消息分类">
        <button v-for="item in categories" :key="item.id" type="button" :aria-pressed="category === item.id" @click="category = item.id">
          <BuyerIcon :name="item.icon" /> <span>{{ item.label }}</span>
          <span v-if="unreadCounts[item.id]" class="category-count">{{ unreadCounts[item.id] }}</span>
        </button>
      </nav>
      <section class="notification-panel buyer-notice-feed" aria-labelledby="messages-heading">
        <p v-if="feedback" class="sr-only" role="status">{{ feedback }}</p>
        <header class="list-head">
          <div class="list-title"><h2 id="messages-heading">{{ current.label }}</h2><small v-if="loaded">{{ visible.length }} 条 · {{ unread }} 条未读</small></div>
          <div class="list-actions">
            <button v-if="error" type="button" class="retry" @click="load()">重新加载</button>
          </div>
        </header>
        <p v-if="markError" class="alert" role="alert">{{ markError }}</p>
        <p v-if="error" class="alert" role="alert">暂时无法刷新消息。</p>
        <p v-if="loading && !loaded" class="empty" role="status">正在读取消息…</p>
        <div v-else-if="loaded && !groups.length" class="empty">
          <span class="empty-icon"><BuyerIcon :name="current.icon" /></span>
          <strong>{{ emptyText }}</strong>
          <button v-if="category === 'unread' && notices.length" type="button" class="retry" @click="category = 'all'">查看全部消息</button>
        </div>
        <section v-for="[date, group] in groups" :key="date" class="date-group">
          <h3><time :datetime="date">{{ date === day.format(new Date()) ? '今天' : date.replaceAll('-', '/') }}</time></h3>
          <ul>
            <li v-for="notice in group" :key="notice.key">
              <RouterLink class="notification" :class="{ unread: notice.unread }" :to="notice.to" @click="markShippingRead(notice)">
                <span class="message-icon" :data-tone="notificationPresentation(notice).tone">
                  <BuyerIcon :name="notificationPresentation(notice).icon" />
                </span>
                <span class="notification-body">
                  <span class="notification-title"><strong>{{ notice.title }}</strong><span v-if="notice.unread" class="unread-label">未读</span></span>
                  <span class="summary">{{ notificationPresentation(notice).summary }}</span>
                </span>
                <span class="notification-meta">
                  <time :datetime="notice.occurred_at">{{ time.format(new Date(notice.occurred_at)) }}</time>
                  <BuyerIcon name="arrow" />
                </span>
              </RouterLink>
            </li>
          </ul>
        </section>
      </section>
    </div>
  </BuyerWorkspace>
</template>
