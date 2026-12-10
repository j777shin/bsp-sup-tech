import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';

const fixture='INS-0007',otherFixture='INS-0011';
async function open(page,screen='home',institution=fixture,extra={}){
  await page.goto(`/app/?testNavigation=${crypto.randomUUID()}#/${screen}?${new URLSearchParams({institution,period:'2026Q3',...extra})}`);
  await expect(page.locator(screen==='institutions'?'#directory-filter [name=period]':'.contextbar')).toBeVisible();
  await expect(page.locator('#screen h1').first()).toBeVisible();
}
async function workspace(page,institution=fixture,extra={}){const r=await page.request.get('/api/workspace?'+new URLSearchParams({institution,period:'2026Q3',...extra}));expect(r.ok()).toBeTruthy();return r.json();}
async function save(form,name,confirmLabel=null){
  const page=form.page(),response=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'),refreshed=page.waitForResponse(r=>r.url().includes('/api/workspace?'));
  await form.getByRole('button',{name,exact:true}).focus();await page.keyboard.press('Enter');
  if(confirmLabel){const dialog=page.getByRole('dialog');await expect(dialog).toBeVisible();await dialog.getByRole('button',{name:confirmLabel,exact:true}).click();}
  const result=await response;expect(result.status(),await result.text()).toBeLessThan(400);await refreshed;await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
}
async function identity(page,id){
  await page.locator('#open-demo-settings').click();
  await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/session')&&r.request().method()==='POST'),page.waitForResponse(r=>r.url().includes('/api/workspace?')),page.locator('#identity').selectOption(id)]);
  await expect(page.locator('.demo-settings-dialog')).toHaveCount(0);await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
  const session=await page.request.get('/api/session');expect((await session.json()).actor.id).toBe(id);
}
async function reveal(form){await form.evaluate(el=>{for(let p=el.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;});}
async function carryEligible(page){
  const panel=page.locator('.carry-forward-panel');if(!await panel.count())return;
  await panel.locator('summary').first().click();const form=panel.locator('form[data-form="assessment-carried"]');if(!await form.count())return;
  await form.getByRole('button',{name:'Select eligible sections',exact:true}).click();
  await save(form,'Review selected sections','Confirm review');
}
async function editFirst(page,institution,reasonText){
  const data=await workspace(page,institution),a=data.resources.Assessment.find(r=>r.id===data.selectedAssessmentId),draft=data.resources.AssessmentDraft.find(r=>r.id===a.currentDraftId),s=draft.sections.find(r=>r.type==='ram');
  await open(page,'w2',institution,{assessment:a.id,concern:a.concernId,section:s.id});const form=page.locator('form[data-form="assessment-section"]');
  await form.locator('select[name="state"]').selectOption('updated');await form.locator('textarea[name="rationale"]').fill(reasonText);await form.locator('[name=evidenceVersionIds]').first().check();await save(form,'Save section');return {a,s};
}
async function propose(page,institution,terms){
  await open(page,'w6',institution,{compose:'action'});const f=page.locator('form[data-form="action-propose"]');
  const data=await workspace(page,institution),c=data.resources.Concern.find(r=>!['closed','dismissed'].includes(r.status)),finding=data.resources.Finding.find(r=>r.concernId===c.id&&r.approvedVersionId);
  await f.locator('[name=concernId]').selectOption(c.id);await f.locator('[name=findingVersionId]').selectOption(finding.approvedVersionId);await f.locator('[name=terms]').fill(terms);await f.locator('[name=deadline]').fill('2026-12-10');await f.locator('[name=requiredItems]').fill('Portfolio return\nBoard review minutes\nRemediation plan');await f.locator('[name=commitments]').fill('Verify portfolio remediation');return f;
}
async function command(page,cmd,rid,payload,institution=otherFixture){const data=await workspace(page,institution),r=Object.values(data.resources).flat().find(r=>r.id===rid);const result=await page.request.post('/api/command',{headers:{'If-Match':`"${r?.revision||0}"`,'Idempotency-Key':crypto.randomUUID()},data:{command:cmd,resourceId:rid,institutionId:institution,payload}});expect(result.ok(),await result.text()).toBeTruthy();return result.json();}

test('officer and reviewer complete the persistent supervisory journey',async({page,context})=>{
  // This serial journey includes two submissions/reviews, RAM application, issuance,
  // adequacy, verification, closure and two fresh-page checks. The hosted runner
  // exceeded the old30s overall budget after closure; assertion waits stay unchanged.
  test.setTimeout(90000);
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await open(page,'evidence');const source=page.locator('table tbody tr').filter({hasText:'Quarterly credit quality review'});await source.getByRole('button',{name:'Open current version',exact:true}).click();await expect(page.getByRole('region',{name:'Document content'})).toContainText('NPL ratio: 6.8%');await page.getByRole('button',{name:'Close evidence viewer'}).click();
  await open(page,'w2');await carryEligible(page);await editFirst(page,fixture,'Current evidence reviewed; an explicit supervisory judgment is recorded for exact-version review.');
  await save(page.locator('form[data-form="assessment-submit"]'),'Submit for review','Submit for review');await expect(page.locator('form[data-form="assessment-section"]')).toHaveCount(0);
  await identity(page,'reviewer');await open(page,'w5');await page.getByRole('link',{name:'Review submission',exact:true}).first().click();
  let review=page.locator('form[data-form="assessment-review"]');await review.locator('[name=reason]').fill('Clarify the supervisory rationale using the supplied document.');await save(review,'Return for revision','Return for revision');
  await identity(page,'officer');await open(page,'w2');await carryEligible(page);await editFirst(page,fixture,'Revised after return: the source and precise evidence support this current judgment.');await save(page.locator('form[data-form="assessment-submit"]'),'Submit for review','Submit for review');
  await identity(page,'reviewer');await open(page,'w5');await page.getByRole('link',{name:'Review submission',exact:true}).first().click();review=page.locator('form[data-form="assessment-review"]');await review.locator('[name=reason]').fill('Approve the displayed submitted version after baseline comparison.');await save(review,'Approve assessment','Approve assessment');
  await expect(page.locator('[data-ram-application]')).toContainText('Approved assessment awaiting RAM application');
  const applyRAM=page.locator('form[data-form="ram-apply"]');await applyRAM.getByRole('checkbox').check();await applyRAM.locator('[name=reason]').fill('Apply the exact approved version after comparing changes with the prior RAM.');await save(applyRAM,'Apply approved version to RAM','Apply to RAM');
  await expect(page.locator('[data-ram-application]')).toContainText('The applied RAM matches the approved assessment');
  await identity(page,'officer');const proposal=await propose(page,fixture,'Obtain three items and verify remediation of the credit-file deficiencies.');await save(proposal,'Propose action');
  let data=await workspace(page),action=data.resources.Action.find(a=>a.terms.startsWith('Obtain three items'));await open(page,'w6',fixture,{action:action.id,concern:action.concernId});
  const concernStatusBefore=data.resources.Concern.find(c=>c.id===action.concernId).status;
  await identity(page,'reviewer');let form=page.locator('form[data-form="action-authorize"]');await form.locator('[name=reason]').fill('Exact action terms and approved finding reviewed.');await save(form,'Authorize action','Authorize action');
  await identity(page,'officer');form=page.locator('form[data-form="action-issue"]');await form.locator('[name=dispatchReference]').fill('SIM-UI-JOURNEY');await form.locator('[name=reason]').fill('Explicit simulation; no external communication.');await save(form,'Record issuance');
  form=page.locator('form[data-form="action-response"]');await reveal(form);for(const checkbox of await form.locator('[name=receivedItems]').all())await checkbox.check();for(const input of await form.locator('textarea[name^="content-"]').all())await input.fill('Synthetic required item received with supporting documentation.');for(const fieldset of await form.locator('[data-response-item]').all())await fieldset.locator('input[type=checkbox][name^="evidence-"]').first().check();await form.locator('[name=commitmentClaims]').check();await form.locator('[name=reason]').fill('Institution claims completion; receipt needs adequacy assessment.');await save(form,'Record response');
  await identity(page,'reviewer');form=page.locator('form[data-form="action-assess-response"]').first();await reveal(form);for(const input of await form.locator('select[name^="decision-"]').all())await input.selectOption('accepted');for(const input of await form.locator('textarea[name^="itemReason-"]').all())await input.fill('Item accepted as adequate after inspecting the cited source.');await form.locator('[name=reason]').fill('All three required items are adequate for verification.');await save(form,'Save response assessment');
  form=page.locator('form[data-form="action-verify"]').first();await reveal(form);await expect(form.locator('[name=evidenceVersionIds]:checked')).toHaveCount(0);await form.locator('[name=evidenceVersionIds]').first().check();await form.locator('[name=reason]').fill('Independent evidence-backed verification confirms completion.');await save(form,'Verify completion');
  const register=await context.newPage();await open(register,'w6',fixture);const verifiedRow=register.locator('[data-action-row]').filter({hasText:'Obtain three items'});await expect(verifiedRow).toContainText('All required commitments verified');await expect(verifiedRow.locator('.deadline-overdue')).toHaveCount(0);await register.close();
  form=page.locator('form[data-form="action-close"]');await reveal(form);await form.locator('[name=nextReviewDate]').fill('2027-03-31');await form.locator('[name=reason]').fill('All required commitments verified and required items accepted.');await save(form,'Authorize closure','Authorize closure');
  await page.reload();await expect(page.locator('#screen')).toContainText('Closed');const second=await context.newPage();await open(second,'w6',fixture,{action:action.id});await expect(second.locator('#screen')).toContainText('Closed');await second.close();
  const closedData=await workspace(page),continuing=closedData.resources.Concern.find(c=>c.id===action.concernId);
  expect(continuing.status).toBe(concernStatusBefore);expect(continuing.nextReviewDate).toBe('2027-03-31');expect(continuing.outcomeRecord.at(-1).outcome).toBe('closed');
  expect(closedData.resources.TicklerEntry.some(t=>t.sourceRef===action.id&&t.closureDecisionId)).toBeTruthy();
  mkdirSync('.local/screenshots',{recursive:true});await page.screenshot({path:'.local/screenshots/closed-action.png',fullPage:true});expect(errors).toEqual([]);
});

test('context, keyboard evidence, field conflicts, zoom and legacy links',async({page,context})=>{
  // This scenario performs 24 full page loads plus responsive and second-editor checks.
  // Keep individual assertion waits unchanged; allow the complete CI journey to finish.
  test.setTimeout(60000);
  for(const screen of ['home','institutions','w1','w2','w3','concerns','w4','evidence','w5','w6','w7','w8','drafting','c1','m1','overview','flow','coverage','scenarios']){await open(page,screen,otherFixture);await expect(page.locator('#screen')).not.toContainText('Screen error');expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy();}
  await open(page,'institutions',otherFixture);await page.getByRole('link',{name:'Open workspace',exact:true}).last().click();await page.getByRole('link',{name:'Original one-bank view',exact:true}).click();await expect(page.getByRole('heading',{name:'Current assessments'})).toBeVisible();await page.locator('#screen').getByRole('link',{name:'Risk-area dashboard',exact:true}).click();await expect(page.locator('.indicator-trend').first()).toBeVisible();await page.getByRole('link',{name:'Liquidity',exact:true}).click();await expect(page).toHaveURL(/risk=liquidity/);
  await open(page,'c1/thresholds',otherFixture,{code:'CAR'});await expect(page.locator('#library-filter [name=libraryCode]')).toHaveValue('CAR');await expect(page.locator('#screen')).toContainText('Capital adequacy');
  await open(page,'scenarios/S8',otherFixture);await expect(page.locator('select[name=scen]')).toHaveValue('S8');const scenarioLink=page.locator('#screen a[href*="/w2"]').first();if(await scenarioLink.count()){await scenarioLink.click();await expect(page).toHaveURL(/\/w2/);await expect(page.locator('#screen')).not.toContainText('Screen error');}
  await open(page,'evidence',otherFixture);const trigger=page.locator('table tbody tr').filter({hasText:'Quarterly credit quality review'}).getByRole('button',{name:'Open current version',exact:true});await trigger.focus();await page.keyboard.press('Enter');await expect(page.locator('#close-evidence')).toBeFocused();await page.keyboard.press('Escape');await expect(trigger).toBeFocused();
  await page.setViewportSize({width:683,height:384});for(const screen of ['home','w2','evidence','w6','m1']){await open(page,screen,otherFixture);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy();}await page.screenshot({path:'.local/screenshots/zoom-200-equivalent.png',fullPage:true});await page.setViewportSize({width:1366,height:768});
  let data=await workspace(page,otherFixture),a=data.resources.Assessment.find(a=>a.id===data.selectedAssessmentId),draft=data.resources.AssessmentDraft.find(r=>r.id===a.currentDraftId),section=draft.sections.find(s=>s.type==='ram');const selected={assessment:a.id,concern:a.concernId,section:section.id};await open(page,'w2',otherFixture,selected);const form=page.locator('form[data-form="assessment-section"]');await form.locator('[name=state]').selectOption('updated');await form.locator('[name=rationale]').fill('Local text that must survive a save conflict.');
  const other=await context.newPage();await open(other,'w2',otherFixture,selected);const otherForm=other.locator('form[data-form="assessment-section"]');await otherForm.locator('[name=state]').selectOption('updated');await otherForm.locator('[name=rationale]').fill('A second editor saved this revision.');await save(otherForm,'Save section');
  await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.status()===412),form.getByRole('button',{name:'Save section',exact:true}).click()]);await expect(form.locator('[name=rationale]')).toHaveValue('Local text that must survive a save conflict.');await page.getByRole('button',{name:'Compare changes',exact:true}).click();await expect(page.locator('#latest-comparison')).toContainText('A second editor saved this revision.');await expect(page.locator('#latest-comparison')).not.toContainText('latest.resources');await other.close();
});

