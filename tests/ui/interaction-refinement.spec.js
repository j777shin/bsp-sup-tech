import {test,expect} from '@playwright/test';
async function workspace(page){return (await page.request.get('/api/workspace?institution=INS-0011&period=2026Q3')).json();}
async function setup(page){
  await page.request.post('/api/session',{data:{identity:'officer'}});
  let data=await workspace(page),assessment=data.resources.Assessment.find(a=>a.id==='ASM-INS-0011');
  if(!assessment.currentDraftId){await page.request.post('/api/command',{headers:{'If-Match':`"${assessment.revision}"`,'Idempotency-Key':crypto.randomUUID()},data:{command:'assessment.start',resourceId:assessment.id,institutionId:'INS-0011',payload:{}}});data=await workspace(page);}
  return data;
}
async function editor(page,extra=''){
  await page.goto(`/app/?interaction=${Date.now()}#/w2?institution=INS-0011&period=2026Q3&assessment=ASM-INS-0011${extra}`);
  await expect(page.locator('#screen[data-screen="w2"]')).toBeVisible();
  const form=page.locator('form[data-form="assessment-section"]');if(!await form.count()){await page.locator('.matrix-cell').first().click();await expect(form).toBeVisible();}return form;
}
async function save(form){await form.getByRole('button',{name:'Save section',exact:true}).click();await expect(form.page().locator('#notice')).toHaveText('Saved.');}

test('field comparison deliberately adopts current values and preserves scroll and focus',async({page})=>{
  await setup(page);let form=await editor(page);
  await form.locator('[name=state]').selectOption('updated');
  await form.locator('[name=rationale]').fill('Local officer wording to reconcile deliberately.');
  const data=await workspace(page),a=data.resources.Assessment.find(v=>v.id==='ASM-INS-0011'),draft=data.resources.AssessmentDraft.find(v=>v.id===a.currentDraftId),sectionId=await form.getAttribute('data-section-id');
  const sections=draft.sections.map(s=>s.id===sectionId?{...s,state:'updated',rationale:'New server wording from a second permitted editor.'}:s);
  const response=await page.request.post('/api/command',{headers:{'If-Match':`"${a.revision}"`,'Idempotency-Key':crypto.randomUUID()},data:{command:'assessment.save',resourceId:a.id,institutionId:a.institutionId,payload:{sections,sectionIds:[sectionId]}}});expect(response.ok()).toBeTruthy();
  await form.getByRole('button',{name:'Save section',exact:true}).click();await expect(page.locator('#notice')).toContainText('Your edits are kept');
  await page.getByRole('button',{name:'Compare changes'}).click();
  const comparison=page.locator('.conflict-panel');await expect(comparison).toContainText('Local officer wording');await expect(comparison).toContainText('New server wording');
  await comparison.getByRole('row').filter({hasText:'Rationale'}).getByLabel('Current',{exact:true}).check();
  await page.getByRole('button',{name:'Continue with selected values'}).click();
  form=page.locator('form[data-form="assessment-section"]');await expect(form.locator('[name=rationale]')).toHaveValue('New server wording from a second permitted editor.');
  await form.locator('[name=rationale]').focus();await page.locator('#main').evaluate(el=>el.scrollTop=220);
  const before=await page.locator('#main').evaluate(el=>el.scrollTop);
  // Programmatic submit keeps the editing field focused; UI must restore it after refresh.
  await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'),form.evaluate(el=>el.requestSubmit())]);
  await expect(page.locator('#notice')).toHaveText('Saved.');
  await expect(page.locator('form[data-form="assessment-section"] [name=rationale]')).toBeFocused();
  expect(Math.abs((await page.locator('#main').evaluate(el=>el.scrollTop))-before)).toBeLessThan(8);
});

