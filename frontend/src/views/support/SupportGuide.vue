<script setup lang="ts">
import { RouterLink } from 'vue-router'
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

const resources = [
  { title: '工作台', description: '查看待办和工单状态分布。', action: '打开工作台', to: '/manage/home', icon: LayoutGridIcon },
  { title: 'AI 调查', description: '按单号查找执行记录和关联证据。', action: '查看 AI 调查', to: '/manage/assistant', icon: SparkIcon },
]

const steps = [
  { title: '核对买家反馈', description: '从待办打开工单，把买家描述与关联订单、运单号和签收记录对照。证据未确认时，先记录待核实事项。' },
  { title: '开始核实', description: '点击「开始核实」，并在「驿站反馈」查看内部核实结果。需要回看调查时，可以从详情右侧打开 AI 助手。' },
  { title: '确认并发布回复', description: '选择本次采用的驿站反馈，核对模板草稿或填写回复，再点击「发布回复」。可在买家可见的处理进度中核对发布内容。' },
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

    <Card v-else class="rounded-2xl" role="region" aria-labelledby="guide-steps">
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
