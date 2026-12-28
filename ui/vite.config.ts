import preact from '@preact/preset-vite'
import { defineConfig } from 'vite'

// Flask serves index.html at '/' and the rest under /app/ (/assets is the old page's).
export default defineConfig({
  plugins: [preact()],
  build: { assetsDir: 'app' },
})
