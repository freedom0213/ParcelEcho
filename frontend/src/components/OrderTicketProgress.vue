<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, ticketTime, type BuyerTicket } from '../api/client'

const props = defineProps<{ number: string; ticketId?: number }>()
const tickets = ref<BuyerTicket[] | null>(null)
const visibleTickets = computed(() => tickets.value?.filter(ticket => !props.ticketId || ticket.id === props.ticketId) ?? [])
const pending = ref(false)
const error = ref('')
const confirming = ref<number>()
async function load() {
  if (pending.value) return
  pending.value = true
  error.value = ''
  try { tickets.value = await api<BuyerTicket[]>('/orders/' + encodeURIComponent(props.number) + '/tickets') }
  catch (cause) { error.value = cause instanceof Error ? cause.message : '读取工单失败' }
  finally { pending.value = false }
}
async function resolve(ticket: BuyerTicket) {
  if (pending.value) return
  pending.value = true
  error.value = ''
  try {
    const updated = await api<BuyerTicket>('/tickets/' + ticket.id + '/confirm-resolution', {})
    tickets.value = tickets.value?.map(current => current.id === updated.id ? updated : current) ?? null
    confirming.value = undefined
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '确认失败' }
  finally { pending.value = false }
}
onMounted(() => {
  void load()
  if (window.location.hash === '#verification') {
    document.getElementById('verification')?.scrollIntoView()
  }
})
</script>

<template>
  <section id="verification" class="panel" aria-labelledby="verification-title">
    <div class="sectionhead"><h2 id="verification-title">核实进度</h2>
      <button type="button" :disabled="pending" @click="load">刷新进度</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="!tickets" role="status">正在读取核实进度…</p>
    <p v-else-if="!tickets.length" class="muted">这笔订单暂无核实工单。</p>
    <p v-else-if="!visibleTickets.length" class="muted">这笔订单没有该核实工单。</p>
    <article v-for="ticket in visibleTickets" :key="ticket.id" class="ticket-progress">
      <div class="sectionhead"><h3>工单 #{{ ticket.id }}</h3><span class="status">{{ ticket.status }}</span></div>
      <ol>
        <li v-for="entry in ticket.events" :key="entry.id">
          <small>{{ ticketTime(entry.occurred_at) }}{{ entry.kind === 'reply' ? ' · 客服回复' : '' }}</small>
          <p>{{ entry.text }}</p>
        </li>
      </ol>
      <template v-if="ticket.status === '待买家确认'">
        <button v-if="confirming !== ticket.id" type="button" @click="confirming = ticket.id">确认已解决</button>
        <div v-else>
          <p>请在问题确实解决后结单。</p>
          <button type="button" :disabled="pending" @click="resolve(ticket)">确认结单</button>
          <button type="button" :disabled="pending" @click="confirming = undefined">取消</button>
        </div>
      </template>
    </article>
  </section>
</template>

<style scoped>
.ticket-progress + .ticket-progress { border-top:1px solid var(--line); padding-top:14px; margin-top:18px; }
ol { padding-left:23px; } li p { white-space:pre-wrap; margin:4px 0 10px; }
</style>
