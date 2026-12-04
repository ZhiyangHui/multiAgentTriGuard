// Install shared application services before mounting the Vue task workspace.
import { createApp } from 'vue'
import { createPinia } from 'pinia'

// Share the theme variables before the workspace sets its own colors and typography.
import 'element-plus/es/components/base/style/css'

import App from './app/App.vue'
import { router } from './app/router'
import './app/style.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)

app.mount('#app')
