import { defineConfig, devices } from '@playwright/test';

// CLAIMDESK_DEMO_PASSWORD comes from the same .env that docker compose uses
process.loadEnvFile('../.env');

export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  use: { baseURL: 'http://localhost:8080', trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
