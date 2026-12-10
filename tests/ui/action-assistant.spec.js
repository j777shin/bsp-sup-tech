import {test,expect} from '@playwright/test';
import {randomUUID} from 'node:crypto';
import {mkdirSync} from 'node:fs';
const port=process.env.BSP_ASSISTANT_UI_PORT||8782;
const base=`http://127.0.0.1:${port}`;
const IID='INS-0007';
const SHOTS='docs/screenshots/delivery-2026-12-15';
// A unique document URL forces a fresh load instead of an identical hash navigation.
const url=(extra={})=>`${base}/app/?actionTest=${randomUUID()}#/w6?${new URLSearchParams({institution:IID,period:'2026Q3',assessment:'ASM-'+IID,concern:'CON-'+IID,compose:'action',...extra})}`;
const prepare=request=>request.getByRole('button',{name:'Prepare evidence-linked action draft',exact:true});
const row=(request,id)=>request.locator('.evidence-choice').filter({has:request.page().locator(`input[value="${id}"]`)});
async function openForm(page){
 await expect(page.locator('#screen[data-screen=w6]')).toBeVisible();await expect(page.locator('#main')).not.toHaveAttribute('aria-busy','true');
 const request=page.locator('[data-form=action-ai-request]');
 await request.evaluate(f=>{for(let p=f.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;});
 return request;
}
async function workspace(page){const r=await page.request.get(`${base}/api/workspace?institution=${IID}&period=2026Q3&assessment=ASM-${IID}`);expect(r.ok(),await r.text()).toBeTruthy();return r.json();}
async function command(page,name,resourceId,payload,revision=0){const r=await page.request.post(`${base}/api/command`,{headers:{'If-Match':`"${revision}"`,'Idempotency-Key':randomUUID()},data:{command:name,resourceId,institutionId:IID,payload}});expect(r.ok(),await r.text()).toBeTruthy();return r.json();}
// Browser-initiated commands only; page.request setup calls are not page requests.
function sentCommands(page){const sent=[];page.on('request',r=>{if(r.method()==='POST'&&r.url().endsWith('/api/command')){try{sent.push(r.postDataJSON());}catch{sent.push({command:'unparsed'});}}});return sent;}
async function expectUnclippedFocus(preview){
 const bounds=await preview.evaluate(el=>{const list=el.closest('.evidence-choice-list'),button=el.getBoundingClientRect(),clip=list.getBoundingClientRect(),style=getComputedStyle(el);return {left:button.left,right:button.right,clipLeft:clip.left+list.clientLeft,clipRight:clip.left+list.clientLeft+list.clientWidth,outline:parseFloat(style.outlineWidth)+parseFloat(style.outlineOffset)};});
 expect(bounds.outline).toBeGreaterThan(0);
 expect(bounds.left-bounds.outline).toBeGreaterThanOrEqual(bounds.clipLeft);
 expect(bounds.right+bounds.outline).toBeLessThanOrEqual(bounds.clipRight);
}
// Viewport captures after scrolling the focus element to the top of the workspace scroll container.
async function shot(page,name,focus=null){mkdirSync(SHOTS,{recursive:true});if(focus)await focus.evaluate(el=>{const main=document.getElementById('main');main.scrollTop+=el.getBoundingClientRect().top-main.getBoundingClientRect().top-16;});await page.screenshot({path:`${SHOTS}/claude-01-${name}.png`});}

test('action preparation requires officer adoption before a separate action proposal',async({page})=>{
 await page.goto(`http://127.0.0.1:${port}/app/#/w6?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007&concern=CON-INS-0007&compose=action`);
 await expect(page.locator('#screen[data-screen=w6]')).toBeVisible();
 const request=page.locator('[data-form=action-ai-request]');await expect(request.locator('[name=evidenceVersionIds]:checked')).toHaveCount(0);await expect(request.locator('.selection-count')).toHaveText('0 selected');await request.locator('[name=sectionId]').selectOption({index:1});await request.locator('[name=evidenceVersionIds]').first().check();await request.locator('[name=instructions]').fill('Prepare an evidence-linked action proposal for officer review.');expect(await request.evaluate(f=>f.checkValidity())).toBeTruthy();const saved=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST');await prepare(request).click();const result=await saved;expect(result.status(),await result.text()).toBe(200);
 await expect(page).toHaveURL(/actionAssistantRun=ACTRUN/);await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');const edit=page.locator('[data-form=action-ai-edit]');await expect(edit).toBeVisible({timeout:20000});await expect(page.locator('.action-assistant-comparison')).toContainText('Approved basis');await expect(page.locator('.assistant-checks')).toContainText('Missing or conflicting evidence');await expect(page.locator('#screen')).toContainText('Automated test provider');
 await edit.locator('textarea').fill('Request updated documentation and independently verify the institution’s completion claim against the selected evidence.');await expect(page.locator('[data-form=action-ai-accept] button')).toBeDisabled();const edited=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().postDataJSON()?.command==='actionAssistant.edit');await edit.getByRole('button').click();expect((await edited).status()).toBe(200);await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
 await expect(edit.locator('textarea')).toHaveValue(/Request updated documentation/);
 const accept=page.locator('[data-form=action-ai-accept]');await accept.locator('input').check();await accept.getByRole('button').click();await page.getByRole('button',{name:'Copy reviewed wording to action form'}).click();
 const form=page.locator('[data-form=action-propose]');await expect(form.locator('[name=terms]')).toHaveValue(/Request updated documentation/);await expect(form.locator('[name=assistantDecisionId]')).toHaveValue(/ACTDEC/);
 await expect(form.locator('[name=deadline]')).toHaveValue('');await expect(form.locator('[name=commitments]')).toHaveValue('');await page.reload();await expect(page.locator('#screen[data-screen=w6]')).toBeVisible();await expect(form.locator('[name=terms]')).toHaveValue(/Request updated documentation/);await expect(form.locator('[name=assistantDecisionId]')).toHaveValue(/ACTDEC/);
 const brief=await page.request.get(`http://127.0.0.1:${port}/api/export?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007&format=brief`);expect(brief.status()).toBe(200);expect(brief.headers()['content-type']).toContain('text/html');expect(brief.headers()['content-disposition']).toContain('synthetic-case-brief.html');const html=await brief.text();expect(html).toContain('Request updated documentation');expect(html).toContain('Exact proposal citation destinations');
 // Copying a reviewed draft cannot issue or authorize an action.
 const r=await page.request.get(`http://127.0.0.1:${port}/api/workspace?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007`);const d=await r.json();const runs=d.actionAssistant.runs;expect(runs.at(-1).status).toBe('accepted');expect((d.resources.Action||[]).filter(a=>a.preparation?.runId===runs.at(-1).id)).toEqual([]);
});

