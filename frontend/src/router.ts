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
    { path: '/buyer/tickets/:ticketId(\\d+)', component: () => import('./views/buyer/BuyerTicketDetail.vue'), props: true },
    { path: '/buyer/assistant', component: () => import('./views/buyer/Assistant.vue') },
    { path: '/buyer/messages', component: () => import('./views/buyer/BuyerMessages.vue') },
    { path: '/buyer/me', component: InfoPage, props: { page: 'me' } },
    { path: '/buyer/about', component: InfoPage, props: { page: 'about' } },
    { path: '/manage', redirect: '/manage/about' },
    { path: '/manage/login', component: SupportLogin },
    { path: '/manage/home', component: SupportHome },
    { path: '/manage/about', component: SupportGuide, props: { page: 'about' } },
    { path: '/manage/guide', component: SupportGuide, props: { page: 'guide' } },
    { path: '/manage/tickets', component: Tickets },
    { path: '/manage/tickets/:id', redirect: to => ({
      path: '/manage/tickets', query: { ...to.query, ticket: to.params.id },
    }) },
    { path: '/manage/assistant', component: AssistantRuns },
    { path: '/manage/model', component: () => import('./views/support/ModelInfo.vue') },
    { path: '/manage/knowledge/documents', component: () => import('./views/support/KnowledgeDocuments.vue') },
    { path: '/manage/knowledge/import', component: () => import('./views/support/KnowledgeImport.vue') },
    { path: '/manage/knowledge/documents/:id', props: true, component: () => import('./views/support/KnowledgeVersions.vue') },
    { path: '/manage/knowledge/documents/:id/import', props: true, component: () => import('./views/support/KnowledgeImport.vue') },
    { path: '/manage/knowledge/documents/:id/versions/:version', props: true, component: () => import('./views/support/KnowledgeChunks.vue') },
    { path: '/manage/knowledge/search', component: () => import('./views/support/KnowledgeSearch.vue') },
    { path: '/manage/prompts', component: () => import('./views/support/PromptTemplates.vue') },
    { path: '/manage/prompts/:scene', props: true, component: () => import('./views/support/PromptVersions.vue') },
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
  const matchesRole = (user.role === 'support') === support
  if (to.path === login) return matchesRole ? home(user) : true
  if (!matchesRole) return home(user)
  if (to.path === '/buyer/tickets' && typeof to.query.ticket === 'string' && /^[1-9]\d*$/.test(to.query.ticket)) {
    return { path: '/buyer/tickets/' + to.query.ticket, query: { order: to.query.order }, replace: true }
  }
  if (typeof to.params.number === 'string' && to.path.startsWith('/buyer/orders/') && to.hash === '#verification') {
    return { path: '/buyer/tickets', query: { order: to.params.number }, replace: true }
  }
  return true
})
