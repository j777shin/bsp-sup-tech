import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';

async function open(page, screen='home', institution='INS-0007') {
  await page.goto(`/app/#/${screen}?institution=${institution}&period=2026Q3`);
  await expect(page.locator('.contextbar')).toBeVisible();
}
async function save(form, button) {
  const page=form.page();
  await form.getByRole('button',{name:button,exact:true}).focus();
  await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'),page.waitForResponse(r=>r.url().includes('/api/workspace?')),page.keyboard.press('Enter')]);
  await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
}
async function identity(page,id) {
  await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/session')&&r.request().method()==='POST'),page.waitForResponse(r=>r.url().includes('/api/workspace?')),page.locator('#identity').selectOption(id)]);
  await expect(page.locator('#identity')).toHaveValue(id);
  await expect(page.locator('.loading')).toHaveCount(0);
}
async function saved(page) { await expect(page.locator('#notice')).toContainText('Saved.'); }

test('officer and reviewer complete the persistent supervisory journey',async ({page,context})=>{
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await open(page,'w4');
  await page.getByRole('button',{name:'Open current version',exact:true}).click();
  await expect(page.getByRole('region',{name:'Document content'})).toContainText('NPL ratio: 6.8%');
  await page.getByRole('button',{name:'Close evidence viewer'}).click();
  await open(page,'w2');
  let carry=page.locator('form[data-form="review-carried"]');
  await carry.getByRole('checkbox').check();await save(carry,'Mark carried sections reviewed');await saved(page);
  let editor=page.locator('.section-editors details').first();await editor.locator('summary').click();
  let section=editor.locator('form');
  await section.locator('select[name="state"]').selectOption('updated');
  await section.locator('textarea[name="rationale"]').fill('Current evidence reviewed; an explicit supervisory judgment is recorded for exact-version review.');
  await save(section,'Save section');await saved(page);
  await save(page.locator('form[data-form="assessment-submit"]'),'Submit for review');await saved(page);
  await expect(page.locator('.notice-review')).toContainText('bound to');
  await expect(page.locator('form[data-form="section"]')).toHaveCount(0);
  await identity(page,'reviewer');await open(page,'w5');
  let review=page.locator('form[data-form="assessment-review"]');
  await review.locator('select[name="decision"]').selectOption('returned');
  await review.locator('textarea[name="reason"]').fill('Clarify the supervisory rationale using the supplied document.');
  await save(review,'Record exact-version decision');await saved(page);
  await identity(page,'officer');await open(page,'w2');
  carry=page.locator('form[data-form="review-carried"]');
  await carry.getByRole('checkbox').check();await save(carry,'Mark carried sections reviewed');await saved(page);
  editor=page.locator('.section-editors details').first();await editor.locator('summary').click();
  section=editor.locator('form');
  await section.locator('select[name="state"]').selectOption('updated');
  await section.locator('textarea[name="rationale"]').fill('Revised after return: published source and precise evidence support this current judgment.');
  await save(section,'Save section');await saved(page);
  await save(page.locator('form[data-form="assessment-submit"]'),'Submit for review');await saved(page);
  await identity(page,'reviewer');await open(page,'w5');
  review=page.locator('form[data-form="assessment-review"]');
  await review.locator('select[name="decision"]').selectOption('approved');
  await review.locator('textarea[name="reason"]').fill('Approved this exact immutable submitted content after comparison with its declared baseline.');
  await save(review,'Record exact-version decision');await saved(page);
  await identity(page,'officer');await open(page,'w6');
  const propose=page.locator('form[data-form="action-propose"]');
  await propose.locator('textarea[name="terms"]').fill('Obtain three required items and verify remediation of the credit-file deficiencies.');
  await propose.locator('input[name="deadline"]').fill('2026-12-10');
  await save(propose,'Propose action for authorization');await saved(page);
  await identity(page,'reviewer');
  const authorize=page.locator('form[data-form="action-authorize"]').first();
  await authorize.locator('textarea[name="reason"]').fill('Exact terms and immutable approved finding reviewed.');
  await save(authorize,'Authorize exact terms');await saved(page);
  await identity(page,'officer');
  const issue=page.locator('form[data-form="action-issue"]').first();
  await issue.locator('textarea[name="reason"]').fill('Explicit simulation only; no external communication sent.');
  await save(issue,'Record issuance');await saved(page);
  await page.locator('summary').filter({hasText:'Record an institution response'}).first().click();
  const response=page.locator('form[data-form="action-response"]').first();
  for(const item of await response.locator('input[name="receivedItems"]').all()) await item.check();
  for(const textarea of await response.locator('textarea[name^="content-"]').all()) await textarea.fill('Synthetic required item received with supporting documentation.');
  await response.locator('input[name="commitmentClaims"]').check();
  await response.locator('textarea[name="reason"]').fill('Institution reports completion; receipt does not imply acceptance.');
  await save(response,'Record immutable response');await saved(page);
  await identity(page,'reviewer');
  const assess=page.locator('form[data-form="action-assess-response"]').first();
  await assess.locator('xpath=..').locator('summary').click();
  for(const item of await assess.locator('input[name="acceptedItems"]').all()) await item.check();
  await assess.locator('textarea[name="reason"]').fill('All three received items assessed as adequate for verification.');
  await save(assess,'Record coverage and adequacy');await saved(page);
  await page.getByText('Verify commitments or approve an extension',{exact:true}).click();
  const verify=page.locator('form[data-form="action-verify"]').first();
  await verify.locator('textarea[name="reason"]').fill('Independent evidence-backed verification confirms completion.');
  await save(verify,'Verify completion');await saved(page);
  const close=page.locator('form[data-form="action-close"]').first();
  await close.locator('textarea[name="reason"]').fill('All required commitments verified and required items accepted; closure authorized.');
  await save(close,'Authorize closure');await saved(page);
  await page.reload();
  await expect(page.locator('#screen')).toContainText('closed');
  const second=await context.newPage();await open(second,'w6');await expect(second.locator('#screen')).toContainText('closed');await second.close();
  mkdirSync('.local/screenshots',{recursive:true});
  await page.screenshot({path:'.local/screenshots/closed-action.png',fullPage:true});
  expect(errors).toEqual([]);
});