test('officer can reject wording and an unavailable run never becomes another proposal',async({page})=>{
 await page.goto(`http://127.0.0.1:${port}/app/#/w6?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007&concern=CON-INS-0007&compose=action`);
 await expect(page.locator('#screen[data-screen=w6]')).toBeVisible();const request=page.locator('[data-form=action-ai-request]');await request.evaluate(f=>{for(let p=f.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;});await request.locator('[name=sectionId]').selectOption({index:1});await request.locator('[name=evidenceVersionIds]').first().check();await request.locator('[name=instructions]').fill('Prepare a distinct proposal to inspect and reject.');await prepare(request).click();await expect(page).toHaveURL(/actionAssistantRun=ACTRUN/);await expect(page.locator('[data-form=action-ai-edit]')).toBeVisible({timeout:20000});const reject=page.locator('[data-form=action-ai-reject]');await reject.evaluate(f=>f.parentElement.open=true);await reject.locator('[name=reason]').fill('The wording does not specify the evidence still needed for a supervisory request.');const response=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().postDataJSON()?.command==='actionAssistant.reject');await reject.getByRole('button').click();expect((await response).status()).toBe(200);await expect(page.getByRole('heading',{name:'Rejected · history preserved'})).toBeVisible();await page.reload();await expect(page.getByRole('heading',{name:'Rejected · history preserved'})).toBeVisible();await expect(page.locator('#screen')).toContainText('Officer rejection reason: The wording does not specify the evidence still needed');
 await page.goto(`http://127.0.0.1:${port}/app/#/w6?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007&compose=action&actionAssistantRun=NOT-THIS-CASE`);await expect(page.locator('#screen')).toContainText('Selected preparation is unavailable in this case');await expect(page.locator('[data-use-action-wording]')).toHaveCount(0);
});

