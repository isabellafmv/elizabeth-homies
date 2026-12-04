import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// /api/* is proxied to the FastAPI dev server, so the browser never needs CORS.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': { target: 'http://localhost:8000', rewrite: (p) => p.replace(/^\/api/, '') } },
    fs: { allow: ['..'] }, // the mock imports ../contracts/examples/*.json
  },
})