test('controlled imports and asynchronous simulated drafting remain inspectable',async({page})=>{
  await open(page,'evidence',otherFixture);await page.getByRole('button',{name:'Import evidence',exact:true}).click();const form=page.locator('form[data-form="import-preview"]');await form.locator('[name=title]').fill('UI synthetic source');await form.locator('[name=sourceOwner]').fill('Synthetic reporting team');await form.locator('[name=receivedDate]').fill('2026-10-20');await form.locator('[name=content]').fill('Section 1. Synthetic evidence\n<script>window.evidenceInjected=true</script>\nEvidence remains plain text.');await form.getByRole('button',{name:'Preview import'}).click();await expect(page.locator('#import-preview')).toContainText('1 valid');await Promise.all([page.waitForResponse(r=>r.url().includes('/api/workspace?')),page.getByRole('button',{name:'Commit validated items'}).click()]);const row=page.locator('table tbody tr').filter({hasText:'UI synthetic source'});await row.getByRole('button',{name:'Open current version',exact:true}).click();await expect(page.locator('#evidence-content')).toContainText('<script>window.evidenceInjected=true</script>');expect(await page.evaluate(()=>window.evidenceInjected)).toBeUndefined();await page.getByRole('button',{name:'Close evidence viewer'}).click();
  await page.locator('#open-demo-settings').click();await page.locator('#simulate-failure').check();await page.getByRole('dialog').getByRole('button',{name:'Done',exact:true}).click();await open(page,'drafting',otherFixture);let generate=page.locator('form[data-form="drafting-run"]');await generate.locator('[name=evidenceVersionIds]').first().check();await save(generate,'Prepare draft suggestion');await expect(page.locator('#screen')).toContainText('Draft generation failed.',{timeout:10000});await page.locator('#open-demo-settings').click();await page.locator('#simulate-failure').uncheck();await page.getByRole('dialog').getByRole('button',{name:'Done',exact:true}).click();generate=page.locator('form[data-form="drafting-run"]');await generate.locator('[name=evidenceVersionIds]').first().check();await save(generate,'Prepare draft suggestion');const adopt=page.locator('form[data-form="drafting-adopt"]').first();await expect(adopt).toBeVisible({timeout:10000});await adopt.locator('[name=sectionId]').selectOption({index:1});await save(adopt,'Insert into assessment draft','Insert into draft');const data=await workspace(page,otherFixture);expect(data.resources.AssessmentDraft.some(d=>d.sections.some(s=>s.rationale.includes('Simulated drafting assistance.')))).toBeTruthy();
});

