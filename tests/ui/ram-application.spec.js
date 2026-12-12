import {test,expect} from '@playwright/test';
import {execFileSync} from 'node:child_process';
import {mkdirSync} from 'node:fs';

const institution='INS-0007',assessment='ASM-UI-ram-application',concern='CON-UI-ram-application';
const query=new URLSearchParams({institution,period:'2026Q3',assessment,concern});
async function workspace(page){const r=await page.request.get('/api/workspace?'+query);expect(r.ok()).toBeTruthy();return r.json();}
async function identity(page,id){await page.locator('#open-demo-settings').click();await page.locator('#identity').selectOption(id);await expect(page.locator('.demo-settings-dialog')).toHaveCount(0);await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');}
async function save(page,form,name,confirm){const response=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST');await form.getByRole('button',{name,exact:true}).click();if(confirm)await page.getByRole('dialog').getByRole('button',{name:confirm,exact:true}).click();const result=await response;expect(result.status(),await result.text()).toBe(200);await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');}

test('approval preserves RAM until exact application, with persistent receipt and readable export',async({page})=>{
 test.setTimeout(60000);
 execFileSync('python3',['-c',`import copy\nfrom app.backend.core import Store\ns=Store('.local/ui-test.sqlite3')\nwith s.transaction():\n base=s.get('AssessmentVersion','ASV-INS-0007-baseline')\n s.create('Concern','${concern}','INS-0007',{'title':'Controlled RAM application browser case','status':'investigating','ownerId':'officer'})\n s.create('AssessmentVersion','ASV-UI-ram-baseline','INS-0007',{**base,'assessmentId':'${assessment}','concernId':'${concern}'},immutable=True)\n sections=copy.deepcopy(base['sections'])\n for section in sections:\n  section.update(state='carried_forward_pending',carryOrigin={'kind':'approved_assessment','versionId':'ASV-UI-ram-baseline'},baselineSectionId=section['id'])\n s.create('AssessmentDraft','DRF-UI-ram','INS-0007',{'assessmentId':'${assessment}','concernId':'${concern}','period':'2026Q3','baselineVersionId':'ASV-UI-ram-baseline','sections':sections,'status':'editable','createdBy':'officer'})\n s.create('Assessment','${assessment}','INS-0007',{'concernId':'${concern}','period':'2026Q3','approvedVersionId':'ASV-UI-ram-baseline','currentDraftId':'DRF-UI-ram','activeReviewId':None})\ns.close()`]);
 await page.goto('/app/#/w2?'+query);await expect(page.locator('.assessment-workbench')).toBeVisible();
 let d=await workspace(page),a=d.resources.Assessment[0],draft=d.resources.AssessmentDraft.find(r=>r.id===a.currentDraftId);
 // Use the actual command boundary to review the complete paper; the browser
 // exercises exact submission, independent approval, and separate application.
 const command=async(name,payload,actorRevision)=>{const response=await page.request.post('/api/command',{headers:{'If-Match':`"${actorRevision}"`,'Idempotency-Key':crypto.randomUUID()},data:{command:name,resourceId:assessment,institutionId:institution,payload}});expect(response.status(),await response.text()).toBe(200);return response.json();};
 const sections=draft.sections.map((s,i)=>({...s,state:i?'carried_forward_reviewed':'updated',rationale:i?s.rationale:'Browser-reviewed revised RAM judgment.',...(i?{}:{inherentRisk:s.inherentRisk==='high'?'low':'high',judgmentReason:'Browser-reviewed examiner judgment retained against the calculated net risk.'})}));
 a=await command('assessment.save',{sections},a.revision);
 await page.reload();await expect(page.getByRole('button',{name:'Submit for review',exact:true})).toBeEnabled();
 await save(page,page.locator('form[data-form="assessment-submit"]'),'Submit for review','Submit for review');
 await identity(page,'reviewer');d=await workspace(page);a=d.resources.Assessment[0];
 await page.goto('/app/#/w5?'+query+'&review='+a.activeReviewId);const review=page.locator('form[data-form="assessment-review"]');await expect(review).toBeVisible();await review.locator('[name=reason]').fill('Approve only this exact submitted assessment.');
 await save(page,review,'Approve assessment','Approve assessment');
 const panel=page.locator('[data-ram-application]');await expect(panel).toContainText('Approved assessment awaiting RAM application');
 d=await workspace(page);a=d.resources.Assessment[0];expect(a.appliedRAMVersionId).toBe('ASV-UI-ram-baseline');expect(a.approvedVersionId).not.toBe(a.appliedRAMVersionId);expect(d.resources.RAMApplication||[]).toHaveLength(0);
 const pendingBrief=await page.request.get('/api/export?'+query+'&format=brief');expect(await pendingBrief.text()).toContain('Approved assessment awaiting RAM application');
 await panel.getByText('Compare approved changes with applied RAM · 1 section',{exact:true}).click();await expect(panel).toContainText('Inherent risk:');
 const citation=panel.locator('button[data-evidence][data-locator]').first();await expect(citation).toBeVisible();const locator=JSON.parse(await citation.getAttribute('data-locator'));await citation.click();await expect(page.getByRole('region',{name:'Document content'})).toBeVisible();await page.getByRole('button',{name:'Close evidence viewer'}).click();expect(locator.startLine).toBeGreaterThan(0);
 mkdirSync('docs/screenshots/delivery-2026-12-15',{recursive:true});await panel.scrollIntoViewIfNeeded();await page.screenshot({path:'docs/screenshots/delivery-2026-12-15/codex-01-pending.png'});
 // An officer cannot bypass the role boundary even using the exact approved ID.
 await identity(page,'officer');await expect(page.locator('form[data-form="ram-apply"]')).toHaveCount(0);d=await workspace(page);a=d.resources.Assessment[0];const version=d.resources.AssessmentVersion.find(v=>v.id===a.approvedVersionId);
 const denied=await page.request.post('/api/command',{headers:{'If-Match':`"${a.revision}"`,'Idempotency-Key':crypto.randomUUID()},data:{command:'assessment.applyRAM',resourceId:assessment,institutionId:institution,payload:{versionId:version.id,contentHash:version.contentHash,reason:'An officer cannot apply RAM.'}}});expect(denied.status()).toBe(403);
 await identity(page,'reviewer');const form=page.locator('form[data-form="ram-apply"]');await form.getByRole('checkbox').check();await form.locator('[name=reason]').fill('Compared the exact approved version and evidence before RAM application.');await form.getByRole('button',{name:'Apply approved version to RAM'}).focus();await page.keyboard.press('Enter');
 const dialog=page.getByRole('dialog');await expect(dialog).toContainText(version.id);await expect(dialog).toContainText(version.contentHash);const response=page.waitForResponse(r=>r.url().endsWith('/api/command'));await dialog.getByRole('button',{name:'Apply to RAM',exact:true}).click();expect((await response).status()).toBe(200);await expect(panel).toContainText('The applied RAM matches the approved assessment');
 await page.reload();await expect(panel).toContainText('RAM application history');d=await workspace(page);a=d.resources.Assessment[0];expect(a.appliedRAMVersionId).toBe(a.approvedVersionId);expect(d.resources.RAMApplication).toHaveLength(1);
 const receipt=d.resources.RAMApplication[0];expect(receipt.appliedBy).toBe('reviewer');expect(receipt.sectionChanges[0].after.rationale).toBe('Browser-reviewed revised RAM judgment.');
 await panel.getByText('RAM application history · 1 receipt',{exact:true}).click();await panel.scrollIntoViewIfNeeded();await page.screenshot({path:'docs/screenshots/delivery-2026-12-15/codex-01-applied.png'});
 const brief=await page.request.get('/api/export?'+query+'&view=ram&format=brief');expect(brief.headers()['content-type']).toContain('text/html');const html=await brief.text();expect(html).toContain('The selected record is the applied RAM');expect(html).toContain(receipt.id);expect(html).toContain('Browser-reviewed revised RAM judgment.');
 await page.goto('/app/#/w2?'+query+'&view=ram');await expect(page.locator('[data-applied-ram-view]')).toBeVisible();await expect(page.locator('form[data-form="assessment-section"]')).toHaveCount(0);
 await page.setViewportSize({width:683,height:768});await panel.getByText('RAM application history · 1 receipt',{exact:true}).click();await expect(panel).toContainText('Previous judgment');await panel.scrollIntoViewIfNeeded();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy();await page.screenshot({path:'docs/screenshots/delivery-2026-12-15/codex-01-narrow.png'});
 // An applicability-only successor must be visible before application and in
 // its immutable receipt, even with identical rationale, ratings and sources.
 await page.setViewportSize({width:1366,height:768});await identity(page,'officer');
 d=await workspace(page);a=d.resources.Assessment[0];a=await command('assessment.start',{},a.revision);d=await workspace(page);draft=d.resources.AssessmentDraft.find(r=>r.id===a.currentDraftId);
 const target=version.sections[0].id;
 const successor=draft.sections.map(s=>({...s,state:s.id===target?'not_applicable':'carried_forward_reviewed'}));
 a=await command('assessment.save',{sections:successor},a.revision);a=await command('assessment.submit',{},a.revision);
 await identity(page,'reviewer');await page.goto('/app/#/w5?'+query+'&review='+a.activeReviewId);
 const nextReview=page.locator('form[data-form="assessment-review"]');await nextReview.locator('[name=reason]').fill('Reviewed the applicability-only change with identical evidence and judgment.');await save(page,nextReview,'Approve assessment','Approve assessment');
 await panel.getByText('Compare approved changes with applied RAM · 1 section',{exact:true}).click();
 await expect(panel).toContainText('Section state: Updated');await expect(panel).toContainText('Section state: Not applicable');
 d=await workspace(page);expect(d.ramApplication.sectionChanges).toHaveLength(1);expect(d.ramApplication.sectionChanges[0].before.rationale).toBe(d.ramApplication.sectionChanges[0].after.rationale);
 mkdirSync('.local/delivery-2026-12-15/review-followup',{recursive:true});await panel.scrollIntoViewIfNeeded();await page.screenshot({path:'.local/delivery-2026-12-15/review-followup/state-change-pending.png'});
 const nextApply=page.locator('form[data-form="ram-apply"]');await nextApply.getByRole('checkbox').check();await nextApply.locator('[name=reason]').fill('Apply the exact approved applicability change.');await save(page,nextApply,'Apply approved version to RAM','Apply to RAM');
 await page.reload();await expect(panel).toContainText('RAM application history · 2 receipts');await panel.getByText('RAM application history · 2 receipts',{exact:true}).click();
 d=await workspace(page);a=d.resources.Assessment[0];const latest=d.resources.RAMApplication.find(r=>r.id===a.lastRAMApplicationId);expect(latest.sectionChanges).toHaveLength(1);expect(latest.sectionChanges[0].before.state).toBe('updated');expect(latest.sectionChanges[0].after.state).toBe('not_applicable');
 const latestHistory=panel.locator('article').last();await expect(latestHistory).toContainText('Section state: Not applicable');await page.setViewportSize({width:683,height:768});await latestHistory.scrollIntoViewIfNeeded();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy();await page.screenshot({path:'.local/delivery-2026-12-15/review-followup/state-change-applied-683.png'});
 const stateBrief=await page.request.get('/api/export?'+query+'&view=ram&format=brief');expect(await stateBrief.text()).toContain('not_applicable');
});