test('dirty switch conflict keeps original identity, institution and edits',async({page})=>{
  await setup(page);const form=await editor(page);
  await form.locator('[name=state]').selectOption('updated');await form.locator('[name=rationale]').fill('Keep this wording in the original context after a failed switch.');
  const d=await workspace(page),a=d.resources.Assessment.find(v=>v.id==='ASM-INS-0011'),draft=d.resources.AssessmentDraft.find(v=>v.id===a.currentDraftId),sid=await form.getAttribute('data-section-id');
  await page.request.post('/api/command',{headers:{'If-Match':`"${a.revision}"`,'Idempotency-Key':crypto.randomUUID()},data:{command:'assessment.save',resourceId:a.id,institutionId:a.institutionId,payload:{sections:draft.sections.map(s=>s.id===sid?{...s,state:'updated',rationale:'A concurrent save before the context switch.'}:s),sectionIds:[sid]}}});
  await page.locator('#institution').selectOption('INS-0007');await page.getByRole('dialog').getByRole('button',{name:'Save and switch'}).click();
  await expect(page.locator('#notice')).toContainText('Your edits are kept');await expect(page.locator('#institution')).toHaveValue('INS-0011');
  await expect(page.locator('[name=rationale]').first()).toHaveValue('Keep this wording in the original context after a failed switch.');
  await expect(page).toHaveURL(/institution=INS-0011/);
});

test('reload buffers retain only the selected actor and record without enabling unresolved submission',async({page})=>{
  await setup(page);let form=await editor(page);const sid=await form.getAttribute('data-section-id');
  await form.locator('[name=state]').selectOption('updated');await form.locator('[name=rationale]').fill('Unsaved scoped wording retained across this page reload.');
  await page.reload();form=page.locator('form[data-form="assessment-section"]');await expect(form).toHaveAttribute('data-section-id',sid);await expect(form.locator('[name=rationale]')).toHaveValue('Unsaved scoped wording retained across this page reload.');
  await page.locator('#open-demo-settings').click();await page.locator('#identity').selectOption('reviewer');await page.getByRole('dialog').getByRole('button',{name:'Discard and switch'}).click();
  await expect(page.locator('#identity-name')).toContainText('Teresa');await expect(page.locator('form[data-form="assessment-section"]')).toHaveCount(0);
  await page.locator('#open-demo-settings').click();await page.locator('#identity').selectOption('officer');await expect(page.locator('#identity-name')).toContainText('Lara');
  form=page.locator('form[data-form="assessment-section"]');await expect(form.locator('[name=rationale]')).not.toHaveValue('Unsaved scoped wording retained across this page reload.');
  const unresolved=page.locator('form[data-form="assessment-submit"] button[type=submit]');
  if((await page.locator('.workbench-toolbar').innerText()).includes('sections need attention'))await expect(unresolved).toBeDisabled();
});

test('delayed historical source data cannot replace a newly restricted identity',async({page})=>{
  await setup(page);await page.goto(`/app/?source-race=${Date.now()}#/home?institution=INS-0007&period=2026Q3`);await expect(page.locator('#screen[data-screen="home"]')).toBeVisible();
  let held,response,resolveReached,first=true;const reached=new Promise(resolve=>resolveReached=resolve);
  await page.route('**/api/bootstrap',async route=>{if(first){first=false;held=route;response=await route.fetch();resolveReached();}else await route.continue();});
  await page.evaluate(()=>{location.hash='/scenarios?institution=INS-0007&period=2026Q3';});await reached;
  await page.locator('#open-demo-settings').click();await page.locator('#identity').selectOption('restricted');
  await expect(page.locator('#identity-name')).toContainText('Restricted officer');await expect(page.locator('#screen[data-screen="scenarios"][data-institution="INS-0001"]')).toBeVisible();
  try{await held.fulfill({response});}catch{}
  await expect(page.locator('#screen')).not.toContainText('Sample Thrift Bank 07');await expect(page.locator('#screen')).not.toContainText('Sample Pacific Thrift Bank');
  await expect(page.locator('#screen')).toContainText('Sample Orient Bank');
});

