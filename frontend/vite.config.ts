
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/knowledge': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/employees': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/plans': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/tasks': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/auth': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/agent': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/invitations': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/onboarding-templates': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/admin/documents': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
