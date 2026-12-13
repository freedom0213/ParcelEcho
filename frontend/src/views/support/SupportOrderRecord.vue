<script setup lang="ts">
import { useRoute } from 'vue-router'
import { money, ticketTime, type SupportOrderDetail } from '../../api/client'
import DeskIcon from './DeskIcon.vue'
import DeskSpinner from './DeskSpinner.vue'
import ShippingDot from './ShippingDot.vue'
import RelatedTickets from './RelatedTickets.vue'
import { useTicketResource } from './ticketQueue'
import { useDeskRefresh } from './useDeskRefresh'
import './record.css'

const props = defineProps<{ number: string; compact?: boolean }>()
const route = useRoute()
const { data, loading, error, load } = useTicketResource<SupportOrderDetail>(
  () => '/support/orders/' + encodeURIComponent(props.number), '订单读取失败。',
)
const { refreshing, refresh } = useDeskRefresh(load, () => loading.value)
</script>

<template>
  <div class="order-sheet" :class="{ preview: compact }" :aria-busy="loading">
    <header v-if="!compact" class="record-path">
      <RouterLink :to="{ path: '/manage/orders', query: route.query }">订单</RouterLink>
      <DeskIcon name="right" />{{ number }}
      <button class="square" title="刷新订单" :disabled="loading || refreshing" @click="refresh"><DeskIcon name="refresh" /></button>
    </header>
    <DeskSpinner v-if="refreshing || (loading && !data)" />
    <p v-else-if="error" class="error" role="alert">{{ error }} <button @click="load">重新读取</button></p>
    <template v-else-if="data">
      <header class="record-summary">
        <div>
          <div class="record-title">
            <component :is="compact ? 'h2' : 'h1'">{{ data.product }}</component>
            <span class="record-state"><ShippingDot :status="data.status" />{{ data.status }}</span>
          </div>
          <p><span v-if="data.specification">{{ data.specification }}</span><span>× {{ data.quantity }}</span></p>
        </div>
        <div class="order-total"><small>订单金额</small><strong>{{ money(data.total_cents) }}</strong></div>
      </header>
      <dl class="order-parties">
        <dt>买家（脱敏）</dt><dd>{{ data.buyer_label }}</dd>
        <dt>下单日期</dt><dd>{{ data.ordered_on }}</dd>
      </dl>
      <div class="record-columns">
        <section class="record-group">
          <h2>关联包裹 <small>{{ data.package_count }} 件</small></h2>
          <p v-if="!data.packages.length" class="record-note">该订单暂无运单</p>
          <RouterLink v-for="item in data.packages" :key="item.id" class="record-link" :to="'/manage/parcels/' + item.id">
            <span>
              <strong>{{ item.tracking_number }}</strong>
              <small>{{ item.carrier || '暂无承运商' }}</small>
              <small>{{ item.last_scan_at ? '最近扫描 ' + ticketTime(item.last_scan_at) : '暂无物流扫描' }}</small>
            </span>
            <span class="record-state"><ShippingDot :status="item.status" />{{ item.status }}</span>
            <DeskIcon name="right" />
          </RouterLink>
        </section>
        <RelatedTickets :tickets="data.tickets" :compact="compact" />
      </div>
    </template>
  </div>
</template>
