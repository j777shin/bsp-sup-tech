import { defineConfig } from '@playwright/test';
import { existsSync } from 'node:fs';
const port = Number(process.env.BSP_UI_PORT || 8781);
const assistantPort = Number(process.env.BSP_ASSISTANT_UI_PORT || 8782);
if(!Number.isInteger(port)||!Number.isInteger(assistantPort)||port<1024||port>65535||assistantPort<1024||assistantPort>65535||port===assistantPort)throw new Error('Use distinct local browser-test ports between 1024 and 65535.');
const localChrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
export default defineConfig({
  testDir: './tests/ui',
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    viewport: { width: 1366, height: 768 },
    launchOptions: existsSync(localChrome) ? { executablePath: localChrome } : {},
    screenshot: 'only-on-failure'
  },
  webServer: [{
    command: 'python3 scripts/serve-ui-tests.py',
    env: {BSP_UI_PORT:String(port)},
    url: `http://127.0.0.1:${port}/app/`,
    reuseExistingServer: false
  },{
    command: 'python3 tests/ui/serve_ram_assistant_ui.py',
    env: {BSP_ASSISTANT_UI_PORT:String(assistantPort)},
    url: `http://127.0.0.1:${assistantPort}/app/`,
    reuseExistingServer: false
  }]
});
