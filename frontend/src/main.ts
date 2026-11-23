// Install shared application services before mounting the Vue task workspace.
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import App from './app/App.vue'
import { router } from './app/router'
import './app/style.css'
// 集中注册状态、路由和组件库后挂载应用。
// Register state, routing, and UI components before mounting the application.
createApp(App).use(createPinia()).use(router).use(ElementPlus).mount('#app')
