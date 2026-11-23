// Route development API traffic through the same origin as the Vue application.
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
// 开发请求代理到本机后端，浏览器使用同源地址。
// Proxy development requests to the local backend so the browser uses same-origin URLs.
export default defineConfig({ plugins: [vue()], server: { proxy: { '/api': 'http://127.0.0.1:8000' } } })
