import { defineConfig } from 'vite'

export default defineConfig({
  build: { copyPublicDir: false },
  server: {proxy: {'/api': 'http://127.0.0.1:8080'}},
})