test('submitted-draft transition leaves earlier unsaved wording recoverable after reload',async({page})=>{
  await setup(page);const form=await editor(page);await form.locator('[name=state]').selectOption('updated');await form.locator('[name=rationale]').fill('Earlier unsaved wording that must remain recoverable after submission.');
  let d=await workspace(page),a=d.resources.Assessment.find(v=>v.id==='ASM-INS-0011'),draft=d.resources.AssessmentDraft.find(v=>v.id===a.currentDraftId);
  const send=async(name,payload)=>{const response=await page.request.post('/api/command',{headers:{'If-Match':`"${a.revision}"`,'Idempotency-Key':crypto.randomUUID()},data:{command:name,resourceId:a.id,institutionId:a.institutionId,payload}});expect(response.ok(),await response.text()).toBeTruthy();a=await response.json();};
  await send('assessment.save',{sections:draft.sections.map(s=>({...s,state:'updated',rationale:s.rationale||'Explicit synthetic review for the concurrent-submission regression.'}))});await send('assessment.submit',{});
  await page.reload();await expect(page.locator('#earlier-draft-edits')).toContainText('Unsaved text from an earlier draft');
  await page.locator('#earlier-draft-edits summary').click();await expect(page.locator('#earlier-draft-edits textarea')).toHaveValue('Earlier unsaved wording that must remain recoverable after submission.');await expect(page.locator('form[data-form="assessment-section"]')).toHaveCount(0);
  // Return the synthetic submission so other independent cases can continue using this isolated fixture.
  d=await workspace(page);const review=d.resources.Review.find(v=>v.id===a.activeReviewId);await page.request.post('/api/session',{data:{identity:'reviewer'}});await send('assessment.review',{decision:'returned',versionId:review.versionId,reason:'Return the concurrent synthetic submission for further individual review.'});await page.request.post('/api/session',{data:{identity:'officer'}});
});

test('a confirmed save with failed refresh reports the distinction and reloads the saved text',async({page})=>{
  await setup(page);const form=await editor(page);await form.locator('[name=state]').selectOption('updated');await form.locator('[name=rationale]').fill('Server-confirmed wording retained when only the refresh fails.');
  let failed=false;await page.route('**/api/workspace?**',async route=>{if(!failed){failed=true;await route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{code:'TEMPORARY_READ_FAILURE',message:'The updated view is temporarily unavailable.'}})});}else await route.continue();});
  await form.getByRole('button',{name:'Save section',exact:true}).click();await expect(page.locator('#notice')).toHaveText('Saved, but the updated view could not be loaded. Reload to continue.');
  await page.reload();await expect(page.locator('form[data-form="assessment-section"] [name=rationale]')).toHaveValue('Server-confirmed wording retained when only the refresh fails.');
});

