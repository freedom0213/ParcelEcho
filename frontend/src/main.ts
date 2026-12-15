import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router'
import './style.css'
import './tailadmin.css'
import './views/buyer/buyer.css'
import './views/buyer/buyer-pages.css'

createApp(App).use(router).mount('#app')
