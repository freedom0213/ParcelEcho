<script setup lang="ts">
import { computed } from 'vue'
import { type AssistantReply } from '../../api/assistantBusiness'
import BuyerIcon from './BuyerIcon.vue'
import { shipmentTone } from './shipmentStatus'

const props = defineProps<{ reply: AssistantReply; compact?: boolean }>()
const parcels = computed(() => props.reply.parcels ?? [])
const signatures = computed(() => props.reply.signatures ?? [])
const orders = computed(() => (props.reply.orders ?? []).filter(order => !parcels.value.some(parcel => parcel.number === order.number)))
const counts = computed(() => {
  return [
    { status:'运输中', tone:'blue' }, { status:'待取件', tone:'violet' },
    { status:'已签收', tone:'green' }, { status:'运输异常', tone:'orange' },
  ].map(item => ({ ...item, count:parcels.value.filter(parcel => shipmentTone(parcel.status) === item.tone).length }))
})
const hasException = computed(() => counts.value.some(item => item.tone === 'orange' && item.count))

function evidenceText(value: boolean | null | undefined) {
  return value === true ? '已获取' : value === false ? '未查到' : '未获取'
}
</script>

<template>
  <div v-if="parcels.length || signatures.length || (!compact && orders.length)" class="business-results">
    <section v-if="parcels.length > 1" class="business-card">
      <h3>{{ compact ? '本轮物流概况' : '已查询的包裹' }} <small>{{ parcels.length }} 件</small></h3>
      <div class="shipment-stats">
        <span v-for="item in counts" :key="item.status" class="tone" :class="item.tone">{{ item.status }} <strong>{{ item.count }}</strong></span>
      </div>
      <p v-if="hasException" class="exception-note">有包裹出现异常，可打开对应物流详情查看最近扫描。</p>
    </section>
    <section v-for="parcel in (compact && parcels.length > 1 ? parcels.filter(item => shipmentTone(item.status) === 'orange') : parcels)" :key="parcel.number" class="business-card">
      <h3><span class="business-icon"><BuyerIcon name="box" /></span>{{ parcel.product }}</h3>
      <small>{{ parcel.number }} · {{ parcel.tracking_number }}</small>
      <span class="tone" :class="shipmentTone(parcel.status)">{{ parcel.status }}</span>
      <p v-if="parcel.scans[0]">{{ parcel.scans[0].location }} <small>{{ parcel.scans[0].occurred_at.slice(0,16).replace('T',' ') }}</small></p>
      <details v-if="!compact && parcel.scans.length > 1">
        <summary>最近 {{ parcel.scans.length }} 条扫描</summary>
        <ol><li v-for="(scan, index) in parcel.scans" :key="index">
          <strong>{{ scan.status }} · {{ scan.location }}</strong>
          <small>{{ scan.occurred_at.slice(0,16).replace('T',' ') }}</small>
        </li></ol>
      </details>
      <RouterLink :to="{ path:'/buyer/tracking', query:{ order:parcel.number } }">查看物流 <BuyerIcon name="arrow" /></RouterLink>
    </section>
    <section v-for="signature in signatures" :key="signature.order_number" class="business-card">
      <h3><span class="business-icon"><BuyerIcon name="check" /></span>签收核对 · {{ signature.order_number }}</h3>
      <p>{{ signature.scan.status }} · {{ signature.scan.location }}</p>
      <small>{{ signature.scan.occurred_at.slice(0,16).replace('T',' ') }}</small>
      <dl v-if="compact" class="evidence-grid">
        <dt>驿站代收记录</dt><dd>{{ evidenceText(signature.station_scan) }}</dd>
        <dt>实际入库凭证</dt><dd>{{ evidenceText(signature.station_intake) }}</dd>
        <dt>驿站取件登记</dt><dd>{{ evidenceText(signature.pickup_record) }}</dd>
        <dt>本人取件凭证</dt><dd>{{ signature.pickup_record ? '有登记，身份未核实' : evidenceText(signature.pickup_record) }}</dd>
        <template v-if="signature.door_proof != null"><dt>上门签收凭证</dt><dd>{{ evidenceText(signature.door_proof) }}</dd></template>
      </dl>
      <ul v-if="compact && signature.evidence.length"><li v-for="(item, index) in signature.evidence" :key="index">{{ item }}</li></ul>
      <p v-if="signature.pending">待核实：{{ signature.pending }}</p>
      <RouterLink :to="{ path:'/buyer/tracking', query:{ order:signature.order_number } }">查看关联物流 <BuyerIcon name="arrow" /></RouterLink>
    </section>
    <section v-if="!compact && orders.length" class="business-card">
      <h3>{{ parcels.length ? '其余已查到的订单' : '已查到的订单' }} <small>{{ orders.length }} 笔</small></h3>
      <ul><li v-for="order in orders" :key="order.number">
        <RouterLink :to="{ path:'/buyer/tracking', query:{ order:order.number } }">{{ order.product }} · {{ order.number }} <BuyerIcon name="arrow" /></RouterLink>
      </li></ul>
    </section>
  </div>
</template>

<style scoped>
.business-results { display:grid; gap:8px; margin-top:10px; min-width:0; }
.business-card { display:grid; justify-items:start; gap:6px; min-width:0; padding:10px 12px; border:1px solid var(--edge); border-radius:10px; background:var(--soft); font-size:13px; color:var(--subtle); overflow-wrap:anywhere; }
.business-card h3 { display:flex; align-items:center; flex-wrap:wrap; gap:6px; margin:0; font-size:13px; }
.business-icon { display:grid; place-items:center; width:25px; height:25px; border-radius:7px; background:var(--soft); color:var(--blue); }
.business-icon svg,.business-card a svg { width:15px; }
.business-card p,.business-card ul,.business-card ol { margin:0; }
.business-card small { color:var(--subtle); }
.business-card ul,.business-card ol { padding-left:17px; }
.business-card li + li { margin-top:4px; }
.business-card ol small { display:block; }
.business-card a { display:inline-flex; align-items:center; gap:4px; color:var(--blue); font-size:12px; text-decoration:none; }
.business-card a:hover { text-decoration:underline; }
.business-card summary { color:var(--subtle); cursor:pointer; font-size:12px; }
.shipment-stats { display:flex; flex-wrap:wrap; gap:4px; }
.tone { padding:2px 6px; border-radius:5px; color:var(--subtle); background:var(--soft); font-size:11px; }
.tone.blue { color:var(--blue); background:var(--soft); }.tone.green { color:var(--green); background:var(--soft); }
.tone.violet { color:var(--purple); background:var(--soft); }.tone.orange { color:var(--orange); background:var(--soft); }
.exception-note { color:var(--orange); }
.evidence-grid { width:100%; display:grid; grid-template-columns:max-content minmax(0,1fr); gap:4px 7px; margin:0; padding:5px 0; border-block:1px solid var(--edge); font-size:12px; }
.evidence-grid dt { color:var(--subtle); }
.evidence-grid dd { margin:0; }
</style>
