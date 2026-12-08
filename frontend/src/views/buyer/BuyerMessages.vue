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
  <BuyerWorkspace title="消息中心" description="查看物流动态、工单通知和系统消息。" width="compact">
    <div class="inbox">
      <nav class="categories" aria-label="消息分类">
        <h2>消息分类</h2>
        <button v-for="item in categories" :key="item.id" type="button" :aria-pressed="category === item.id" @click="category = item.id">
          <BuyerIcon :name="item.icon" /> <span>{{ item.label }}</span>
          <span v-if="unreadCounts[item.id]" class="category-count">{{ unreadCounts[item.id] }}</span>
        </button>
      </nav>
      <section class="notification-panel" aria-labelledby="messages-heading">
        <p v-if="feedback" class="sr-only" role="status">{{ feedback }}</p>
        <header class="list-head">
          <div class="list-title"><h2 id="messages-heading">{{ current.label }}</h2><small v-if="loaded">{{ visible.length }} 条</small></div>
          <div class="list-actions">
            <button v-if="error" type="button" class="retry" @click="load()">重新加载</button>
            <button class="mark-button" type="button" :disabled="!unread || marking" @click="markAllRead">
              <BuyerIcon name="check" /> {{ marking ? '正在标记…' : '全部标为已读' }}
            </button>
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

<style scoped>
h2,h3,p,ul { margin:0; }
.mark-button { display:inline-flex; align-items:center; gap:6px; min-height:38px; border:1px solid #dbe3f3; background:#fff; color:#2443c0; font:inherit; font-size:13px; font-weight:650; cursor:pointer; }
.mark-button:disabled { color:#54627a; background:#f4f6fa; cursor:default; }
.mark-button:hover:not(:disabled) { border-color:#adbef0; background:#f7f9ff; }
svg { width:16px; height:16px; flex:none; }
.inbox { display:grid; grid-template-columns:190px minmax(0,1fr); gap:14px; align-items:start; }
.categories,.notification-panel { background:#fff; border:1px solid #dfe6f2; border-radius:14px; min-width:0; }
.categories { display:grid; gap:4px; padding:12px; }
.categories h2 { padding:3px 7px 6px; font-size:13px; color:#52617d; }
.categories button { display:flex; align-items:center; gap:8px; min-height:38px; padding:6px 8px; border:1px solid transparent; color:#364563; font:inherit; font-size:13px; cursor:pointer; white-space:nowrap; }
.categories button:hover { background:#f6f9ff; }
.categories button[aria-pressed=true] { color:#2443c0; background:#eef3ff; border-color:#e2eafe; font-weight:650; }
@container(max-width:620px) {
  .inbox { grid-template-columns:minmax(0,1fr); }
  .categories { display:flex; overflow:auto; }
  .categories h2 { display:none; }
  .categories button { flex:none; }
}
.category-count { margin-inline-start:auto; color:#2745ad; background:#e8eeff; padding:1px 6px; border-radius:6px; font-size:11px; }
.list-head { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:16px 18px; border-bottom:1px solid #ecf0f6; }
.list-head h2 { font-size:16px; }
.list-title,.list-actions { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.list-title small { color:#52617d; }
.retry { padding:4px 0; border:0; background:none; color:#2443c0; font:inherit; font-size:13px; cursor:pointer; }
.retry:hover { text-decoration:underline; }
.date-group h3 { padding:9px 18px 6px; color:#52617d; background:#f8faff; font-size:12px; font-weight:650; }
.date-group ul { list-style:none; padding:0; }
.notification { display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:center; gap:11px; padding:11px 18px; min-height:64px; color:#263653; text-decoration:none; border-bottom:1px solid #ecf0f6; }
.date-group:last-child li:last-child .notification { border-bottom:0; border-radius:0 0 14px 14px; }
.notification.unread { background:#f2f6ff; }
.notification:hover { background:#eaf1ff; }
.message-icon,.empty-icon { display:grid; place-items:center; width:34px; height:34px; border-radius:9px; background:#eef2f8; color:#52617d; }
.message-icon[data-tone=blue] { background:#e9efff; color:#284bdd; }
.message-icon[data-tone=green] { background:#e7f6ed; color:#147653; }
.message-icon[data-tone=amber] { background:#fff0e3; color:#96511f; }
.notification-title,.notification-meta { display:flex; align-items:center; gap:8px; }
.notification-title { flex-wrap:wrap; font-size:14px; overflow-wrap:anywhere; }
.unread-label { display:inline-flex; align-items:center; gap:4px; font-size:11px; color:#2443c0; }
.unread-label::before { content:''; width:5px; height:5px; border-radius:50%; background:currentColor; }
.summary,.notification-meta { font-size:12px; color:#52617d; }
.summary { display:block; margin-top:3px; overflow-wrap:anywhere; }
.notification-meta { white-space:nowrap; }
.empty { display:grid; justify-items:center; gap:10px; padding:42px 14px; color:#52617d; font-size:14px; }
.alert { padding:8px 14px; color:#902638; background:#fff1f3; font-size:13px; }
@media(max-width:460px) {
  .notification,.list-head { padding-inline:11px; }
  .notification-meta svg { display:none; }
}
</style>
