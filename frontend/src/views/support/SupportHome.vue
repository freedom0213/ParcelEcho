<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { account, api, ticketTime, type SupportTicket, type TicketQueuePage, type TicketWorkbench } from '../../api/client'
import { buyerFollowedUp, isPublicTicketEvent, ticketTone, updatedTicket, useTicketResource } from './ticketQueue'
import DeskIcon from './DeskIcon.vue'
import StaffSelect from './StaffSelect.vue'
import DeskSpinner from './DeskSpinner.vue'
import { useDeskRefresh } from './useDeskRefresh'
import StaffLoading from './StaffLoading.vue'

type Queue = Exclude<keyof TicketWorkbench['counts'], 'feedback'>
const router = useRouter()
const admin = computed(() => account.value?.role === 'admin')
const { data: work, error, load, loading } = useTicketResource<TicketWorkbench>(() => '/support/ticket-workbench')
const queues = computed(() => {
  const labels: Record<Queue,string> = {
    attention: '买家反馈与重开', active: admin.value ? '全局待处理' : '我的待处理',
    mine_active: '我的待处理', follow_up: '待跟进', claim: '公共待领取',
    waiting: '等待买家确认', resolved_today: '今日已解决',
  }
  return (Object.keys(labels) as Queue[]).filter(key => admin.value || key !== 'mine_active')
    .map(value => ({ value, label: labels[value] + '　' + (work.value?.counts[value] ?? 0) }))
})
const chosen = ref<Queue>()
const queue = computed(() => chosen.value ?? queues.value.find(item => work.value?.counts[item.value])?.value ?? 'active')
const query = computed(() => {
  const params: Record<string,string> = { queue: queue.value }
  if (queue.value === 'mine_active') {
    params.queue = 'active'
    params.assignee = 'me'
  }
  return params
})
const selected = ref<number>()
const items = ref<TicketQueuePage>()
const problem = ref('')
const busy = ref(false)
const date = new Intl.DateTimeFormat('zh-CN',{month:'long',day:'numeric',weekday:'long',timeZone:'Asia/Shanghai'})
const stamp = new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Shanghai'})
const format = (s:string) => stamp.format(new Date(s))
const events: Record<string,string> = {
  submitted:'提交工单', buyer_message:'买家留言', started:'开始核实', reply:'客服回复', completed:'提供处理结果',
  resolved:'确认解决', closed:'关闭工单', reopen_requested:'申请重开', reopened:'重新开启', reopen_rejected:'拒绝重开',
}
const current = computed(() => items.value?.items.find(t => t.id === selected.value) ?? items.value?.items[0])
const preview = ref<SupportTicket>()
const previewError = ref('')
const publicEvents = computed(() => preview.value?.events.filter(isPublicTicketEvent).slice(-4).reverse() ?? [])
const revision = ref(0)
const { refresh, refreshing } = useDeskRefresh(() => {
  revision.value++
  void load()
}, () => loading.value || (!error.value && !problem.value &&
  (!items.value || Boolean(current.value && !preview.value && !previewError.value))))