test('officer inspects exact scoped sources first and invalid selections get form feedback without any command',async({page})=>{
 await page.setViewportSize({width:1366,height:1000});
 await page.goto(url());await openForm(page);
 // Synthetic sources through the existing import/correction commands: one other-period document that must stay out of scope,
 // one document corrected to a second version, and twelve more so the twelve-source limit can be crossed.
 const tag=randomUUID().slice(0,6);
 const item=(n,period='2026Q3')=>({documentId:`EVDOC-C01-${tag}-${n}`,title:`Claude-01 ${period==='2026Q3'?'scoped':'other-period'} source ${tag}-${n}`,sourceOwner:'Synthetic reporting team',period,receivedDate:'2026-10-20',version:'1',content:`SYNTHETIC EVIDENCE — Claude-01 source ${tag}-${n}\nInstitution: Sample Thrift Bank 07\nCredit file review: sampled files require updated collateral documentation.\nSupervisory judgment remains with the officer.`,qualityStatus:'verified'});
 const batch=await command(page,'evidence.import','IMPORT-'+randomUUID(),{items:[item('q2','2026Q2'),item('pair'),...Array.from({length:12},(_,i)=>item('bulk'+(i+1)))]});
 const otherPeriod=batch.versionIds[0],earlier=batch.versionIds[1];
 let d=await workspace(page);const pairDoc=d.resources.EvidenceDocument.find(doc=>doc.id===`EVDOC-C01-${tag}-pair`);
 const corrected=await command(page,'evidence.correct',pairDoc.id,{version:'2',content:`SYNTHETIC EVIDENCE — Claude-01 corrected source ${tag}\nInstitution: Sample Thrift Bank 07\nCredit file review: the corrected sample shows updated collateral documentation.\nSupervisory judgment remains with the officer.`,reason:'Synthetic correction for the Claude-01 browser test.'},pairDoc.revision);
 const current=corrected.version.id;d=await workspace(page);const runsBefore=d.actionAssistant.runs.length;
 expect(d.resources.EvidenceVersion.some(v=>v.id===otherPeriod&&v.period==='2026Q2')).toBeTruthy();
 await page.goto(url());const request=await openForm(page);const panel=page.locator('section.panel').filter({has:request});
 // 1. Scope and context: only this institution and period, nothing preselected, current versus earlier visible.
 await expect(request.locator('[data-evidence-scope]')).toContainText('Sample Thrift Bank 07 · Q3 2026');
 await expect(request.locator(`input[value="${otherPeriod}"]`)).toHaveCount(0);
 await expect(request.locator('[name=evidenceVersionIds]:checked')).toHaveCount(0);await expect(request.locator('.selection-count')).toHaveText('0 selected');
 await expect(row(request,current)).toContainText('Synthetic reporting team · Q3 2026 · Version 2 · Current');
 await expect(row(request,earlier)).toContainText('Version 1 · Earlier version');
 await shot(page,'sources-1366',panel);
 // 2. Keyboard preview of the exact version makes no command and no run.
 const sent=sentCommands(page);
 await request.locator(`input[value="${current}"]`).focus();await page.keyboard.press('Tab');
 const preview=row(request,current).getByRole('button',{name:/^Preview/});await expect(preview).toBeFocused();await expectUnclippedFocus(preview);
 await page.keyboard.press('Enter');
 await expect(page.locator('#evidence-host')).toHaveAttribute('data-mode','drawer');
 await expect(page.locator('#evidence-content')).toContainText(`Claude-01 corrected source ${tag}`);
 await expect(page.getByRole('button',{name:'Close evidence viewer',exact:true})).toBeFocused();
 await shot(page,'preview-1366');
 await page.keyboard.press('Escape');await expect(page.locator('#evidence-host .evidence-viewer')).toHaveCount(0);await expect(preview).toBeFocused();
 await row(request,earlier).getByRole('button',{name:/^Preview/}).click();
 await expect(page.locator('#evidence-content')).toContainText(`Claude-01 source ${tag}-pair`);await expect(page.locator('#evidence-content')).not.toContainText('corrected source');
 await page.getByRole('button',{name:'Close evidence viewer',exact:true}).click();
 expect(sent).toEqual([]);expect((await workspace(page)).actionAssistant.runs.length).toBe(runsBefore);
 await expect(request.locator('[name=evidenceVersionIds]:checked')).toHaveCount(0);
 // 3. Search and count keep the selected immutable IDs.
 const search=request.locator('[data-evidence-search]'),count=request.locator('.selection-count');
 await request.locator(`input[value="${current}"]`).check();await expect(count).toHaveText('1 selected');
 await search.fill('no such synthetic document');await expect(request.locator('.evidence-choice:visible')).toHaveCount(0);await expect(request.locator('.choice-no-results')).toBeVisible();await expect(count).toHaveText('1 selected');
 await search.fill('earlier');await expect(row(request,earlier)).toBeVisible();await expect(row(request,current)).toBeHidden();await expect(request.locator(`input[value="${current}"]`)).toBeChecked();await expect(count).toHaveText('1 selected');
 await search.fill('');await expect(row(request,current)).toBeVisible();
 // 4a. Zero sources: feedback, focus on the evidence controls, text kept, no command.
 const instructions='Prepare an evidence-linked action proposal from the inspected sources.';
 await request.locator(`input[value="${current}"]`).uncheck();await request.locator('[name=sectionId]').selectOption({index:1});await request.locator('[name=instructions]').fill(instructions);
 await prepare(request).click();
 const feedback=request.locator('[data-evidence-feedback]');await expect(feedback).toHaveAttribute('role','alert');await expect(feedback).toContainText('Select at least one exact evidence version');
 await expect(search).toBeFocused();await expect(request.locator('[data-evidence-choice]')).toHaveAttribute('aria-invalid','true');
 await expect(request.locator('[name=instructions]')).toHaveValue(instructions);expect(sent).toEqual([]);
 await shot(page,'feedback-none-1366',panel);
 // 4b. Thirteen sources: feedback names the count, every selection and the text stay, no command; clearing one selection clears the feedback.
 const boxes=request.locator('[name=evidenceVersionIds]');expect(await boxes.count()).toBeGreaterThanOrEqual(13);
 for(let i=0;i<13;i++)await boxes.nth(i).check();
 await expect(count).toHaveText('13 selected');await expect(feedback).toHaveCount(0);
 await prepare(request).click();
 await expect(feedback).toContainText('at most twelve exact evidence versions; 13 are selected. Clear 1 selection');
 await expect(request.locator('[name=evidenceVersionIds]:checked')).toHaveCount(13);await expect(request.locator('[name=instructions]')).toHaveValue(instructions);expect(sent).toEqual([]);
 await shot(page,'feedback-limit-1366',panel);
 await boxes.nth(12).uncheck();await expect(feedback).toHaveCount(0);await expect(request.locator('[data-evidence-choice]')).not.toHaveAttribute('aria-invalid','true');
 for(let i=0;i<12;i++)await boxes.nth(i).uncheck();await expect(count).toHaveText('0 selected');
 // 4c. Thirteen observations with one valid source: feedback names the observation count and clears when one is removed; no command.
 await request.locator(`input[value="${current}"]`).check();await request.getByText('Include exact analytical observations',{exact:true}).click();
 const observations=request.locator('[name=observationIds]');expect(await observations.count()).toBeGreaterThanOrEqual(13);
 for(let i=0;i<13;i++)await observations.nth(i).check();
 await prepare(request).click();await expect(feedback).toContainText('at most twelve analytical observations; 13 are selected');expect(sent).toEqual([]);
 await observations.nth(12).uncheck();await expect(feedback).toHaveCount(0);
 for(let i=0;i<12;i++)await observations.nth(i).uncheck();await request.locator(`input[value="${current}"]`).uncheck();
 // 4d. A valid selection sends exactly the chosen immutable IDs.
 const bulk=batch.versionIds[2];await request.locator(`input[value="${current}"]`).check();await request.locator(`input[value="${bulk}"]`).check();
 const expected=await request.locator('[name=evidenceVersionIds]:checked').evaluateAll(els=>els.map(e=>e.value));expect([...expected].sort()).toEqual([current,bulk].sort());
 const saved=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST');await prepare(request).click();const result=await saved;expect(result.status(),await result.text()).toBe(200);
 expect(sent).toHaveLength(1);expect(sent[0].command).toBe('actionAssistant.request');expect(sent[0].payload.evidenceVersionIds).toEqual(expected);expect(sent[0].payload.instructions).toBe(instructions);
 await expect(page).toHaveURL(/actionAssistantRun=ACTRUN/);await expect(page.locator('[data-form=action-ai-edit]')).toBeVisible({timeout:20000});
 const after=await workspace(page),run=after.actionAssistant.runs.at(-1),manifest=after.resources.AssistantManifest.find(m=>m.id===run.manifestId);
 expect(run.status).toBe('ready');expect(manifest.evidence.map(e=>e.id)).toEqual(expected);
 await shot(page,'ready-1366',page.getByRole('heading',{name:'Ready for officer review'}));
});

