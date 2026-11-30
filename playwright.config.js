import { defineConfig } from '@playwright/test';
import { existsSync } from 'node:fs';
const localChrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
export default defineConfig({
  testDir: './tests/ui',
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: 'http://127.0.0.1:8766',
    viewport: { width: 1366, height: 768 },
    launchOptions: existsSync(localChrome) ? { executablePath: localChrome } : {},
    screenshot: 'only-on-failure'
  },
  webServer: {
    command: 'python3 scripts/serve-ui-tests.py',
    url: 'http://127.0.0.1:8766/app/',
    reuseExistingServer: false
  }
});