test('uncertain create recovers once across reload and dirty switches save discard or cancel',async({page})=>{
  const f=await propose(page,otherFixture,'Recover this exact synthetic action once after an unknown network outcome.');let intercepted=false;await page.route('**/api/command',async route=>{if(!intercepted&&route.request().postDataJSON()?.command==='action.propose'){intercepted=true;await route.fetch();await route.abort('failed');}else await route.continue();});await f.getByRole('button',{name:'Propose action',exact:true}).click();await expect(page.locator('#notice')).toContainText('uncertain');await page.reload();await page.getByRole('button',{name:'Recover original save'}).click();await expect(page.locator('#notice')).toContainText('Original save recovered');const data=await workspace(page,otherFixture);expect(data.resources.Action.filter(a=>a.terms.startsWith('Recover this exact'))).toHaveLength(1);await page.unroute('**/api/command');
  const proposal=await propose(page,otherFixture,'Unsaved text to preserve.');await page.getByRole('navigation',{name:'Primary navigation'}).getByRole('link',{name:'My work',exact:true}).click();const dialog=page.getByRole('dialog');await expect(dialog.getByRole('button',{name:'Cancel',exact:true})).toBeFocused();await page.keyboard.press('Shift+Tab');await expect(dialog.getByRole('button',{name:'Save and switch'})).toBeFocused();await page.keyboard.press('Tab');await expect(dialog.getByRole('button',{name:'Cancel',exact:true})).toBeFocused();await page.keyboard.press('Escape');await expect(proposal.locator('[name=terms]')).toHaveValue('Unsaved text to preserve.');await page.getByRole('navigation',{name:'Primary navigation'}).getByRole('link',{name:'My work',exact:true}).click();await page.getByRole('dialog').getByRole('button',{name:'Discard and switch'}).click();await expect(page.getByRole('heading',{name:'My work',exact:true})).toBeVisible();
  await editFirst(page,otherFixture,'Initial saved rationale before a dirty switch.');const sectionForm=page.locator('form[data-form="assessment-section"]');await sectionForm.locator('[name=rationale]').fill('Saved against the original authorized draft before switching context.');const switched=page.waitForResponse(r=>r.url().includes('/api/workspace?')&&r.url().includes('institution=INS-0007'));await page.locator('#institution').selectOption(fixture);await page.getByRole('dialog').getByRole('button',{name:'Save and switch'}).click();await switched;await expect(page.locator('#institution')).toHaveValue(fixture);await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');const after=await workspace(page,otherFixture);expect(after.resources.AssessmentDraft.some(d=>d.sections.some(s=>s.rationale.includes('Saved against the original authorized draft')))).toBeTruthy();
});

