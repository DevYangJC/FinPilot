import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'path'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 5174,
    // 钉死端口：占用即报错，禁止 Vite 静默顺延到 5175 等，避免地址漂移让用户困惑
    strictPort: true,
    proxy: {
      '/api/': {
        target: 'http://localhost:8001',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    // 生产默认不生成 sourcemap（减小体积、避免源码公开）；需要排查线上问题时
    // 显式设置环境变量 GENERATE_SOURCEMAP=1 再构建
    sourcemap: process.env.GENERATE_SOURCEMAP === '1',
    target: 'es2020',
    cssMinify: 'lightningcss',
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules')) {
            if (
              id.includes('/react/') ||
              id.includes('/react-dom/') ||
              id.includes('/react-router-dom/')
            ) {
              return 'react'
            }
            if (
              id.includes('/recharts/') ||
              id.includes('/d3/')
            ) {
              return 'charts'
            }
            if (id.includes('/dompurify/')) {
              return 'renderer'
            }
            if (id.includes('/axios/')) {
              return 'network'
            }
            if (id.includes('/@sentry/')) {
              return 'observability'
            }
          }
          return undefined
        },
        assetFileNames: 'assets/[name]-[hash][extname]',
        chunkFileNames: 'js/[name]-[hash].js',
        entryFileNames: 'js/[name]-[hash].js',
      },
    },
  },
})