test('context, keyboard evidence, conflicts, zoom and legacy routes',async ({page,context})=>{
  await open(page,'home','INS-0011');
  for(const route of ['home','w1','w2','w3','w4','w5','w6','w7','w8','c1','m1','overview','flow','coverage','scenarios']){
    await open(page,route,'INS-0011');
    await expect(page.locator('h1').first()).toBeVisible();
    await expect(page.locator('#screen')).not.toContainText('Screen error');
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy();
  }
  await open(page,'w4','INS-0011');
  const trigger=page.getByRole('button',{name:'Open current version',exact:true});
  await trigger.focus();await page.keyboard.press('Enter');
  await expect(page.locator('#close-evidence')).toBeFocused();
  await page.keyboard.press('Escape');await expect(trigger).toBeFocused();
  await page.setViewportSize({width:683,height:384}); // effective CSS viewport at 200% on 1366×768
  for(const route of ['home','w2','w4','w6','m1']){
    await open(page,route,'INS-0011');
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy();
  }
  await page.screenshot({path:'.local/screenshots/zoom-200-equivalent.png',fullPage:true});
  await page.setViewportSize({width:1366,height:768});
  await open(page,'w2','INS-0011');
  const editor=page.locator('.section-editors details').first();await editor.locator('summary').click();
  const form=editor.locator('form');await form.locator('textarea[name="rationale"]').fill('Local text that must survive a save conflict.');
  const other=await context.newPage();await open(other,'w2','INS-0011');
  const otherEditor=other.locator('.section-editors details').first();await otherEditor.locator('summary').click();
  await otherEditor.locator('textarea[name="rationale"]').fill('A second editor saved this revision.');
  await save(otherEditor.locator('form'),'Save section');await saved(other);
  await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.status()===412),form.getByRole('button',{name:'Save section',exact:true}).click()]);await expect(page.locator('#notice')).toContainText('Your edits are preserved');
  await expect(form.locator('textarea[name="rationale"]')).toHaveValue('Local text that must survive a save conflict.');
  await page.getByRole('button',{name:'Load latest alongside my edits'}).click();
  await expect(page.locator('#latest-comparison')).toContainText('A second editor saved this revision.');
  await other.close();
});

