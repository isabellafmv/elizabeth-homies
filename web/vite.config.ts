import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// /api/* is proxied to the FastAPI dev server as is (the API lives under /api), so the
// browser never needs CORS. In one-process mode FastAPI serves web/dist itself.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://localhost:8000' },
  },
})