test('narrow 683px layout keeps exact-source selection and keyboard preview usable as a modal',async({page})=>{
 await page.setViewportSize({width:683,height:1100});
 await page.goto(url());const request=await openForm(page);const sent=sentCommands(page);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy();
 const box=await request.boundingBox();expect(box.x).toBeGreaterThanOrEqual(0);expect(box.x+box.width).toBeLessThanOrEqual(683);
 const first=request.locator('[name=evidenceVersionIds]').first();await first.scrollIntoViewIfNeeded();await first.focus();await page.keyboard.press('Tab');
 const preview=request.locator('.evidence-choice').first().getByRole('button',{name:/^Preview/});await expect(preview).toBeFocused();await expectUnclippedFocus(preview);
 await shot(page,'sources-683');
 await page.keyboard.press('Enter');
 await expect(page.locator('#evidence-host')).toHaveAttribute('data-mode','modal');await expect(page.locator('#evidence-host dialog[open]')).toBeVisible();
 await expect(page.getByRole('button',{name:'Close evidence viewer',exact:true})).toBeFocused();
 await expect(page.locator('#evidence-content .document-line').first()).toBeVisible();
 for(let i=0;i<6;i++){await page.keyboard.press('Tab');expect(await page.evaluate(()=>!!document.activeElement?.closest('#evidence-host'))).toBeTruthy();}
 await shot(page,'preview-683');
 await page.keyboard.press('Escape');await expect(page.locator('#evidence-host .evidence-viewer')).toHaveCount(0);await expect(preview).toBeFocused();
 await expect(request.locator('[name=evidenceVersionIds]:checked')).toHaveCount(0);expect(sent).toEqual([]);
});

