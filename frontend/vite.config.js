import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ command }) => ({
  plugins: [react()],

  // Production uses Django's static asset path.
  // Local development uses the root path.
  base: command === 'serve' ? '/' : '/static/',

  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,

    // Forward backend requests to Django.
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },

      '/media': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
}))