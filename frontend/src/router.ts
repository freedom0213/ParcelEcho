import { createRouter, createWebHistory } from 'vue-router'
import { account, api, ApiError, home, type User } from './api/client'
import Login from './views/Login.vue'
import BuyerOrders from './views/buyer/BuyerOrders.vue'
import BuyerHome from './views/buyer/BuyerHome.vue'
import OrderDetail from './views/buyer/OrderDetail.vue'
import InfoPage from './views/buyer/InfoPage.vue'
import Tickets from './views/support/Tickets.vue'
import SupportHome from './views/support/SupportHome.vue'
import SupportLogin from './views/support/SupportLogin.vue'
import SupportGuide from './views/support/SupportGuide.vue'
import AssistantRuns from './views/support/AssistantRuns.vue'

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: (to, from, savedPosition) => savedPosition ?? (to.path === from.path ? false : { top: 0 }),
  routes: [
    { path: '/', redirect: '/login' },
    { path: '/login', component: Login },
    { path: '/buyer/home', component: BuyerHome },
    { path: '/buyer/orders', component: BuyerOrders },
    { path: '/buyer/orders/:number', component: OrderDetail, props: true },
    { path: '/buyer/tracking', component: () => import('./views/buyer/BuyerTracking.vue') },
    { path: '/buyer/tickets', component: () => import('./views/buyer/BuyerTickets.vue') },
    { path: '/buyer/tickets/new', component: () => import('./views/buyer/BuyerTicketCreate.vue') },
    { path: '/buyer/tickets/:ticketId(\\d+)', component: () => import('./views/buyer/BuyerTicketDetail.vue'), props: true },
    { path: '/buyer/assistant', component: () => import('./views/buyer/Assistant.vue') },
    { path: '/buyer/messages', component: () => import('./views/buyer/BuyerMessages.vue') },
    { path: '/buyer/me', component: InfoPage, props: { page: 'me' } },
    { path: '/buyer/about', component: InfoPage, props: { page: 'about' } },
    { path: '/manage', redirect: '/manage/home' },
    { path: '/manage/login', component: SupportLogin },
    { path: '/manage/password', component: SupportLogin, props: { changePassword: true } },
    { path: '/manage/home', component: SupportHome, meta: { module: 'business', label: '工作台' } },
    { path: '/manage/about', component: SupportGuide, props: { page: 'about' }, meta: { label: '客服端介绍' } },
    { path: '/manage/guide', component: SupportGuide, props: { page: 'guide' }, meta: { label: '使用必看' } },
    { path: '/manage/tickets', component: Tickets, meta: { module: 'business', label: '工单管理' } },
    { path: '/manage/tickets/:id(\\d+)', props: true, component: () => import('./views/support/TicketDetail.vue'),
      meta: { module: 'business', label: '工单详情', parent: '/manage/tickets' } },
    { path: '/manage/orders', component: () => import('./views/support/SupportOrders.vue'),
      meta: { module: 'business', label: '订单查询' } },
    { path: '/manage/orders/:number', props: true, component: () => import('./views/support/SupportOrderDetail.vue'),
      meta: { module: 'business', label: '订单详情', parent: '/manage/orders' } },
    { path: '/manage/parcels', component: () => import('./views/support/SupportParcels.vue'),
      meta: { module: 'business', label: '物流查询' } },
    { path: '/manage/parcels/:id(\\d+)', props: true, component: () => import('./views/support/SupportParcelDetail.vue'),
      meta: { module: 'business', label: '物流详情', parent: '/manage/parcels' } },
    { path: '/manage/assistant', component: AssistantRuns, meta: { module: 'ai', label: '调查记录', admin: true } },
    { path: '/manage/model', component: () => import('./views/support/ModelInfo.vue'),
      meta: { module: 'ai', label: '模型信息', admin: true } },
    { path: '/manage/knowledge/documents', component: () => import('./views/support/KnowledgeDocuments.vue'),
      meta: { module: 'knowledge', label: '知识文档' } },
    { path: '/manage/knowledge/import', component: () => import('./views/support/KnowledgeImport.vue'),
      meta: { module: 'knowledge', label: '导入文档', parent: '/manage/knowledge/documents', admin: true } },
    { path: '/manage/knowledge/documents/:id', props: true, component: () => import('./views/support/KnowledgeVersions.vue'),
      meta: { module: 'knowledge', label: '文档版本', parent: '/manage/knowledge/documents' } },
    { path: '/manage/knowledge/documents/:id/import', props: true, component: () => import('./views/support/KnowledgeImport.vue'),
      meta: { module: 'knowledge', label: '导入版本', parent: '/manage/knowledge/documents', admin: true } },
    { path: '/manage/knowledge/documents/:id/versions/:version', props: true, component: () => import('./views/support/KnowledgeChunks.vue'),
      meta: { module: 'knowledge', label: '文档片段', parent: '/manage/knowledge/documents' } },
    { path: '/manage/knowledge/search', component: () => import('./views/support/KnowledgeSearch.vue'),
      meta: { module: 'knowledge', label: '检索测试', admin: true } },
    { path: '/manage/prompts', component: () => import('./views/support/PromptTemplates.vue'),
      meta: { module: 'ai', label: 'Prompt 配置', admin: true } },
    { path: '/manage/prompts/:scene', props: true, component: () => import('./views/support/PromptVersions.vue'),
      meta: { module: 'ai', label: 'Prompt 版本', parent: '/manage/prompts', admin: true } },
    { path: '/manage/forbidden', component: () => import('./views/support/SupportForbidden.vue'),
      meta: { label: '访问受限' } },
    { path: '/:pathMatch(.*)*', redirect: '/login' },
  ],
})

/** 刷新和跨角色直达都重新核对服务器身份。 */
router.beforeEach(async to => {
  try { account.value = await api<User>('/auth/me') }
  catch (error) {
    if (!(error instanceof ApiError && error.status === 401)) throw error
    account.value = null
  }
  const user = account.value
  const support = to.path.startsWith('/manage/')
  const login = support ? '/manage/login' : '/login'
  if (!user) return to.path === login || login
  const matchesRole = (user.role !== 'buyer') === support
  if (to.path === login) return matchesRole ? home(user) : true
  if (!matchesRole) return home(user)
  if (support && user.must_change_password && to.path !== '/manage/password') return '/manage/password'
  if (to.meta.admin && !user.can_manage_configuration) return '/manage/forbidden'
  if (['/manage/home', '/manage/tickets'].includes(to.path)
    && typeof to.query.ticket === 'string' && /^[1-9]\d*$/.test(to.query.ticket)) {
    const { ticket, ...query } = to.query
    return { path: '/manage/tickets/' + ticket, query, replace: true }
  }
  if (to.path === '/buyer/tickets' && typeof to.query.ticket === 'string' && /^[1-9]\d*$/.test(to.query.ticket)) {
    return { path: '/buyer/tickets/' + to.query.ticket, query: { order: to.query.order }, replace: true }
  }
  if (typeof to.params.number === 'string' && to.path.startsWith('/buyer/orders/') && to.hash === '#verification') {
    return { path: '/buyer/tickets', query: { order: to.params.number }, replace: true }
  }
  return true
})
