<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { account, api, ticketTime, type SupportTicket, type TicketQueuePage, type TicketQueueRow, type TicketWorkbench } from '../../api/client'
import { buyerFollowedUp, updatedTicket } from './ticketQueue'
import DeskIcon from './DeskIcon.vue'
import DeskSpinner from './DeskSpinner.vue'
import TicketMark from './TicketMark.vue'
import { useDeskRefresh } from './useDeskRefresh'
import './workbench.css'

type Scope = 'all' | 'mine' | 'claim'
type Queue = 'attention' | 'active' | 'follow_up' | 'claim'
const modes: { value: Scope; label: string }[] = [
  { value: 'all', label: '全部待办' }, { value: 'mine', label: '只看我的' }, { value: 'claim', label: '公共队列' },
]
const router = useRouter()
const admin = computed(() => account.value?.role === 'admin')
const scope = ref<Scope>('all')
const input = ref('')
const query = ref('')
const searchField = ref<HTMLInputElement>()
const overview = ref<TicketWorkbench>()
const rows = ref<Partial<Record<Queue, TicketQueuePage>>>({})
const activityRows = ref<TicketQueueRow[]>([])
const loading = ref(false)
const error = ref('')
const claiming = ref<number>()
const claimError = ref('')
const visibleLimit = 3
const date = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'short', timeZone: 'Asia/Shanghai' })
const day = new Intl.DateTimeFormat('en-CA', { dateStyle: 'short', timeZone: 'Asia/Shanghai' })
const time = new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Shanghai' })
const shortDate = new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', timeZone: 'Asia/Shanghai' })
function format(value: string) {
  const stamp = new Date(value)
  return day.format(stamp) === day.format(new Date()) ? time.format(stamp) : shortDate.format(stamp)
}

function queueLink(queue?: Queue | 'waiting' | 'resolved_today') {
  return { path: '/manage/tickets', query: { queue, q: query.value || undefined,
    assignee: scope.value === 'mine' && queue !== 'claim' ? 'me' : undefined } }
}
function ticketLink(row: TicketQueueRow, queue?: Queue) {
  return { ...queueLink(queue), path: '/manage/tickets/' + row.id }
}
function list(queue: Queue, keyword: string, scope: Scope) {
  const params = new URLSearchParams({ queue, page_size: '12', q: keyword })
  if (scope === 'mine' && queue !== 'claim') params.set('assignee', 'me')
  return api<TicketQueuePage>('/support/ticket-queue?' + params)
}
let request = 0
async function load() {
  const token = ++request
  const mode = scope.value
  const keyword = query.value
  loading.value = true
  error.value = ''
  const queues: Queue[] = mode === 'claim' ? ['claim'] : mode === 'mine' ? ['attention', 'active', 'follow_up'] :
    ['attention', 'active', 'follow_up', 'claim']
  try {
    const [desk, results] = await Promise.all([
      api<TicketWorkbench>('/support/ticket-workbench'),
      Promise.all(queues.map(queue => list(queue, keyword, mode))),
    ])
    if (token !== request) return
    overview.value = desk
    rows.value = Object.fromEntries(queues.map((queue, index) => [queue, results[index]]))
    if (!keyword && mode === 'all') activityRows.value = results.flatMap(page => page.items)
  } catch (cause) {
    if (token === request) error.value = cause instanceof Error ? cause.message : '工作台读取失败'
  } finally {
    if (token === request) loading.value = false
  }
}
watch([scope, query, updatedTicket], load, { immediate: true })
const { refresh, refreshing } = useDeskRefresh(() => { claimError.value = ''; void load() }, () => loading.value)
function submitSearch() {
  const next = input.value.trim()
  if (next === query.value) void load()
  else query.value = next
}
function shortcut(event: KeyboardEvent) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && searchField.value) {
    event.preventDefault()
    searchField.value.focus()
  }
}
onMounted(() => window.addEventListener('keydown', shortcut))
onScopeDispose(() => { window.removeEventListener('keydown', shortcut); request++ })

const groups = computed(() => {
  const seen = new Set<number>()
  function take(items: TicketQueueRow[]) {
    const result: TicketQueueRow[] = []
    for (const item of items) {
      if (result.length === visibleLimit) break
      if (seen.has(item.id)) continue
      seen.add(item.id)
      result.push(item)
    }
    return result
  }
  const attention = rows.value.attention?.items ?? []
  const active = rows.value.active?.items ?? []
  const follow = rows.value.follow_up?.items ?? []
  const claim = rows.value.claim?.items ?? []
  return [
    ...(scope.value !== 'claim' ? [
      { key: 'attention' as const, title: '买家有新进展', icon: 'message', note: '新回复和待审核重开', list: take(attention) },
      { key: 'active' as const, title: admin.value && scope.value === 'all' ? '正在跟进' : '我在跟进',
        icon: 'follow', note: '待核实与内部待办', list: take([...follow, ...active].filter(row => !attention.some(item => item.id === row.id))) },
    ] : []),
    ...(scope.value !== 'mine' ? [
      { key: 'claim' as const, title: '公共待领取', icon: 'tickets', note: '尚未分配负责人', list: take(claim) },
    ] : []),
  ]
})
const priority = computed(() => {
  if (loading.value || scope.value !== 'all' || query.value) return undefined
  const row = rows.value.attention?.items[0] ?? rows.value.follow_up?.items[0] ?? rows.value.active?.items[0]
  return row && (row.reopen_pending || buyerFollowedUp(row) || row.pending_follow_up_count || row.priority === '高') ? row : undefined
})
function status(row: TicketQueueRow, group: Queue) {
  if (row.reopen_pending) return '待审核重开'
  if (buyerFollowedUp(row)) return '买家已补充'
  if (group === 'claim' && row.can_claim) return '待领取'
  return row.status
}

