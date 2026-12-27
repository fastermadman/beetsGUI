import preact from '@preact/preset-vite'
import { defineConfig } from 'vite'

// Flask serves the built files at /next until the new app replaces the old (#140).
export default defineConfig({
  base: '/next/',
  plugins: [preact()],
})
