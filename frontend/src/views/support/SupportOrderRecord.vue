<script setup lang="ts">
import { computed } from 'vue'
import { money, ticketTime, type SupportOrderDetail } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import StaffLoading from './StaffLoading.vue'
import { ticketTone, useTicketResource } from './ticketQueue'

const props = defineProps<{ number: string; compact?: boolean }>()
const { data, loading, error, load } = useTicketResource<SupportOrderDetail>(
  () => '/support/orders/' + encodeURIComponent(props.number), '订单读取失败。',
)
const tickets = computed(() => props.compact ? data.value?.tickets.slice(0, 4) : data.value?.tickets)
</script>

<template>
  <StaffLoading v-if="loading && !data" label="正在读取订单…" />
  <div v-if="error" role="alert">
    <p class="error">{{ error }}</p>
    <Button type="button" variant="outline" size="sm" :disabled="loading" @click="load">重新读取</Button>
  </div>
  <div v-if="data" class="order-record" :aria-busy="loading">
    <section>
      <h2>订单信息</h2>
      <dl class="order-facts">
        <div><dt>商品</dt><dd>{{ data.product }}<small>{{ data.specification }}</small></dd></div>
        <div><dt>买家（脱敏）</dt><dd>{{ data.buyer_label }}</dd></div>
        <div><dt>下单日期</dt><dd>{{ data.ordered_on }}</dd></div>
        <div><dt>商品数量</dt><dd>{{ data.quantity }}</dd></div>
        <div><dt>订单金额</dt><dd>{{ money(data.total_cents) }}</dd></div>
        <div><dt>物流状态</dt><dd>{{ data.status }}</dd></div>
      </dl>
    </section>
    <section>
      <h2>关联包裹 <small>{{ data.package_count }} 件</small></h2>
      <p v-if="!data.packages.length" class="muted">该订单暂无运单。</p>
      <ul v-else class="order-related">
        <li v-for="item in data.packages" :key="item.tracking_number">
          <div><strong>{{ item.tracking_number }}</strong><small>{{ item.carrier || '暂无承运商' }}</small></div>
          <div>{{ item.status }}<small>{{ item.last_scan_at ? ticketTime(item.last_scan_at) : '暂无物流扫描' }}</small></div>
        </li>
      </ul>
    </section>
    <section>
      <h2>关联工单 <small>{{ data.ticket_count }} 张</small></h2>
      <p v-if="!tickets?.length" class="muted">该订单暂无关联工单。</p>
      <ul v-else class="order-related">
        <li v-for="ticket in tickets" :key="ticket.id">
          <RouterLink class="staff-ticket-title" :to="'/manage/tickets/' + ticket.id">#{{ ticket.id }} · {{ ticket.title }}</RouterLink>
          <span class="ticket-badge" :data-tone="ticketTone(ticket.status)">{{ ticket.status }}</span>
        </li>
      </ul>
      <p v-if="compact && data.tickets.length > 4" class="muted">其余工单可在完整订单详情中查看。</p>
    </section>
  </div>
</template>

<style scoped>
.order-record { display: grid; gap: 20px; }
.order-record section + section { border-top: 1px solid var(--staff-line); padding-top: 14px; }
.order-record h2 { margin: 0 0 10px; font-size: 16px; }
.order-record h2 small, .order-record small { color: var(--staff-muted); font-weight: 400; }
.order-facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 132px), 1fr)); gap: 10px 14px; margin: 0; }
.order-facts dt { color: var(--staff-muted); font-size: 13px; }
.order-facts dd { margin: 3px 0 0; overflow-wrap: anywhere; }
.order-facts small, .order-related small { display: block; }
.order-related { padding: 0; margin: 0; list-style: none; }
.order-related li { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: start; gap: 4px 12px;
  padding: 8px 0; overflow-wrap: anywhere; }
.order-related li + li { border-top: 1px solid var(--staff-line); }
</style>