const labels: Record<string, { label: string; icon: string; tone: string }> = {
  submitted: { label: '收到新工单', icon: 'tickets', tone: 'amber' },
  buyer_message: { label: '买家补充了信息', icon: 'message', tone: 'orange' },
  reopen_requested: { label: '买家申请重开', icon: 'refresh', tone: 'orange' },
  started: { label: '工单开始核实', icon: 'follow', tone: 'violet' },
  reply: { label: '客服已回复', icon: 'message', tone: 'blue' },
  completed: { label: '给出处理结果', icon: 'check', tone: 'green' },
  resolved: { label: '工单已解决', icon: 'check', tone: 'green' },
  closed: { label: '工单已关闭', icon: 'close', tone: 'gray' },
  reopened: { label: '工单已重开', icon: 'refresh', tone: 'violet' },
  reopen_rejected: { label: '重开申请未通过', icon: 'close', tone: 'gray' },
}
const activity = computed(() => {
  const events = [...new Map(activityRows.value.map(row => [row.id, row])).values()].flatMap(row => {
    const event = row.latest_event_kind === 'buyer_message' && row.status === '待核实'
      ? { label: '买家提交了问题', icon: 'message', tone: 'amber' }
      : labels[row.latest_event_kind ?? '']
    return event && row.latest_event_at ? [{ ...event, key: 'event-' + row.latest_event_id,
      id: row.id, title: row.title, stamp: row.latest_event_at }] : []
  })
  const assignments = (overview.value?.recent_assignments ?? []).map(item => ({
    key: 'assign-' + item.ticket_id + '-' + item.occurred_at, id: item.ticket_id, title: item.title,
    label: (item.action === 'transfer' ? '转派给' : '分配给') + item.assignee,
    icon: 'user', tone: 'violet', stamp: item.occurred_at,
  }))
  return [...events, ...assignments].sort((a,b) => Date.parse(b.stamp) - Date.parse(a.stamp)).slice(0, 5)
})

async function claim(row: TicketQueueRow) {
  if (claiming.value || !row.can_claim) return
  claiming.value = row.id
  claimError.value = ''
  try {
    updatedTicket.value = await api<SupportTicket>('/support/tickets/' + row.id + '/claim', {})
    await router.push(ticketLink(row, 'claim'))
  } catch (cause) {
    claimError.value = cause instanceof Error ? cause.message : '领取失败，请重试'
    void load()
  } finally {
    claiming.value = undefined
  }
}
</script>

