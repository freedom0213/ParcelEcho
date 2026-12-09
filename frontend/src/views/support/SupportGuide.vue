<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { account } from '../../api/client'
import LayoutGridIcon from '../../components/tailadmin/LayoutGridIcon.vue'
import SparkIcon from '../../components/tailadmin/SparkIcon.vue'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import Card from '../../components/tailadmin/ui/card/Card.vue'
import CardContent from '../../components/tailadmin/ui/card/CardContent.vue'
import CardDescription from '../../components/tailadmin/ui/card/CardDescription.vue'
import CardFooter from '../../components/tailadmin/ui/card/CardFooter.vue'
import CardHeader from '../../components/tailadmin/ui/card/CardHeader.vue'
import CardTitle from '../../components/tailadmin/ui/card/CardTitle.vue'

defineProps<{ page: 'about' | 'guide' }>()

const resources = computed(() => [
  { title: '工作台', description: '查看待办和工单状态分布。', action: '打开工作台', to: '/manage/home', icon: LayoutGridIcon },
  ...(account.value?.can_manage_configuration
    ? [{ title: 'AI 调查', description: '按单号查找执行记录和关联证据。', action: '查看 AI 调查', to: '/manage/assistant', icon: SparkIcon }]
    : []),
])

const steps = [
  { title: '查看待办和最新反馈', description: '优先处理「买家已补充」和「待审核重开」的工单。打开详情，查看买家最新说明和公开处理进度。' },
  { title: '核对证据并起草', description: '待核实的工单先点「开始核实」。有驿站反馈时，选择本次采用的反馈。直接回复时，先选处理方式。可以用 AI 助手生成处理建议和回复草稿。' },
  { title: '审核并发布', description: '核对草稿并填入回复框，编辑后点击「发布回复」。需要买家补充时，买家可在工单详情留言。给出处理结果后，由买家确认是否解决。' },
]

const demoCases = [
  { title: '签收争议 · PE-1001', setup: '将演示物流推进到驿站代收，买家在回音助手里提交人工核实。',
    outcome: '驿站反馈已找到后，客服告知领取位置，买家核对后确认解决。' },
  { title: '物流异常 · PE-1005', setup: '买家新建物流异常工单，客服核对最近的运输异常扫描。',
    outcome: '同步进展后工单保持核实中，买家可查看公开回复。' },
  { title: '包裹破损 · PE-1004', setup: '买家新建破损工单，描述外包装受损。客服发出补充请求。',
    outcome: '买家补充商品状况后，工单回到核实中，助手用新增说明起草。' },
]
</script>

<template>
  <article class="support-page">
    <header class="support-page-head">
      <h1>{{ page === 'about' ? '欢迎来到件有回音' : '使用必看' }}</h1>
    </header>

    <div v-if="page === 'about'" class="grid gap-4 md:gap-6">
      <Card class="rounded-2xl" role="region" aria-labelledby="welcome-workflow">
        <CardHeader>
          <CardTitle><h2 id="welcome-workflow" class="text-lg font-semibold">工单处理流程</h2></CardTitle>
          <CardDescription>在工单里核对订单和物流证据，记录核实结果，再把进度反馈给买家。</CardDescription>
        </CardHeader>
        <CardContent>
          <ol class="m-0 grid list-none gap-2 p-0 sm:grid-cols-3 sm:gap-3">
            <li v-for="(label, index) in ['查看工单', '核对物流证据', '回复买家']" :key="label"
              class="flex items-center gap-3 rounded-xl border border-gray-100 bg-gray-50 px-3 py-2">
              <span class="guide-step" aria-hidden="true">{{ index + 1 }}</span>
              <span class="font-medium text-gray-800">{{ label }}</span>
            </li>
          </ol>
        </CardContent>
        <CardFooter class="flex-wrap gap-2">
          <Button :as="RouterLink" to="/manage/tickets">进入工单管理</Button>
          <Button :as="RouterLink" variant="outline" to="/manage/guide">阅读使用必看</Button>
        </CardFooter>
      </Card>

      <div class="grid gap-4 sm:grid-cols-2 md:gap-6">
        <Card v-for="item in resources" :key="item.to" class="rounded-2xl">
          <CardHeader>
            <div class="mb-1 grid size-10 place-items-center rounded-lg bg-gray-100 text-gray-700">
              <component :is="item.icon" aria-hidden="true" />
            </div>
            <CardTitle><h2 class="text-lg font-semibold">{{ item.title }}</h2></CardTitle>
            <CardDescription>{{ item.description }}</CardDescription>
          </CardHeader>
          <CardFooter class="mt-auto">
            <Button :as="RouterLink" variant="outline" :to="item.to">{{ item.action }}</Button>
          </CardFooter>
        </Card>
      </div>
    </div>

    <div v-else class="grid gap-4 md:gap-6">
    <Card class="rounded-2xl" role="region" aria-labelledby="guide-steps">
      <CardHeader>
        <CardTitle><h2 id="guide-steps" class="text-lg font-semibold">处理一张工单</h2></CardTitle>
      </CardHeader>
      <CardContent>
        <ol class="m-0 list-none divide-y divide-gray-100 p-0">
          <li v-for="(step, index) in steps" :key="step.title" class="flex items-start gap-3 py-4 first:pt-0 last:pb-0">
            <span class="guide-step" aria-hidden="true">{{ index + 1 }}</span>
            <div>
              <h3 class="m-0 text-sm font-semibold text-gray-800">{{ step.title }}</h3>
              <p class="mt-1 mb-0 text-sm text-gray-500">{{ step.description }}</p>
            </div>
          </li>
        </ol>
      </CardContent>
      <CardFooter>
        <Button :as="RouterLink" to="/manage/tickets?status=待处理">查看待处理工单</Button>
      </CardFooter>
    </Card>
    <Card class="rounded-2xl" role="region" aria-labelledby="guide-demos">
      <CardHeader>
        <CardTitle><h2 id="guide-demos" class="text-lg font-semibold">演示场景</h2></CardTitle>
      </CardHeader>
      <CardContent>
        <ul class="m-0 list-none divide-y divide-gray-100 p-0">
          <li v-for="item in demoCases" :key="item.title" class="py-3 first:pt-0 last:pb-0">
            <h3 class="m-0 text-sm font-semibold text-gray-800">{{ item.title }}</h3>
            <p class="mt-1 mb-0 text-sm text-gray-600">{{ item.setup }} {{ item.outcome }}</p>
          </li>
        </ul>
      </CardContent>
    </Card>
    </div>
  </article>
</template>

<style scoped>
.guide-step {
  display: grid;
  place-items: center;
  flex: none;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: var(--support-brand-light);
  color: #3641d7;
  font-weight: 600;
}
</style>
