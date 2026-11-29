import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './integration', testMatch: 'performance.spec.js', workers: 1,
  timeout: 180000, expect: { timeout: 15000 },
  use: { baseURL: 'http://localhost:5193', actionTimeout: 15000, trace: 'off', screenshot: 'only-on-failure' },
  outputDir: '/tmp/hrmis-performance-browser-results', reporter: 'list',
});