async function importCitationSource(page){
  const id=crypto.randomUUID(),response=await page.request.post('/api/command',{headers:{'If-Match':'"0"','Idempotency-Key':crypto.randomUUID()},data:{command:'evidence.import',resourceId:'IMPORT-citation-'+id,institutionId:'INS-0011',payload:{items:[{title:'Synthetic citation restoration '+id,sourceOwner:'Synthetic test reporting team',period:'2026Q3',receivedDate:'2026-11-20',version:'1',qualityStatus:'verified',content:'Synthetic source header\nSection 1. Credit review\nLocal cited finding\nLocal supporting detail\nSection 2. Review conclusion\nIndependent source confirmation\nNo real institution data.'}]}}});
  expect(response.ok(),await response.text()).toBeTruthy();return (await response.json()).versionIds[0];
}
async function chooseUnsavedCitation(form,versionId){
  await form.locator('[name=state]').selectOption('updated');
  for(const input of await form.locator('input[name=evidenceVersionIds]:checked').all())await input.uncheck();
  await form.locator(`input[name=evidenceVersionIds][value="${versionId}"]`).check();
  await form.locator('.citation-locations summary').click();
  await form.locator(`[name="citationSection:${versionId}"]`).fill('Section 1. Deliberate local passage');
  await form.locator(`[name="citationStart:${versionId}"]`).fill('3');
  await form.locator(`[name="citationEnd:${versionId}"]`).fill('4');
}
async function expectPreciseCitation(form,versionId){
  await expect(form.locator(`input[name=evidenceVersionIds][value="${versionId}"]`)).toBeChecked();
  await expect(form.locator(`[name="citationSection:${versionId}"]`)).toHaveValue('Section 1. Deliberate local passage');
  await expect(form.locator(`[name="citationStart:${versionId}"]`)).toHaveValue('3');
  await expect(form.locator(`[name="citationEnd:${versionId}"]`)).toHaveValue('4');
}
async function expectStoredCitation(page,sectionId,versionId){
  const d=await workspace(page),a=d.resources.Assessment.find(v=>v.id==='ASM-INS-0011'),draft=d.resources.AssessmentDraft.find(v=>v.id===a.currentDraftId),s=draft.sections.find(v=>v.id===sectionId);
  expect(s.evidenceVersionIds).toEqual([versionId]);expect(s.evidenceCitations).toEqual([{versionId,locator:{section:'Section 1. Deliberate local passage',startLine:3,endLine:4}}]);
}

test('citation buffer restores a newly selected version and custom passage through reload',async({page})=>{
  await setup(page);const versionId=await importCitationSource(page);let form=await editor(page),sectionId=await form.getAttribute('data-section-id');
  await chooseUnsavedCitation(form,versionId);await form.locator('[name=rationale]').fill('Explicit current judgment with a deliberately selected source passage.');
  await page.reload();form=page.locator('form[data-form="assessment-section"]');
  await expectPreciseCitation(form,versionId);await expect(form.locator('[name=rationale]')).toHaveValue('Explicit current judgment with a deliberately selected source passage.');
  await save(form);await expectStoredCitation(page,sectionId,versionId);
});

test('citation buffer preserves new-version local passages while reconciling another field',async({page})=>{
  await setup(page);const versionId=await importCitationSource(page);let form=await editor(page),sectionId=await form.getAttribute('data-section-id');
  await chooseUnsavedCitation(form,versionId);await form.locator('[name=rationale]').fill('Local rationale alongside the unsaved precise citation.');
  const d=await workspace(page),a=d.resources.Assessment.find(v=>v.id==='ASM-INS-0011'),draft=d.resources.AssessmentDraft.find(v=>v.id===a.currentDraftId);
  const response=await page.request.post('/api/command',{headers:{'If-Match':`"${a.revision}"`,'Idempotency-Key':crypto.randomUUID()},data:{command:'assessment.save',resourceId:a.id,institutionId:a.institutionId,payload:{sectionIds:[sectionId],sections:draft.sections.map(s=>s.id===sectionId?{...s,state:'updated',rationale:'Concurrent server rationale deliberately chosen during reconciliation.'}:s)}}});expect(response.ok(),await response.text()).toBeTruthy();
  await form.getByRole('button',{name:'Save section',exact:true}).click();await expect(page.locator('#notice')).toContainText('Your edits are kept');await page.getByRole('button',{name:'Compare changes'}).click();
  await page.locator('.conflict-panel').getByRole('row').filter({hasText:'Rationale'}).getByLabel('Current',{exact:true}).check();await page.getByRole('button',{name:'Continue with selected values'}).click();
  form=page.locator('form[data-form="assessment-section"]');await expectPreciseCitation(form,versionId);await expect(form.locator('[name=rationale]')).toHaveValue('Concurrent server rationale deliberately chosen during reconciliation.');
  await save(form);await expectStoredCitation(page,sectionId,versionId);
});