// Ignore late responses if a queue or ticket was switched while loading.
watch([queue, () => Boolean(work.value), revision], async (_, __, onCleanup) => {
  if (!work.value) return
  let stale = false
  onCleanup(() => { stale = true })
  items.value = undefined
  if (!refreshing.value) selected.value = undefined
  problem.value = ''
  try {
    const params = new URLSearchParams({ ...query.value, page_size: '6' })
    const result = await api<TicketQueuePage>('/support/ticket-queue?' + params)
    if (!stale) items.value = result
  } catch (e) {
    if (!stale) problem.value = e instanceof Error ? e.message : '队列加载失败'
  }
})
watch(current, async (row, _, onCleanup) => {
  let stale = false
  onCleanup(() => { stale = true })
  if (!row) preview.value = undefined
  previewError.value = ''
  if (!row) return
  try {
    const result = await api<SupportTicket>('/support/tickets/' + row.id)
    if (!stale) preview.value = result
  } catch (e) {
    if (!stale) previewError.value = e instanceof Error ? e.message : '工单加载失败'
  }
})
const claimError = ref('')
async function claim(t: SupportTicket) {
  if (busy.value || !t.can_claim) return
  busy.value = true
  claimError.value = ''
  const destination = { path: '/manage/tickets/' + t.id, query: query.value }
  try {
    updatedTicket.value = await api<SupportTicket>(`/support/tickets/${t.id}/claim`, {})
    await router.push(destination)
  } catch (e) {
    claimError.value = e instanceof Error ? e.message : '领取失败，请重试'
    refresh()
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="dispatch">
    <header class="day">
      <h1>工作台</h1>
      <span>{{ date.format(new Date()) }}</span>
      <button title="刷新工作台" :disabled="busy || refreshing" @click="refresh"><DeskIcon name="refresh" /></button>
    </header>
    <DeskSpinner v-if="refreshing" />
    <p v-else-if="error || problem" role="alert">{{ error || problem }} <button @click="refresh">重试</button></p>
    <StaffLoading v-else-if="!work" label="正在读取任务…" />
    <template v-else>
      <p v-if="claimError" role="alert">{{ claimError }}</p>
      <div class="workspace">
        <div class="lineup">
          <div class="switch">
            <StaffSelect label="切换任务队列" :options="queues" :model-value="queue" :disabled="busy"
              @update:model-value="value => chosen = value" />
            <RouterLink :to="{ path:'/manage/tickets', query }">查看列表<DeskIcon name="right" /></RouterLink>
          </div>
          <StaffLoading v-if="!items" label="正在加载队列…" />
          <button v-for="t in items?.items" :key="t.id" class="task" :aria-pressed="t.id === current?.id"
            :disabled="busy" @click="selected = t.id">
            <span class="row-top"><span :data-tone="ticketTone(t.status)">{{ t.status }}</span>
              <time v-if="t.latest_event_at">{{ format(t.latest_event_at) }}</time>
            </span>
            <strong>{{ t.title }}</strong>
            <small>#{{ t.id }}　{{ t.order_number }} · {{ t.tracking_number || '暂无运单' }}</small>
            <small v-if="t.reopen_pending || buyerFollowedUp(t) || t.pending_follow_up_count">
              {{ t.reopen_pending ? '待审核重开' : buyerFollowedUp(t) ? '买家已补充' : '' }}
              {{ t.pending_follow_up_count ? t.pending_follow_up_count + ' 项待跟进' : '' }}
            </small>
          </button>
          <p v-if="items && !current">这个队列暂无工单</p>
          <RouterLink v-if="items && items.total > items.items.length" :to="{path:'/manage/tickets',query}">查看全部 {{ items.total }} 张工单</RouterLink>
        </div>
        <div v-if="current" class="reading" aria-live="polite">
          <p v-if="previewError" role="alert">{{ previewError }} <button @click="refresh">重试</button></p>
          <StaffLoading v-else-if="!preview" label="正在读取工单…" />
          <div v-else :key="preview.id" class="preview-body" :aria-busy="preview.id !== current.id" :inert="preview.id !== current.id">
            <div class="case-id">工单 #{{ preview.id }}　/　{{ preview.issue_type }}</div>
            <h2>{{ preview.title }}</h2>
            <div class="facts">
              <span :data-tone="ticketTone(preview.status)">{{ preview.status }}</span>
              <span>{{ preview.priority }}优先级</span>
              <span>{{ preview.assignee?.display_name || '未分配' }}</span>
            </div>
            <div class="links">
              <RouterLink :to="'/manage/orders/' + encodeURIComponent(preview.order_number)">
                <DeskIcon name="orders" />{{ preview.order_number }}
              </RouterLink>
              <RouterLink v-if="preview.parcel_id" :to="'/manage/parcels/' + preview.parcel_id">
                <DeskIcon name="parcels" />{{ preview.tracking_number || '查看物流' }}
              </RouterLink>
              <span v-else-if="preview.tracking_number">{{ preview.tracking_number }}</span>
            </div>
            <h3>买家反馈</h3>
            <p class="message">{{ preview.question || '暂无买家原话' }}</p>
            <div class="actions">
              <button v-if="preview.can_claim" class="primary" :disabled="busy" @click="claim(preview)">
                {{ busy ? '领取中…' : '领取并打开' }}
              </button>
              <RouterLink :class="{primary:!preview.can_claim}" :to="{path:'/manage/tickets/'+preview.id,query}">
                {{ preview.can_process ? '进入处理' : '查看详情' }}<DeskIcon name="right" />
              </RouterLink>
            </div>
            <h3 v-if="publicEvents.length">最近公开进展</h3>
            <ol>
              <li v-for="event in publicEvents" :key="event.id">
                <strong>{{ events[event.kind] }}</strong><time :title="ticketTime(event.occurred_at)">{{ format(event.occurred_at) }}</time>
                <p v-if="event.text !== preview.question">{{ event.text }}</p>
              </li>
            </ol>
          </div>
        </div>
        <div v-else-if="items" class="reading">
          <h2>其他队列</h2>
          <button v-for="item in queues.filter(q => q.value !== queue && work?.counts[q.value])" :key="item.value"
            class="alternative" @click="chosen = item.value">{{ item.label }} <DeskIcon name="right" /></button>
          <RouterLink to="/manage/tickets">查看全部工单 <DeskIcon name="right" /></RouterLink>
        </div>
      </div>
      <section v-if="admin && work.recent_assignments.length" class="assignments">
        <h3>近期分派</h3>
        <RouterLink v-for="item in work.recent_assignments" :key="item.ticket_id + item.occurred_at" :to="'/manage/tickets/'+item.ticket_id">
          {{ item.title }} · {{ item.action === 'transfer' ? '转派给' : '分配给' }} {{ item.assignee }} <time>{{ ticketTime(item.occurred_at) }}</time>
        </RouterLink>
      </section>
    </template>
  </section>
</template>

<style scoped>
.dispatch { max-width: 1540px; margin: auto; padding: 36px var(--space) 64px; }
.day,.switch,.row-top,.facts,.links,.actions { display: flex; align-items: center; gap: 16px; }
.day { margin-bottom: 34px; }
.day h1 { margin: 0; font-size: 26px; letter-spacing: -.025em; }
.day span,.case-id,time,.facts,.dispatch small,.links { color: var(--muted); font-size: 13px; }
.day span { margin-left: auto; }
.dispatch :is(button,a) { display: inline-flex; align-items: center; gap: 6px; border: none; border-radius: 6px; background: transparent; color: inherit; padding: 0; text-decoration: none; }
.dispatch a:hover { text-decoration: underline; text-underline-offset: 4px; }
.day button { padding: 7px; color: var(--muted); }
.workspace { display: grid; grid-template-columns: minmax(330px,36%) minmax(0,1fr); }
.lineup { padding-right: clamp(24px,3vw,58px); }
.switch { justify-content: space-between; margin-bottom: 14px; gap: 4px; }
.switch a { font-size: 13px; white-space: nowrap; color: var(--muted); }
.switch :deep(.staff-select) { width: auto; }
.switch :deep(.staff-select-label) { position: absolute; clip-path: inset(50%); }
.dispatch .switch :deep(button.staff-select-trigger) { color: var(--staff-ink); background: transparent; padding: 0 5px 0 0; margin: 0; border: 0; font-size: 17px; font-weight: 600; }
.dispatch button.task { position: relative; width: 100%; display: grid; gap: 7px; text-align: left; padding: 16px; margin-bottom: 4px; border-radius: 9px; }
.task strong { font-size: 15px; font-weight: 600; overflow-wrap: anywhere; }
.dispatch button.task:hover,.dispatch .day button:hover { background: var(--soft); }
.dispatch button.task[aria-pressed=true] strong { color: light-dark(#b64316,#ffa279); }
.task[aria-pressed=true]::before { content:''; position:absolute; left:0; width:3px; height:32px; top:calc(50% - 16px); background:var(--accent); border-radius:3px; }
.row-top { justify-content: space-between; font-size: 13px; }
.dispatch time { font-size: 12px; font-variant-numeric: tabular-nums; }
[data-tone]::before { content:''; display:inline-block; width:8px; height:8px; background:var(--dot,var(--muted)); border-radius:50%; margin-right:7px; }
[data-tone=amber] { --dot:#eaa230; }
[data-tone=blue] { --dot:#5786ee; }
[data-tone=green] { --dot:#12ac87; }
[data-tone=violet] { --dot:#a07aea; }
.reading { border-left: 1px solid var(--line); padding: 8px 0 0 clamp(32px,5vw,92px); overflow-wrap:anywhere; }
.reading h2 { font-size: clamp(21px,1.7vw,27px); line-height:1.45; margin: 10px 0; }
.facts,.links { flex-wrap: wrap; gap: 8px 22px; }
.links { margin-top: 18px; }
.links a { color: var(--staff-ink); font-size: 14px; }
.links svg { color: var(--muted); }
.dispatch h3 { font-size: 16px; margin: 34px 0 12px; }
.message { font-size: 16px; line-height: 1.85; max-width: 44em; white-space: pre-wrap; margin: 0; }
.actions { margin-top: 24px; gap: 22px; padding-bottom: 32px; border-bottom:1px solid var(--line); }
.dispatch .actions .primary { background:var(--staff-ink); color:var(--staff-canvas); font-weight: 500; border-radius: 8px; padding: 9px 17px; font-size: 14px; }
.actions .primary:hover { opacity:.85; }
.dispatch ol { list-style:none; padding:0; margin-top:22px; }
.dispatch li { position:relative; padding: 0 0 24px 24px; }
.dispatch li:not(:last-child)::before { content:''; position:absolute; top:10px; left:4px; height:100%; border-left:1px solid var(--edge); }
.dispatch li::after { content:''; position:absolute; top:7px; left:0; width:9px; height:9px; border-radius:50%; background:var(--edge); box-shadow:0 0 0 4px var(--staff-canvas); }
.dispatch li:first-child::after { background:var(--accent); }
.dispatch li time { margin-left:16px; }
.dispatch li p { color:var(--muted); margin: 4px 0 0; white-space:pre-wrap; }
.dispatch [role=alert] { color:var(--danger); }
.dispatch .alternative,.assignments a { display:flex; padding:12px 0; }
@media(max-width:1000px) {
  .workspace { display:block; }
  .lineup { padding:0; }
  .reading { border:0; border-top:1px solid var(--line); padding:20px 0; margin-top:16px; }
  .dispatch { padding-block:22px; }
  .day { margin-bottom:18px; }
  .dispatch button.task { padding:10px; gap:3px; }
}
.preview-body { animation: preview-enter 165ms ease-out; }
.preview-body[aria-busy=true] { opacity: .55; transition: opacity 180ms 100ms; }
@keyframes preview-enter { from { opacity: .65; transform: translateY(3px); } }
@media (prefers-reduced-motion: reduce) { .preview-body { animation: none; } }
</style>
