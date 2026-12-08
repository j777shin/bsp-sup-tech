import {test,expect} from '@playwright/test';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {mkdirSync,openSync,closeSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {randomUUID} from 'node:crypto';
import {createServer} from 'node:net';

const port=Number(process.env.BSP_OVERNIGHT_UI_PORT||8813),base=`http://127.0.0.1:${port}`;
const directory='.local/overnight-artifacts',database=`.local/overnight-ui-${randomUUID()}.sqlite3`;
let server;
test.use({baseURL:base});
async function start(){
 const socket=createServer();await new Promise((ok,fail)=>{socket.once('error',fail);socket.listen(port,'127.0.0.1',ok);});await new Promise(ok=>socket.close(ok));
 const fd=openSync(`${directory}/server.log`,'a');
 server=spawn('python3',['app/serve.py',String(port),'--demo','--assistant-mode','demo','--database',database,'--session-cookie-name','bsp_overnight_ui'],{stdio:['ignore',fd,fd]});closeSync(fd);
 const deadline=Date.now()+15000;
 while(Date.now()<deadline){if(server.exitCode!==null)throw new Error('Overnight server exited: '+readFileSync(`${directory}/server.log`,'utf8').slice(-1800));try{const r=await fetch(base+'/api/health');if(r.ok)return;}catch{}await new Promise(ok=>setTimeout(ok,100));}
 throw new Error('Overnight server did not start.');
}
async function stop(){if(server&&server.exitCode===null){const done=once(server,'exit');server.kill('SIGTERM');await done;}}
test.beforeAll(async()=>{mkdirSync(directory,{recursive:true});await start();});
test.afterAll(stop);
const context={institution:'INS-0001',period:'2026Q3',assessment:'ASM-INS-0001',concern:'CON-INS-0001'};
async function open(page,screen,extra={}){await page.goto('/app/#/'+screen+'?'+new URLSearchParams({...context,...extra}));await expect(page.locator(`#screen[data-screen="${screen}"]`)).toBeVisible();await expect(page.locator('#main')).not.toHaveAttribute('aria-busy','true');}
async function identity(page,id){await page.locator('#open-demo-settings').click();await page.locator('#identity').selectOption(id);await expect(page.locator('.demo-settings-dialog')).toHaveCount(0);await expect(page.locator('#main')).not.toHaveAttribute('aria-busy','true');}
async function workspace(page){const r=await page.request.get('/api/workspace?'+new URLSearchParams(context));expect(r.status()).toBe(200);return r.json();}
async function save(page,form,name,command,confirm){const pending=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'&&r.request().postDataJSON().command===command);await form.getByRole('button',{name,exact:true}).click();if(confirm)await page.getByRole('dialog').getByRole('button',{name:confirm,exact:true}).click();const r=await pending;expect(r.status(),await r.text()).toBe(200);await expect(page.locator('#main')).not.toHaveAttribute('aria-busy','true');const result=await r.json();if(command==='capability.run'){await expect(page.locator('#screen')).toContainText('Run '+result.id);await expect(page.locator('#main')).not.toHaveAttribute('aria-busy','true');}return result;}
async function reveal(form){await form.evaluate(f=>{for(let p=f.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;});}
async function carry(page){const form=page.locator('[data-form=assessment-carried]');if(await form.count()){await reveal(form);await form.getByRole('button',{name:'Select eligible sections',exact:true}).click();await save(page,form,'Review selected sections','assessment.reviewCarried','Confirm review');}}
async function shot(page,name,target){if(target)await target.scrollIntoViewIfNeeded();await page.screenshot({path:`${directory}/${name}.png`});}

test('branded DSIB analytical evidence reaches reviewed RAM and a saved communication with human follow-up',async({page,browser})=>{
 test.setTimeout(180000);
 await page.goto('/app/#/start');await expect(page.getByRole('heading',{name:'From evidence to a reviewed decision'})).toBeVisible();
 expect(await page.locator('.launch-hero img').evaluate(i=>i.complete&&i.naturalWidth===855)).toBeTruthy();await shot(page,'01-entry');
 await page.getByRole('button',{name:'Choose DSIB case officer'}).click();await page.locator('#identity').selectOption('dsib-officer');await expect(page.locator('.demo-settings-dialog')).toHaveCount(0);
 await page.getByRole('link',{name:'Open DSIB example',exact:true}).click();await expect(page.getByRole('heading',{name:'IDeA · analytical example'})).toBeVisible();
 let form=page.locator('[data-form=capability-inputs]');await save(page,form,'Save synthetic source','capability.saveInputs');
 let first=await save(page,page.locator('[data-form=capability-run]'),'Run illustrative analysis','capability.run');await expect(page).toHaveURL(new RegExp(first.id));expect(first.calculation.changePP).toBe('0.7');
 form=page.locator('[data-form=capability-inputs]');await form.locator('[name=currentPercent]').fill('7.2');await save(page,form,'Save corrected source version','capability.saveInputs');await expect(page.locator('#screen')).toContainText('this output is stale');
 const changed=await save(page,page.locator('[data-form=capability-run]'),'Run illustrative analysis','capability.run');await expect(page).toHaveURL(new RegExp(changed.id));expect(changed.calculation.changePP).toBe('1.1');
 await page.locator(`button[data-evidence="${changed.outputEvidenceVersionId}"]`).click();await expect(page.getByRole('region',{name:'Document content'})).toContainText('7.2%');await page.getByRole('button',{name:'Close evidence viewer'}).click();await shot(page,'02-idea-result');
 // Distinct market-source example, with no claim to call BSP's PULSE model.
 await open(page,'capabilities',{capability:'pulse'});await save(page,page.locator('[data-form=capability-inputs]'),'Save synthetic source','capability.saveInputs');
 const pulse=await save(page,page.locator('[data-form=capability-run]'),'Run illustrative analysis','capability.run');await expect(page).toHaveURL(new RegExp(pulse.id));expect(pulse.inferenceMode).toBe('illustrative_algorithm');
 await open(page,'capabilities',{capability:'idea',capabilityRun:changed.id});await page.getByRole('link',{name:'Use exact output as assessment evidence'}).click();
 const pane=page.locator('#ram-assistant');await expect(pane).toBeVisible();const picker=pane.locator('[data-assistant-section-picker]');await picker.locator('[name=sectionId]').selectOption({index:1});await picker.getByRole('button',{name:'Open section',exact:true}).click();
 let request=pane.locator('[data-form=ram-assistant-request]');await expect(request.locator(`[name=evidenceVersionIds][value="${changed.outputEvidenceVersionId}"]`)).toBeChecked();
 await request.locator('[name=instructions]').fill('Explain the exact illustrative source change and gaps. Preserve human judgment.');
 await save(page,request,'Request proposed update','ramAssistant.request');await expect(pane.locator('.assistant-run-heading .status')).toHaveText('Ready for your review',{timeout:20000});
 let reject=pane.locator('[data-form=ram-assistant-reject]');await reveal(reject);await reject.locator('[name=reason]').fill('Revise the proposal to make the limits of this illustration explicit.');await save(page,reject,'Reject proposal','ramAssistant.reject','Reject proposal');
 await expect(pane).toContainText('Proposal rejected.');
 request=pane.locator('[data-form=ram-assistant-request]');await reveal(request);await request.locator(`[name=evidenceVersionIds][value="${changed.outputEvidenceVersionId}"]`).check();await save(page,request,'Request proposed update','ramAssistant.request');await expect(pane.locator('.assistant-run-heading .status')).toHaveText('Ready for your review',{timeout:20000});
 const edit=pane.locator('[data-form=ram-assistant-edit]'),wording=await edit.locator('[name=wording]').inputValue();await edit.locator('[name=wording]').fill(wording+' Officer reviewed the illustrative method; further verification is required.');await save(page,edit,'Save proposed wording','ramAssistant.edit');
 const accept=pane.locator('[data-form=ram-assistant-accept]');await accept.locator('[name=reviewed]').check();await save(page,accept,'Use in draft','ramAssistant.accept','Apply to working draft');
 let d=await workspace(page),a=d.resources.Assessment[0],draft=d.resources.AssessmentDraft.find(x=>x.id===a.currentDraftId),target=draft.sections.find(s=>s.evidenceVersionIds.includes(changed.outputEvidenceVersionId));expect(target).toBeTruthy();await page.reload();await expect(pane).toContainText('Applied to working draft');await shot(page,'03-saved-assessment',pane);
 await open(page,'w2',{section:target.id});await carry(page);await save(page,page.locator('[data-form=assessment-submit]'),'Submit for review','assessment.submit','Submit for review');
 await identity(page,'dsib-reviewer');d=await workspace(page);await open(page,'w5',{review:d.resources.Assessment[0].activeReviewId});form=page.locator('[data-form=assessment-review]');await form.locator('[name=reason]').fill('Clarify the limits of the synthetic analytical example.');await save(page,form,'Return for revision','assessment.review','Return for revision');
 await identity(page,'dsib-officer');await open(page,'w2',{section:target.id});await carry(page);form=page.locator('[data-form=assessment-section]');await form.locator('[name=state]').selectOption('updated');await form.locator('[name=rationale]').fill(target.rationale+' Revised after reviewer return: this is a prototype calculation, not BSP model inference.');await save(page,form,'Save section','assessment.save');await save(page,page.locator('[data-form=assessment-submit]'),'Submit for review','assessment.submit','Submit for review');
 await identity(page,'dsib-reviewer');d=await workspace(page);await open(page,'w5',{review:d.resources.Assessment[0].activeReviewId});form=page.locator('[data-form=assessment-review]');await form.locator('[name=reason]').fill('Exact revised submission and evidence inspected.');await save(page,form,'Approve assessment','assessment.review','Approve assessment');
 await expect(page.locator('[data-ram-application]')).toContainText('awaiting RAM application');form=page.locator('[data-form=ram-apply]');await form.getByRole('checkbox').check();await form.locator('[name=reason]').fill('Apply this exact reviewed synthetic assessment separately.');await save(page,form,'Apply approved version to RAM','assessment.applyRAM','Apply to RAM');await shot(page,'04-applied-ram',page.locator('[data-ram-application]'));
 await identity(page,'dsib-officer');await open(page,'w6',{compose:'action'});form=page.locator('[data-form=action-propose]');await form.locator('[name=concernId]').selectOption('CON-INS-0001');await form.locator('[name=findingVersionId]').selectOption('FNV-INS-0001-baseline');await form.locator('[name=terms]').fill('Reconcile the reported portfolio change and provide board review evidence.');await form.locator('[name=deadline]').fill('2026-12-21');await form.locator('[name=requiredItems]').fill('Portfolio reconciliation\nBoard review evidence');await form.locator('[name=commitments]').fill('Verify the remediation evidence');const action=await save(page,form,'Propose action','action.propose');await expect(page).toHaveURL(new RegExp(action.id));
 await identity(page,'dsib-reviewer');form=page.locator('[data-form=action-authorize]');await form.locator('[name=reason]').fill('Exact action terms independently reviewed.');await save(page,form,'Authorize action','action.authorize','Authorize action');
 await identity(page,'dsib-officer');form=page.locator('[data-form=action-issue]');await form.locator('[name=dispatchReference]').fill('SIM-OVERNIGHT-NO-SEND');await form.locator('[name=reason]').fill('Synthetic simulated dispatch only.');await save(page,form,'Record issuance','action.issue');
 form=page.locator('[data-form=action-response]');await reveal(form);await form.locator('[name=receivedItems]').first().check();await form.locator('textarea[name^="content-"]').first().fill('Fictional portfolio reconciliation received; board review remains missing.');await form.locator('[data-response-item]').first().locator('input[name^="evidence-"]').first().check();await form.locator('[name=reason]').fill('Partial fictional response, not verified remediation.');await save(page,form,'Record response','action.respond');
 const comparison=page.getByRole('heading',{name:'Communication and response comparison'}).locator('xpath=ancestor::section[1]');await expect(comparison).toContainText('Board review evidence');await expect(comparison).toContainText('Received, awaiting human acceptance');
 form=page.locator('[data-form=communication-prepare]');await form.getByRole('checkbox').check();const artifact=await save(page,form,'Save communication draft','communication.prepare');const download=page.waitForEvent('download');await page.getByRole('link',{name:'Download saved communication draft'}).click();const file=await download;await file.saveAs(resolve(directory,'communication.html'));
 const html=readFileSync(resolve(directory,'communication.html'),'utf8');expect(html).toContain(artifact.id);expect(html).toContain(action.termsHash);expect(html).toContain('2026-12-21');
 const opened=await page.context().newPage();await opened.goto('file://'+resolve(directory,'communication.html'));await expect(opened.getByRole('heading',{name:'Supervisory follow-up',exact:true})).toBeVisible();await expect(opened.locator('body')).toContainText(artifact.id);await expect(opened.locator('header img')).toBeVisible();await opened.screenshot({path:`${directory}/05-opened-communication.png`});await opened.close();
 const denied=await browser.newContext();await denied.request.get(base+'/api/session');expect((await denied.request.get(base+'/api/communications/'+artifact.id+'/download')).status()).toBe(403);await denied.close();
 await page.setViewportSize({width:683,height:900});await shot(page,'06-followup-683',comparison);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy();await page.setViewportSize({width:1366,height:768});
 // Correct the original source after approval: preserve RAM/history and flag
 // the derived result, while the already-saved communication remains immutable.
 d=await workspace(page);const approvedId=d.resources.Assessment[0].approvedVersionId,appliedId=d.ramApplication.appliedVersionId;
 await open(page,'capabilities',{capability:'idea',capabilityRun:changed.id});form=page.locator('[data-form=capability-inputs]');await form.locator('[name=currentPercent]').fill('7.5');await save(page,form,'Save corrected source version','capability.saveInputs');await expect(page.locator('#screen')).toContainText('this output is stale');await shot(page,'07-corrected-source');
 await stop();await start();await page.reload();await expect(page.locator('#screen')).toContainText('this output is stale');d=await workspace(page);expect(d.resources.Assessment[0].approvedVersionId).toBe(approvedId);expect(d.ramApplication.appliedVersionId).toBe(appliedId);expect(d.resources.CommunicationArtifact.some(r=>r.id===artifact.id)).toBeTruthy();expect((await page.request.get('/api/communications/'+artifact.id+'/download')).status()).toBe(200);
});
