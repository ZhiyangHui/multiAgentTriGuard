// Route development API traffic through the same origin as the Vue application.
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
// Proxy development requests to the local backend so the browser uses same-origin URLs.
export default defineConfig({
  plugins: [vue()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
