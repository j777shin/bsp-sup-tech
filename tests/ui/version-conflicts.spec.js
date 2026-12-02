import {test,expect} from '@playwright/test';

async function workspace(page){return (await page.request.get('/api/workspace?institution=INS-0011&period=2026Q3&assessment=ASM-INS-0011')).json();}
async function command(page,name,resource,payload){
  const response=await page.request.post('/api/command',{headers:{'If-Match':`"${resource.revision}"`,'Idempotency-Key':crypto.randomUUID()},data:{command:name,resourceId:resource.id,institutionId:'INS-0011',payload}});
  expect(response.ok(),await response.text()).toBeTruthy();return response.json();
}

test('finding conflict compares current immutable wording and deliberately reconciles it',async({page})=>{
  await page.goto('/app/?conflict='+crypto.randomUUID()+'#/w5?institution=INS-0011&period=2026Q3&assessment=ASM-INS-0011&concern=CON-INS-0011');
  await expect(page.locator('#screen[data-screen=w5]')).toBeVisible();
  const form=page.locator('form[data-form=finding-save]');
  await form.evaluate(el=>el.closest('details').open=true);
  await form.locator('[name=wording]').fill('Local finding wording retained for deliberate reconciliation.');
  const d=await workspace(page),finding=d.resources.Finding.find(f=>f.concernId==='CON-INS-0011'),version=d.resources.FindingVersion.find(v=>v.id===finding.currentVersionId);
  await command(page,'finding.save',finding,{title:version.title,wording:'Current finding wording from another permitted session.',evidenceVersionIds:version.evidenceVersionIds});
  await form.getByRole('button',{name:'Save revised finding',exact:true}).click();
  await expect(page.locator('#notice')).toContainText('Your edits are kept');
  await page.getByRole('button',{name:'Compare changes',exact:true}).click();
  const row=page.locator('.conflict-panel tr').filter({hasText:'wording'});
  await expect(row).toContainText('Local finding wording retained');
  await expect(row).toContainText('Current finding wording from another permitted session.');
  await row.getByLabel('Current',{exact:true}).check();
  await page.getByRole('button',{name:'Continue with selected values',exact:true}).click();
  await expect(page.locator('form[data-form=finding-save] [name=wording]')).toHaveValue('Current finding wording from another permitted session.');
  await page.locator('form[data-form=finding-save]').getByRole('button',{name:'Save revised finding',exact:true}).click();
  await expect(page.locator('#notice')).toHaveText('Saved.');
  const after=await workspace(page),saved=after.resources.Finding.find(f=>f.id===finding.id);
  expect(after.resources.FindingVersion.find(v=>v.id===saved.currentVersionId).wording).toBe('Current finding wording from another permitted session.');
});

test('rule conflict compares the current published values rather than the policy pointer',async({page})=>{
  await page.request.post('/api/session',{data:{identity:'reviewer'}});
  await page.goto('/app/?conflict='+crypto.randomUUID()+'#/c1?institution=INS-0011&period=2026Q3&libraryCode=NPL_RATIO&tab=thresholds');
  await expect(page.locator('#screen[data-screen=c1]')).toBeVisible();
  const d=await workspace(page),policy=d.resources.RulePolicy.find(p=>p.indicatorCode==='NPL_RATIO');
  const form=page.locator('form[data-form=rule-publish][data-resource-id="'+policy.id+'"]');
  await form.evaluate(el=>el.closest('details').open=true);
  await form.locator('[name=watchValue]').fill('0.072');
  await form.locator('[name=breachValue]').fill('0.094');
  await form.locator('[name=reason]').fill('Local rule proposal retained for review.');
  await command(page,'rule.publish',policy,{watchValue:'0.075',breachValue:'0.096',effectiveFrom:d.clock.businessDate,reason:'A separate permitted reviewer published this rule version.'});
  await form.getByRole('button',{name:'Publish rule version',exact:true}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Publish rule version',exact:true}).click();
  await expect(page.locator('#notice')).toContainText('Your edits are kept');
  await page.getByRole('button',{name:'Compare changes',exact:true}).click();
  const row=page.locator('.conflict-panel tr').filter({hasText:'watch Value'});
  await expect(row).toContainText('0.072');await expect(row).toContainText('0.075');
  await row.getByLabel('Current',{exact:true}).check();
  await page.getByRole('button',{name:'Continue with selected values',exact:true}).click();
  await expect(page.locator('form[data-resource-id="'+policy.id+'"] [name=watchValue]')).toHaveValue('0.075');
});
