// Actual browser verification; no traces/HAR/token logs or certificate bypass.
import {createRequire} from 'node:module';
import {mkdir, writeFile} from 'node:fs/promises';
const require = createRequire(import.meta.url);
const {chromium} = require(process.env.BSP_PLAYWRIGHT_MODULE || '@playwright/test');
const artifacts = new URL('../../.local/powerbi-01/', import.meta.url);
await mkdir(artifacts, {recursive:true});
const browser = await chromium.launch({channel:'chrome',headless:true});
const context = await browser.newContext({viewport:{width:1440,height:1120}});
const page = await context.newPage();
const failures = [];
page.on('requestfailed', request => {
  const url = new URL(request.url());
  if (url.hostname.endsWith('powerbi.com') || url.hostname.endsWith('analysis.windows.net')) failures.push({host:url.hostname,path:url.pathname,error:request.failure()?.errorText});
});
const result = {actualRemoteReport:true,certificateVerification:true,views:[]};
try {
  await page.goto('http://127.0.0.1:8853/',{waitUntil:'domcontentloaded'});
  const anonymous = await page.request.get('http://127.0.0.1:8853/api/powerbi/embed');
  result.anonymousHTTP = anonymous.status();
  await page.getByRole('button',{name:'Sign in as portfolio demo viewer'}).click();
  await page.getByRole('button',{name:'Load report',exact:true}).click();
  await page.locator('[data-powerbi-state]').filter({hasText:'Power BI rendered.'}).waitFor({timeout:60000});
  for (const metric of ['NPL_RATIO','CAR','LCR','ROA']) {
    if (metric !== 'NPL_RATIO') {
      await page.locator('#metric').selectOption(metric);
      await page.getByRole('button',{name:'Load report',exact:true}).click();
      await page.locator('[data-powerbi-state]').filter({hasText:'Power BI rendered.'}).waitFor({timeout:60000});
    }
    await page.waitForTimeout(3000);
    const frame = page.frames().find(frame => frame.url().startsWith('https://app.powerbi.com/reportEmbed'));
    const body = frame ? await frame.locator('body').innerText({timeout:10000}) : '';
    const returnedFilters = await page.evaluate(async () => (await window.powerbi.get(document.querySelector('[data-powerbi-canvas]')).getFilters()).map(filter => ({target:filter.target, values:filter.values})));
    const view = {metric,framePresent:Boolean(frame),syntheticBankVisible:body.includes('Sample'),returnedFilters,
      renderedState:await page.locator('[data-powerbi-state]').innerText(),
      visualError: /couldn.t load the data|error fetching data|something went wrong|can.t display this visual/i.test(body)};
    result.views.push(view);
    await page.screenshot({path:new URL(metric+'.png',artifacts).pathname,fullPage:true});
  }
  await page.locator('#type').selectOption('universal_commercial_bank');
  await page.locator('#institution').selectOption('INS-0001');
  await page.locator('#period').selectOption('2026Q2');
  await page.getByRole('button',{name:'Load report',exact:true}).click();
  await page.locator('[data-powerbi-state]').filter({hasText:'Power BI rendered.'}).waitFor({timeout:60000});
  await page.waitForTimeout(2000);
  const focusedFrame=page.frames().find(frame=>frame.url().startsWith('https://app.powerbi.com/reportEmbed'));
  const focusedText=await focusedFrame.locator('body').innerText();
  result.focusedScope={onlySelectedBank:focusedText.includes('Sample Orient Bank')&&!focusedText.includes('Sample Commercial Bank'),
    returnedFilters:await page.evaluate(async()=>(await window.powerbi.get(document.querySelector('[data-powerbi-canvas]')).getFilters()).map(f=>({target:f.target,values:f.values})))};
  await page.screenshot({path:new URL('focused-Q2-ROA.png',artifacts).pathname,fullPage:true});
  const response=await page.request.get('http://127.0.0.1:8853/api/powerbi/embed');
  result.embedHTTP=response.status();result.cacheControl=response.headers()['cache-control'];
  const scoped=await response.json();result.tokenType=scoped.tokenType;result.allowEdit=scoped.allowEdit;result.tokenScope=scoped.scope;
  result.scopedTokenRenewal = await page.evaluate(async () => {
    const response=await fetch('/api/powerbi/embed',{credentials:'same-origin',cache:'no-store'});
    const fresh=await response.json();
    if (!response.ok || fresh.tokenType!=='Embed' || fresh.allowEdit!==false) return false;
    await window.powerbi.get(document.querySelector('[data-powerbi-canvas]')).setAccessToken(fresh.accessToken);
    return true;
  });
  result.networkFailures=failures;
  await writeFile(new URL('browser-verification.json',artifacts),JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result));
  if (result.anonymousHTTP!==401 || result.embedHTTP!==200 || result.cacheControl!=='no-store' || result.tokenType!=='Embed' || result.allowEdit!==false || !result.scopedTokenRenewal || !result.focusedScope.onlySelectedBank || result.focusedScope.returnedFilters.length!==4 || result.views.some(v=>!v.framePresent || !v.syntheticBankVisible || v.visualError)) process.exitCode=1;
} catch(error) {
  result.failure=error.message;result.networkFailures=failures;
  await page.screenshot({path:new URL('failure.png',artifacts).pathname,fullPage:true});
  await writeFile(new URL('browser-verification.json',artifacts),JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result));process.exitCode=1;
} finally {await context.close();await browser.close();}
