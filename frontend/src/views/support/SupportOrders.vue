<script setup lang="ts">
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import type { SupportOrderRow } from '../../api/client'
import LookupList from './LookupList.vue'
import ShippingDot from './ShippingDot.vue'
import SupportDialog from './SupportDialog.vue'
import SupportOrderRecord from './SupportOrderRecord.vue'
import DeskIcon from './DeskIcon.vue'

const route = useRoute()
const preview = ref<string>()
const orderLink = (number: string) => ({ path: '/manage/orders/' + encodeURIComponent(number), query: route.query })
</script>

<template>
  <!-- @vue-generic {SupportOrderRow} -->
  <LookupList kind="orders" :columns="['商品与订单号','物流状态','运单号','买家（脱敏）','下单日期','关联工单','操作']">
    <template #default="{items}">
      <tr v-for="order in items" :key="order.number">
        <th scope="row" class="lookup-product">
          <RouterLink :to="orderLink(order.number)">{{ order.product }}<small>{{ order.number }}</small></RouterLink>
        </th>
        <td class="lookup-status"><ShippingDot :status="order.status" />{{ order.status }}
          <small v-if="order.has_exception && order.status !== '运输异常'" class="lookup-alert">含异常包裹</small>
        </td>
        <td>{{ order.tracking_number || (order.package_count > 1 ? '多包裹' : '暂无运单') }}
          <small>{{ order.package_count }} 件包裹</small>
        </td>
        <td>{{ order.buyer_label }}</td>
        <td>{{ order.ordered_on }}</td>
        <td class="lookup-count">{{ order.ticket_count }} 张</td>
        <td class="lookup-action">
          <button type="button" :aria-label="'预览订单 ' + order.number" @click="preview = order.number">快速预览</button>
          <RouterLink :aria-label="'订单详情 ' + order.number" :to="orderLink(order.number)"><DeskIcon name="right" /></RouterLink>
        </td>
      </tr>
    </template>
  </LookupList>
  <SupportDialog v-if="preview" drawer :title="'订单 ' + preview" description="订单快速预览" @close="preview = undefined">
    <SupportOrderRecord :number="preview" compact />
    <template #actions><RouterLink class="lookup-open" :to="orderLink(preview)">查看完整详情</RouterLink></template>
  </SupportDialog>
</template>