test('rapid context switching ignores delayed records and group context survives reload',async({page})=>{
  await open(page,'w2');let held,reached;const waiting=new Promise(resolve=>reached=resolve);await page.route('**/api/workspace?**',async route=>{if(route.request().url().includes('institution=INS-0011')){held=route;reached();}else await route.continue();});await page.evaluate(()=>{location.hash='/w2?institution=INS-0011&period=2026Q3';});await waiting;await page.evaluate(()=>{location.hash='/w2?institution=INS-0007&period=2026Q3';});await expect(page.locator('#institution')).toHaveValue(fixture);try{await held.continue();}catch{}await expect(page.locator('#screen')).toContainText('Sample Thrift Bank 07');await page.unroute('**/api/workspace?**');await page.locator('#group').selectOption('GRP-PACIFIC');await expect(page.locator('#institution')).toHaveValue(otherFixture);await expect(page).toHaveURL(/group=GRP-PACIFIC/);await page.reload();await expect(page.locator('#group')).toHaveValue('GRP-PACIFIC');await page.locator('#period').selectOption('2026Q2');await expect(page.locator('#screen')).toContainText('No assessment is available');await expect(page.locator('form[data-form="assessment-section"]')).toHaveCount(0);
});

test('two same-period assessments target selected edits review and drafting adoption',async({page})=>{
  execFileSync('python3',['-c',`import copy\nfrom app.backend.core import Store\ns=Store('.local/ui-test.sqlite3')\nwith s.transaction():\n a=s.get('Assessment','ASM-INS-0011'); base=s.get('AssessmentVersion',a['approvedVersionId']); draft=s.get('AssessmentDraft',a['currentDraftId'])\n s.create('Concern','CON-UI-second','INS-0011',{'title':'Separate liquidity concern','status':'investigating','ownerId':'officer','rationale':'Independent synthetic test concern','nextReviewDate':'2026-12-23'})\n s.create('AssessmentVersion','ASV-UI-second-baseline','INS-0011',{**base,'assessmentId':'ASM-UI-second','concernId':'CON-UI-second'},immutable=True)\n s.create('AssessmentDraft','DRF-UI-second','INS-0011',{**draft,'assessmentId':'ASM-UI-second','concernId':'CON-UI-second','baselineVersionId':'ASV-UI-second-baseline','status':'editable'})\n s.create('Assessment','ASM-UI-second','INS-0011',{'title':'Liquidity review for separate concern','concernId':'CON-UI-second','period':'2026Q3','approvedVersionId':'ASV-UI-second-baseline','currentDraftId':'DRF-UI-second','activeReviewId':None,'lastSubmittedVersionId':None})\ns.close()`]);
  await open(page,'w2',otherFixture);await expect(page.getByRole('heading',{name:'Assessments & reviews',exact:true})).toBeVisible();await expect(page.locator('form[data-form="assessment-section"]')).toHaveCount(0);let data=await workspace(page,otherFixture),first=data.resources.Assessment.find(a=>a.id==='ASM-INS-0011'),before=JSON.stringify(data.resources.AssessmentDraft.find(d=>d.id===first.currentDraftId));const second=data.resources.Assessment.find(a=>a.id==='ASM-UI-second'),draft=data.resources.AssessmentDraft.find(d=>d.id===second.currentDraftId),s=draft.sections[0];
  await command(page,'assessment.save',second.id,{sections:draft.sections.map(s=>({...s,state:'updated',rationale:s.rationale||'Reviewed current source evidence.'}))});await open(page,'w2',otherFixture,{assessment:second.id,concern:second.concernId,section:s.id});await expect(page.getByRole('heading',{name:'Liquidity review for separate concern',exact:true})).toBeVisible();const form=page.locator('form[data-form="assessment-section"]');await expect(form).toHaveAttribute('data-resource-id',second.id);await form.locator('[name=state]').selectOption('updated');await form.locator('[name=rationale]').fill('Only the selected second concern receives this current judgment.');await save(form,'Save section');
  await open(page,'drafting',otherFixture,{assessment:second.id,concern:second.concernId,section:s.id});const generate=page.locator('form[data-form="drafting-run"]');await generate.locator('[name=evidenceVersionIds]').first().check();await save(generate,'Prepare draft suggestion');const adopt=page.locator('form[data-form="drafting-adopt"]').first();await expect(adopt).toBeVisible({timeout:10000});await save(adopt,'Insert into assessment draft','Insert into draft');data=await workspace(page,otherFixture);expect(JSON.stringify(data.resources.AssessmentDraft.find(d=>d.id===first.currentDraftId))).toBe(before);expect(data.resources.AssessmentDraft.find(d=>d.id===second.currentDraftId).sections.find(x=>x.id===s.id).rationale).toContain('Simulated drafting assistance.');
  await open(page,'w2',otherFixture,{assessment:second.id,concern:second.concernId});await save(page.locator('form[data-form="assessment-submit"]'),'Submit for review','Submit for review');await identity(page,'reviewer');await open(page,'w5',otherFixture);const row=page.locator('table tbody tr').filter({hasText:'Liquidity review for separate concern'});await row.getByRole('link',{name:'Review submission'}).click();const review=page.locator('form[data-form="assessment-review"]');await expect(review).toHaveAttribute('data-resource-id',second.id);await review.locator('[name=reason]').fill('Return only this selected assessment for further independent work.');await save(review,'Return for revision','Return for revision');data=await workspace(page,otherFixture);expect(data.resources.Assessment.find(a=>a.id===second.id).activeReviewId).toBeNull();expect(JSON.stringify(data.resources.AssessmentDraft.find(d=>d.id===first.currentDraftId))).toBe(before);
});

