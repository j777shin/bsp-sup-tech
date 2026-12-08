import {test,expect} from '@playwright/test';

const context='institution=INS-0007&period=2026Q3';
async function open(page,screen,query=''){
  await page.goto('/app/?pr2='+Date.now()+'#/'+screen+'?'+context+query);
  await expect(page.locator('#screen[data-screen="'+screen+'"]')).toBeVisible();
}

test('tracked same-origin logo loads on a deep-link reload without a blocked image',async({page})=>{
  const blocked=[];page.on('requestfailed',request=>{if(request.url().includes('/assets/brand/'))blocked.push(request.failure()?.errorText);});
  await open(page,'w7');await page.reload();await expect(page.locator('#screen[data-screen="w7"]')).toBeVisible();
  const logo=page.locator('.brand img'),url=await logo.getAttribute('src');
  expect(new URL(url).origin).toBe(new URL(page.url()).origin);
  const response=await page.request.get(url);expect(response.status()).toBe(200);expect(response.headers()['content-type']).toContain('image/png');
  await expect.poll(()=>logo.evaluate(img=>img.complete&&img.naturalWidth===855&&img.naturalHeight===855)).toBeTruthy();
  expect(blocked).toEqual([]);
});

test('work schedule uses the same filtered assignments and recorded deadlines as the queue',async({page})=>{
  await open(page,'home','&workScope=all&workInstitution=INS-0007');
  const queue=page.locator('table.queue-table tbody tr');
  const titles=await queue.locator('.record-title').allTextContents();
  const dated=await queue.evaluateAll(rows=>rows.filter(row=>row.querySelector('[data-date]')?.dataset.date).map(row=>row.querySelector('.record-title').textContent));
  await page.getByRole('navigation',{name:'Work display'}).getByRole('link',{name:'Schedule',exact:true}).click();
  await expect(page.locator('.work-schedule')).toBeVisible();
  expect(await page.locator('.schedule-day .record-title').allTextContents()).toEqual(expect.arrayContaining(dated));
  expect(await page.locator('.schedule-day .record-title').count()).toBe(dated.length);
  await expect(page.locator('.work-schedule')).toContainText('derived from this queue');
  await page.getByRole('navigation',{name:'Work display'}).getByRole('link',{name:'Queue',exact:true}).click();
  await expect(page.locator('table.queue-table')).toBeVisible();expect(await queue.locator('.record-title').allTextContents()).toEqual(titles);
});

test('assessment keeps matrix and review controls alongside the evidence-to-decision context',async({page})=>{
  await open(page,'w2','&assessment=ASM-INS-0007');
  const contextPanel=page.getByRole('region',{name:'Evidence, assessment and next action'});
  await expect(contextPanel).toContainText('Evidence');await expect(contextPanel).toContainText('Human decision');
  await expect(page.locator('.assessment-matrix')).toBeVisible();
  await expect(page.getByRole('navigation',{name:'Assessment views'}).getByRole('link',{name:'Review & history',exact:true})).toBeVisible();
  await page.setViewportSize({width:683,height:768});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
  await expect(contextPanel).toBeVisible();
});
