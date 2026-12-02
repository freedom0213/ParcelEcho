import { createRouter, createWebHistory } from 'vue-router'
import { account, api, ApiError, home, type User } from './api/client'
import Login from './views/Login.vue'
import BuyerOrders from './views/buyer/BuyerOrders.vue'
import OrderDetail from './views/buyer/OrderDetail.vue'
import InfoPage from './views/buyer/InfoPage.vue'
import Tickets from './views/support/Tickets.vue'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/login' },
    { path: '/login', component: Login },
    { path: '/buyer/home', component: BuyerOrders, props: { overview: true } },
    { path: '/buyer/orders', component: BuyerOrders, props: { overview: false } },
    { path: '/buyer/orders/:number', component: OrderDetail, props: true },
    { path: '/buyer/assistant', component: InfoPage, props: { page: 'assistant' } },
    { path: '/buyer/me', component: InfoPage, props: { page: 'me' } },
    { path: '/buyer/about', component: InfoPage, props: { page: 'about' } },
    { path: '/manage/tickets', component: Tickets },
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
  if (!user) return to.path === '/login' || '/login'
  if (to.path === '/login' || (user.role === 'support') !== to.path.startsWith('/manage/')) return home(user)
  return true
})