test('portfolio destinations clear an incompatible inherited institution group',async({page})=>{
  await open(page,'w2',otherFixture,{group:'GRP-PACIFIC'});
  await expect(page.locator('#group')).toHaveValue('GRP-PACIFIC');
  await page.getByRole('navigation',{name:'Primary navigation'}).getByRole('link',{name:'My work',exact:true}).click();
  await expect(page.getByRole('heading',{name:'My work',exact:true})).toBeVisible();
  const row=page.locator('table.queue-table tbody tr').filter({hasText:'Sample Thrift Bank 07'}).first();
  await expect(row).toBeVisible();
  const target=row.getByRole('link',{name:'Open',exact:true});
  await expect(target).not.toHaveAttribute('href',/group=GRP-PACIFIC/);
  const response=page.waitForResponse(r=>r.url().includes('/api/workspace?')&&r.url().includes('institution=INS-0007'));
  await target.click();expect((await response).status()).toBe(200);
  await expect(page.locator('#institution')).toHaveValue(fixture);
  await expect(page.locator('#group')).toHaveValue('');
  await expect(page.locator('#screen h1')).toContainText('Credit quality');
  await expect(page.locator('#notice')).not.toContainText('outside the selected group');
});


test('officer escalation drilldown opens the actual action record',async({page})=>{
  await open(page,'m1',otherFixture);
  const action=await command(page,'action.propose','ACT-'+crypto.randomUUID(),{concernId:'CON-'+otherFixture,findingVersionId:'FNV-'+otherFixture+'-baseline',terms:'Inspect the action behind this escalation review.',deadline:'2026-12-10',requiredItems:[{id:'return',label:'Portfolio return'}],commitments:[{id:'verify',label:'Verify portfolio review',required:true,deadline:'2026-12-10'}]},otherFixture);
  await identity(page,'reviewer');
  await command(page,'action.authorize',action.id,{termsHash:action.termsHash,reason:'Authorize exact terms for a synthetic escalation fixture.'},otherFixture);
  await identity(page,'officer');
  await command(page,'action.issue',action.id,{mode:'simulated',dispatchReference:'SIM-ESCALATION-DRILLDOWN',reason:'Record explicit synthetic issuance.'},otherFixture);
  const evaluated=await command(page,'overdue.evaluate','OVERDUE-'+crypto.randomUUID(),{},otherFixture);
  const escalation=evaluated.created.find(r=>r.actionId===action.id);expect(escalation).toBeTruthy();
  await open(page,'m1',otherFixture,{managementQueue:'escalations',escalation:escalation.id});
  const panel=page.locator('.linked-record').filter({hasText:'Verify portfolio review'});
  const link=panel.getByRole('link',{name:'Open action',exact:true});
  await expect(link).toHaveAttribute('href',new RegExp('#/w6\\?.*action='+action.id));
  await link.click();
  await expect(page.locator('#screen')).toHaveAttribute('data-screen','w6');
  await expect(page).toHaveURL(new RegExp('action='+action.id));
  await expect(page.locator('#screen')).toContainText('Inspect the action behind this escalation review.');
});
