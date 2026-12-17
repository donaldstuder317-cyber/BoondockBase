import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vitest/config' // same as vite's, plus the `test` option

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: {
    environment: 'jsdom', // a fake browser: gives the tests localStorage, document and a DOM
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    // Docker bind mounts on /mnt/c don't deliver file-change events, so poll instead.
    watch: { usePolling: true },
    // Lets http://localhost:5173 reach Django the same way Nginx does at http://localhost.
    proxy: { '/api': { target: 'http://backend:8000' } },
  },
})
