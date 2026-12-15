<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { api, type BuyerTicket, type Order, type ParcelChoice } from '../../api/client'
import BuyerIcon from './BuyerIcon.vue'
import BuyerProduct from './BuyerProduct.vue'
import { buyerTheme } from './buyerTheme'
import BuyerTicketBadge from './BuyerTicketBadge.vue'

const props = defineProps<{ orderNumber?: string; parcelId?: number; investigationId?: string; initialDescription?: string; embedded?: boolean }>()
const emit = defineEmits<{ close: []; created: [ticket: BuyerTicket] }>()
const dialog = ref<HTMLDialogElement>()
const reviewHeading = ref<HTMLElement>()
const review = ref(false)
const orders = ref<Order[]>([])
const selected = ref(props.orderNumber ?? '')
const selectedOrder = computed(() => orders.value.find(item => item.number === selected.value))
const parcels = ref<ParcelChoice[]>([])
const chosenParcel = ref<number | ''>('')
const parcelLoading = ref(false)
const parcelError = ref('')
const parcelReload = ref(0)
const readyForParcel = computed(() => !parcelLoading.value && !parcelError.value
  && (parcels.value.length <= 1 || !props.investigationId && Boolean(chosenParcel.value)))
const search = ref('')
const matching = computed(() => {
  const needle = search.value.trim().toLowerCase()
  return orders.value.filter(item => [item.product, item.number, item.tracking_number].some(value => value?.toLowerCase().includes(needle)))
})
const kinds = ['签收核实', '物流异常', '包裹破损', '订单问题', '其他订单问题']
const kind = ref(props.investigationId ? '签收核实' : '')
const title = ref(props.investigationId ? '包裹签收核实' : '')
const description = ref(props.initialDescription?.slice(0, 1500) ?? '')
const loading = ref(false)
const loadError = ref('')
const pending = ref(false)
const error = ref('')
const result = ref<BuyerTicket>()
const valid = computed(() => Boolean(selectedOrder.value && readyForParcel.value && kind.value && title.value.trim() && description.value.trim()))
const selectedParcelLabel = computed(() => parcels.value.find(row => row.id === chosenParcel.value)?.tracking_number)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    orders.value = await api<Order[]>('/orders')
    if (!selectedOrder.value) selected.value = ''
  } catch (cause) {
    loadError.value = cause instanceof Error ? cause.message : '暂时无法读取订单。'
  } finally {
    loading.value = false
  }
}
function close() {
  if (pending.value) return
  if (props.embedded) emit('close')
  else dialog.value?.close()
}
async function submit() {
  if (pending.value || !valid.value || !review.value) return
  pending.value = true
  error.value = ''
  const draft = { title: title.value.trim(), issue_type: kind.value, text: description.value.trim() }
  try {
    result.value = props.investigationId
      ? await api<BuyerTicket>('/investigations/' + encodeURIComponent(props.investigationId) + '/ticket', draft)
      : await api<BuyerTicket>('/buyer/tickets', { ...draft, order_number: selected.value, parcel_id: chosenParcel.value || undefined })
    emit('created', result.value)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '暂时无法创建工单。'
  } finally {
    pending.value = false
  }
}
watch([selectedOrder, parcelReload], async ([order], _old, onCleanup) => {
  chosenParcel.value = ''
  parcels.value = []
  parcelError.value = ''
  parcelLoading.value = Boolean(order)
  if (!order) return
  let active = true
  onCleanup(() => { active = false })
  try {
    const rows = await api<ParcelChoice[]>('/orders/' + encodeURIComponent(order.number) + '/parcels')
    if (!active) return
    parcels.value = rows
    if (rows.length === 1) chosenParcel.value = rows[0]!.id
    else if (props.parcelId && rows.some(row => row.id === props.parcelId)) chosenParcel.value = props.parcelId
  } catch (cause) {
    if (active) parcelError.value = cause instanceof Error ? cause.message : '无法读取关联运单。'
  } finally {
    if (active) parcelLoading.value = false
  }
}, { immediate: true })
function goReview() {
  if (!valid.value || pending.value) return
  error.value = ''
  review.value = true
  void nextTick(() => reviewHeading.value?.focus())
}
onMounted(() => { if (!props.embedded) dialog.value?.showModal(); void load() })
</script>