<template>
  <section class="wb">
    <header class="wb-hero">
      <div>
        <h1>客服工作台<span aria-hidden="true"></span></h1>
        <p>先看买家有新进展的工单，再处理手上的待办。</p>
      </div>
      <div class="wb-day">
        <strong><DeskIcon name="calendar" />{{ date.format(new Date()) }}</strong>
        <small>{{ account?.display_name }} · {{ admin ? '管理员' : '普通客服' }}</small>
      </div>
      <button class="wb-refresh" title="刷新工作台" :disabled="loading || refreshing" @click="refresh"><DeskIcon name="refresh" /></button>
    </header>

    <DeskSpinner v-if="refreshing || (loading && !overview)" />
    <p v-else-if="error" class="error wb-feedback" role="alert">{{ error }} <button @click="refresh">重试</button></p>
    <template v-else-if="overview">
      <section v-if="priority" class="wb-priority" aria-label="优先跟进">
        <span class="wb-priority-label"><DeskIcon name="bolt" />优先跟进</span>
        <div>
          <strong>{{ priority.title }}</strong>
          <small>#{{ priority.id }} · {{ priority.reopen_pending || buyerFollowedUp(priority) ? status(priority, 'attention') :
            priority.pending_follow_up_count ? priority.pending_follow_up_count + ' 项待跟进' : '高优先级' }}
            <template v-if="priority.latest_event_at"> · {{ format(priority.latest_event_at) }}</template>
          </small>
        </div>
        <RouterLink class="wb-main-action" :to="ticketLink(priority)">
          {{ priority.can_process ? '继续处理' : '查看工单' }} <DeskIcon name="right" />
        </RouterLink>
      </section>

      <div class="wb-layout">
        <section class="wb-queues" aria-labelledby="wb-queue-title" :aria-busy="loading">
          <header class="wb-section-head">
            <h2 id="wb-queue-title">待处理队列</h2>
            <RouterLink :to="{ path: '/manage/tickets', query: { q: query || undefined } }">{{ query ? '查看全部搜索结果' : '查看全部工单' }} <DeskIcon name="right" /></RouterLink>
          </header>
          <div class="wb-tools">
            <div class="wb-scope" role="group" aria-label="队列范围">
              <button v-for="mode in modes" :key="mode.value" :aria-pressed="scope === mode.value" @click="scope = mode.value">{{ mode.label }}</button>
            </div>
            <form class="desk-search" @submit.prevent="submitSearch">
              <button type="submit" title="搜索待办"><DeskIcon name="search" /></button>
              <input ref="searchField" v-model="input" type="search" maxlength="100" aria-label="搜索工单、订单号"
                placeholder="搜索工单、订单号" @search="!input && submitSearch()">
              <kbd>Ctrl K</kbd>
            </form>
          </div>
          <div v-if="query" class="wb-search-result"><span>“{{ query }}” 的待办</span><button @click="input = ''; submitSearch()">清除搜索</button></div>
          <p v-if="claimError" role="alert" class="error wb-feedback">{{ claimError }}</p>
          <p v-if="loading" role="status" class="wb-empty">正在更新队列…</p>
          <template v-else>
            <section v-for="group in groups" :key="group.key" class="wb-group">
              <header :data-group="group.key">
                <h3><DeskIcon :name="group.icon" />{{ group.title }} <small v-if="group.list.length">{{ group.list.length }}</small></h3>
                <small>{{ group.note }}</small>
              </header>
              <p v-if="!group.list.length" class="wb-empty">{{ query ? '没有匹配的工单' : '暂无工单' }}</p>
              <div v-for="row in group.list" :key="row.id" class="wb-row">
                <RouterLink :to="ticketLink(row, group.key)" class="wb-row-link">
                  <span class="wb-id">#{{ row.id }}</span>
                  <span class="wb-row-title"><strong>{{ row.title }}</strong><small>{{ row.issue_type }} · {{ row.order_number }}</small></span>
                  <span class="wb-status" :data-status="status(row, group.key)">
                    <TicketMark v-if="status(row, group.key) === row.status" field="status" :value="row.status" />{{ status(row, group.key) }}
                  </span>
                  <time v-if="row.latest_event_at" :datetime="row.latest_event_at" :title="ticketTime(row.latest_event_at)">{{ format(row.latest_event_at) }}</time>
                  <span v-else></span><DeskIcon name="right" />
                </RouterLink>
                <button v-if="row.can_claim" class="wb-claim" :disabled="claiming !== undefined" @click="claim(row)">
                  {{ claiming === row.id ? '领取中…' : '领取' }}
                </button>
              </div>
              <footer v-if="(rows[group.key]?.total ?? 0) > visibleLimit || (group.key === 'active' && rows.follow_up?.total)">
                <RouterLink v-if="(rows[group.key]?.total ?? 0) > visibleLimit" :to="queueLink(group.key)">查看完整队列 <DeskIcon name="right" /></RouterLink>
                <RouterLink v-if="group.key === 'active' && rows.follow_up?.total" :to="queueLink('follow_up')">查看待跟进 <DeskIcon name="right" /></RouterLink>
              </footer>
            </section>
          </template>
          <footer v-if="scope !== 'claim' && !query" class="wb-other">
            <RouterLink :to="queueLink('waiting')">待买家确认 <small v-if="scope === 'all'">{{ overview.counts.waiting }}</small></RouterLink>
            <RouterLink :to="queueLink('resolved_today')">今日已解决 <small v-if="scope === 'all'">{{ overview.counts.resolved_today }}</small></RouterLink>
          </footer>
        </section>

        <aside class="wb-activity" aria-labelledby="wb-activity-title">
          <header><h2 id="wb-activity-title">最近活动</h2><DeskIcon name="assistant" /></header>
          <p>来自待办队列的最新进展{{ admin ? '和分派' : '' }}。</p>
          <p v-if="!activity.length" class="wb-empty">暂无活动记录</p>
          <ul v-else>
            <li v-for="item in activity" :key="item.key">
              <RouterLink :to="'/manage/tickets/' + item.id">
                <span class="wb-event-icon" :data-tone="item.tone"><DeskIcon :name="item.icon" /></span>
                <span class="wb-event-text"><strong>{{ item.label }}</strong><small>{{ item.title }} · #{{ item.id }}</small></span>
                <time :datetime="item.stamp" :title="ticketTime(item.stamp)">{{ format(item.stamp) }}</time>
              </RouterLink>
            </li>
          </ul>
        </aside>
      </div>
    </template>
  </section>
</template>
