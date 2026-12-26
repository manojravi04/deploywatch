import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Same-origin proxy, so the API needs no CORS configuration.
  server: { proxy: { '/api': 'http://api:8000' } },
  test: { environment: 'jsdom', setupFiles: './src/test-setup.ts' },
})
