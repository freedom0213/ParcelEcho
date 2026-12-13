<script setup lang="ts">
import { useRoute } from 'vue-router'
import { ticketTime, type SupportParcelRow } from '../../api/client'
import LookupList from './LookupList.vue'
import ShippingDot from './ShippingDot.vue'
import DeskIcon from './DeskIcon.vue'

const route = useRoute()
const parcelLink = (id: number) => ({ path: '/manage/parcels/' + id, query: route.query })
</script>

<template>
  <!-- @vue-generic {SupportParcelRow} -->
  <LookupList kind="parcels" :columns="['运单与订单','物流状态','最近扫描','承运商与买家','异常提示','工单','详情']">
    <template #default="{items}">
      <tr v-for="parcel in items" :key="parcel.id">
        <th scope="row">
          <RouterLink :to="parcelLink(parcel.id)">{{ parcel.tracking_number }}</RouterLink>
          <small><RouterLink :to="'/manage/orders/' + encodeURIComponent(parcel.order_number)">{{ parcel.order_number }}</RouterLink></small>
        </th>
        <td class="lookup-status"><ShippingDot :status="parcel.status" />{{ parcel.status }}</td>
        <td class="lookup-scan">{{ parcel.last_location || '暂无物流扫描' }}
          <small v-if="parcel.last_scan_at">{{ ticketTime(parcel.last_scan_at) }}</small>
        </td>
        <td>{{ parcel.carrier || '暂无承运商' }}<small>{{ parcel.buyer_label }}</small></td>
        <td class="lookup-alert"><span v-if="parcel.alerts.length">{{ parcel.alerts.join(' · ') }}</span><span v-else class="muted">—</span></td>
        <td class="lookup-count">{{ parcel.ticket_count }} 张</td>
        <td class="lookup-action"><RouterLink :aria-label="'运单详情 ' + parcel.tracking_number" :to="parcelLink(parcel.id)"><DeskIcon name="right" /></RouterLink></td>
      </tr>
    </template>
  </LookupList>
</template>
