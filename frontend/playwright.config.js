import { defineConfig } from '@playwright/test'
import process from 'node:process'

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  use: {
    baseURL: 'http://127.0.0.1:5195',
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
  },
  webServer: [
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 5195 --strictPort',
      url: 'http://127.0.0.1:5195',
      env: { VITE_API_BASE_URL: '/api/v1/', VITE_DEMO_ONLY: 'false' },
    },
    {
      command: 'npm run dev -- --mode github --host 127.0.0.1 --port 5197 --strictPort',
      url: 'http://127.0.0.1:5197',
      env: { VITE_DEMO_ONLY: 'false' },
    },
  ],
})