test('controlled imports and asynchronous simulated drafting stay inspectable',async ({page})=>{
  await open(page,'w4','INS-0011');
  const preview=page.locator('form[data-form="import-preview"]');
  const items=[{title:'UI synthetic source',sourceOwner:'Synthetic reporting team',period:'2026Q3',receivedDate:'2026-10-20',version:'1',content:'Section 1. Synthetic evidence\n<script>window.evidenceInjected=true</script>\nEvidence remains plain text.',qualityStatus:'unverified'}];
  await preview.locator('textarea[name="items"]').fill(JSON.stringify(items));
  await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/command')),preview.getByRole('button',{name:'Preview import'}).click()]);
  await expect(page.locator('#import-preview')).toContainText('1 valid');
  await Promise.all([page.waitForResponse(r=>r.url().includes('/api/workspace?')),page.getByRole('button',{name:'Commit validated items'}).click()]);await saved(page);
  const document=page.locator('.document-card').filter({hasText:'UI synthetic source'});
  await document.getByRole('button',{name:'Open current version'}).click();
  await expect(page.locator('#evidence-content')).toContainText('<script>window.evidenceInjected=true</script>');
  expect(await page.evaluate(()=>window.evidenceInjected)).toBeUndefined();
  await page.getByRole('button',{name:'Close evidence viewer'}).click();
  await open(page,'w8','INS-0011');
  const generate=page.locator('form[data-form="ai-generate"]');
  await generate.locator('input[name="simulateFailure"]').check();
  await save(generate,'Generate a grounded draft');await saved(page);
  await expect(page.locator('#screen')).toContainText('Draft generation failed.',{timeout:10000});
  await save(page.locator('form[data-form="ai-generate"]'),'Generate a grounded draft');await saved(page);
  await expect(page.locator('form[data-form="ai-adopt"]')).toBeVisible({timeout:10000});
  await save(page.locator('form[data-form="ai-adopt"]').first(),'Adopt into editable draft');await saved(page);
  await open(page,'w2','INS-0011');
  await expect(page.locator('#screen')).toContainText('Simulated drafting assistance.');
});

test('unknown create outcome recovers one command across reload and unsaved dialogs retain focus',async ({page})=>{
  await open(page,'w6','INS-0011');
  let intercepted=false;
  await page.route('**/api/command',async route=>{
    if(!intercepted&&route.request().postDataJSON()?.command==='action.propose'){
      intercepted=true;await route.fetch();await route.abort('failed');
    }else await route.continue();
  });
  const propose=page.locator('form[data-form="action-propose"]');
  await propose.locator('textarea[name="terms"]').fill('Recover this exact synthetic action once after an unknown network outcome.');
  await propose.getByRole('button',{name:'Propose action for authorization'}).click();
  await expect(page.locator('#notice')).toContainText('uncertain');
  await page.reload();
  await expect(page.getByRole('button',{name:'Recover original save'})).toBeVisible();
  await page.getByRole('button',{name:'Recover original save'}).click();
  await expect(page.locator('#notice')).toContainText('server-confirmed');
  const data=await page.request.get('/api/workspace?institution=INS-0011&period=2026Q3');
  const actions=(await data.json()).resources.Action;
  expect(actions.filter(a=>a.terms.startsWith('Recover this exact'))).toHaveLength(1);
  await page.locator('textarea[name="terms"]').fill('Unsaved text to preserve.');
  await page.getByRole('navigation',{name:'Primary navigation'}).getByRole('link',{name:'My work',exact:true}).click();
  const dialog=page.getByRole('dialog');await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('button',{name:'Keep editing'})).toBeFocused();
  await page.keyboard.press('Shift+Tab');await expect(dialog.getByRole('button',{name:'Discard and leave'})).toBeFocused();
  await page.keyboard.press('Tab');await expect(dialog.getByRole('button',{name:'Keep editing'})).toBeFocused();
  await page.keyboard.press('Escape');await expect(dialog).toHaveCount(0);
  await expect(page.locator('textarea[name="terms"]')).toHaveValue('Unsaved text to preserve.');
});

test('rapid context switching ignores delayed data and group links survive reload',async ({page})=>{
  await open(page,'w2');
  let held;
  let reached;
  const waiting=new Promise(resolve=>reached=resolve);
  await page.route('**/api/workspace?**',async route=>{
    if(route.request().url().includes('institution=INS-0011')){held=route;reached();}
    else await route.continue();
  });
  await page.evaluate(()=>{location.hash='/w2?institution=INS-0011&period=2026Q3';});
  await waiting;
  await page.evaluate(()=>{location.hash='/w2?institution=INS-0007&period=2026Q3';});
  await expect(page.locator('#institution')).toHaveValue('INS-0007');
  try {await held.continue();} catch {}
  await expect(page.locator('.eyebrow').first()).toContainText('Sample Thrift Bank — Review Fixture');
  await page.unroute('**/api/workspace?**');
  await page.locator('#group').selectOption('GRP-PACIFIC');
  await expect(page.locator('#institution')).toHaveValue('INS-0011');
  await expect(page).toHaveURL(/group=GRP-PACIFIC/);
  await page.reload();await expect(page.locator('#group')).toHaveValue('GRP-PACIFIC');
  await page.locator('#period').selectOption('2026Q2');
  await expect(page.locator('#screen')).toContainText('No assessment exists');
  await expect(page.locator('form[data-form="section"]')).toHaveCount(0);
});