test('a visible provider failure leaves no usable wording and the manual action draft untouched',async({page})=>{
 await page.goto(url());const request=await openForm(page);const panel=page.locator('section.panel').filter({has:request});
 await request.locator('[name=sectionId]').selectOption({index:1});await request.locator('[name=evidenceVersionIds]').first().check();await request.locator('[name=instructions]').fill('TEST_PROVIDER_FAILURE — inspect how a failed preparation is shown.');
 const saved=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST');await prepare(request).click();expect((await saved).status()).toBe(200);
 await expect(page).toHaveURL(/actionAssistantRun=ACTRUN/);await expect(page.getByRole('heading',{name:'Preparation failed'})).toBeVisible({timeout:20000});
 await expect(page.locator('#screen')).toContainText('Inspect the current sources and approved basis, then prepare a fresh proposal.');
 await expect(page.locator('[data-form=action-ai-edit]')).toHaveCount(0);await expect(page.locator('[data-form=action-ai-accept]')).toHaveCount(0);await expect(page.locator('[data-use-action-wording]')).toHaveCount(0);
 const d=await workspace(page),run=d.actionAssistant.runs.at(-1);expect(run.status).toBe('failed');expect(run.currentProposalVersionId).toBeNull();
 const form=page.locator('[data-form=action-propose]');await expect(form.locator('[name=terms]')).toHaveValue('');await form.locator('[name=terms]').fill('Manual officer draft typed without assistance.');await expect(form.locator('[name=terms]')).toHaveValue('Manual officer draft typed without assistance.');await expect(form.getByRole('button',{name:'Propose action',exact:true})).toBeEnabled();
 await shot(page,'provider-failure-1366',panel);
});
