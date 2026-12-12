import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// One .env at the repo root; Vite exposes only VITE_* variables to the browser.
const envDir = path.resolve(import.meta.dirname, '../..')

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  envDir,
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  // In dev the client calls relative /api and Vite forwards it, so the API needs no CORS locally.
  server: {
    proxy: {
      '/api': loadEnv(mode, envDir, 'VITE_').VITE_API_BASE_URL || 'http://localhost:8000',
    },
  },
}))