<template>
  <Teleport to="body" :disabled="embedded">
    <component :is="embedded ? 'section' : 'dialog'" ref="dialog" class="create-ticket buyer-ui" :class="{ embedded }" :data-buyer-theme="buyerTheme" :aria-labelledby="embedded ? undefined : 'create-ticket-title'"
      @cancel="pending && $event.preventDefault()" @close="emit('close')">
      <header v-if="!embedded" class="heading">
        <h2 id="create-ticket-title">{{ result ? '工单已提交' : '创建工单' }}</h2>
        <button class="icon-close" type="button" aria-label="关闭" :disabled="pending" @click="close">×</button>
      </header>
      <div v-if="!result" class="create-steps" aria-label="提交步骤"><b :aria-current="!review ? 'step' : undefined">01 填写信息</b><i></i><b :aria-current="review ? 'step' : undefined">02 确认提交</b></div>
      <div v-if="result" class="success">
        <p role="status">工单 #{{ result.id }} <BuyerTicketBadge :status="result.status" /></p>
        <div class="actions">
          <button class="button" type="button" @click="close">返回原页面</button>
          <RouterLink class="button primary" :to="{ path: '/buyer/tickets/' + result.id }" @click="close">查看工单详情</RouterLink>
        </div>
      </div>
      <form v-else-if="!review" @submit.prevent="goReview">
        <fieldset class="orders" :disabled="pending">
          <legend>关联订单</legend>
          <p v-if="loading" role="status">正在读取你的订单…</p>
          <p v-else-if="loadError" role="alert">{{ loadError }} <button type="button" class="inline" @click="load">重试</button></p>
          <div v-else-if="selectedOrder" class="order-summary">
            <BuyerProduct :product="selectedOrder.product" />
            <div><strong>{{ selectedOrder.product }}</strong><small>{{ selectedOrder.number }}<template v-if="parcels.length === 1"> · {{ parcels[0]?.tracking_number }}</template></small></div>
            <button v-if="!investigationId" type="button" class="inline" @click="selected = ''; search = ''">更换</button>
          </div>
          <p v-else-if="investigationId" role="alert">当前调查没有可关联的订单，请回到对话确认订单。</p>
          <template v-else>
            <input v-model="search" type="search" aria-label="搜索关联订单" placeholder="搜索商品名、订单号或运单号">
            <div class="options">
              <button v-for="item in matching" :key="item.number" class="order-summary" type="button" @click="selected = item.number">
                <BuyerProduct :product="item.product" />
                <span><strong>{{ item.product }}</strong><small>{{ item.number }}<template v-if="item.tracking_number"> · {{ item.tracking_number }}</template> · {{ item.status }}</small></span>
              </button>
              <p v-if="!matching.length">没有匹配的订单。</p>
            </div>
          </template>
        </fieldset>
        <p v-if="parcelLoading" role="status">正在读取关联运单…</p>
        <p v-else-if="parcelError" role="alert">{{ parcelError }} <button type="button" class="inline" @click="parcelReload++">重试</button></p>
        <p v-else-if="parcels.length > 1 && investigationId" role="status">该订单有多个包裹。请从「我的工单」创建工单并选择目标运单。</p>
        <label v-else-if="parcels.length > 1">目标包裹
          <select v-model="chosenParcel" required :disabled="pending">
            <option value="" disabled>请选择问题对应的运单</option>
            <option v-for="item in parcels" :key="item.id" :value="item.id">{{ item.tracking_number }} · {{ item.status }}</option>
          </select>
        </label>
        <fieldset class="type-options" :disabled="pending"><legend>问题类型</legend><div><label v-for="item in kinds" :key="item"><input v-model="kind" type="radio" name="buyer-ticket-kind" :value="item" required>{{ item }}</label></div></fieldset>
        <label>工单标题<input v-model="title" maxlength="80" required :disabled="pending" placeholder="简要概括需要解决的问题"></label>
        <label>问题描述 <small>{{ description.length }} / 1500</small><textarea v-model="description" maxlength="1500" rows="4" required :disabled="pending" placeholder="请描述遇到的情况和希望获得的帮助"></textarea></label>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <div class="actions">
          <button type="button" class="button" :disabled="pending" @click="close">取消</button>
          <button type="submit" class="button primary" :disabled="pending || !valid">下一步 <BuyerIcon name="arrow" /></button>
        </div>
      </form>
      <form v-else class="create-review" @submit.prevent="submit">
        <h3 ref="reviewHeading" tabindex="-1">确认工单信息</h3>
        <dl><dt>关联订单</dt><dd>{{ selectedOrder?.product }} · {{ selected }}<template v-if="selectedParcelLabel"> · {{ selectedParcelLabel }}</template></dd><dt>问题类型</dt><dd>{{ kind }}</dd><dt>标题</dt><dd>{{ title }}</dd></dl>
        <div><strong>问题描述</strong><p class="review-description">{{ description }}</p></div>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <div class="actions"><button type="button" class="button" :disabled="pending" @click="review = false">返回修改</button><button type="submit" class="button primary" :disabled="pending || !valid">{{ pending ? '提交中…' : '确认提交' }}</button></div>
      </form>
    </component>
  </Teleport>
</template>
