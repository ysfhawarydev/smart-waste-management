import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'
import { fileURLToPath } from 'node:url'

const proxy = {
  '/api/v1': { target: `http://127.0.0.1:${process.env.WASTEFLOW_API_PORT ?? '8000'}`, changeOrigin: false },
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1', strictPort: true, proxy,
    fs: { allow: ['./', fileURLToPath(new URL('../results/phase3', import.meta.url)),
      fileURLToPath(new URL('../docs', import.meta.url))] },
  },
  build: { rollupOptions: { output: {
    manualChunks: (id) => id.includes('/node_modules/zrender/') ? 'chart-renderer' : undefined,
  } } },
  preview: { host: '127.0.0.1', strictPort: true, proxy },
  test: { environment: 'jsdom' },
})
