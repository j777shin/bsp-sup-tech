import {test,expect} from '@playwright/test';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {mkdirSync,openSync,closeSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
const port=Number(process.env.BSP_READY_UI_PORT||8871),base=`http://127.0.0.1:${port}`,folder='.local/engineering-ready-ui';
let server;
test.use({baseURL:base});
test.beforeAll(async()=>{
 mkdirSync(folder,{recursive:true});const fd=openSync(`${folder}/server.log`,'a');
 server=spawn('python3',['app/serve.py',String(port),'--demo','--assistant-mode','demo','--database',`.local/engineering-ready-ui-${randomUUID()}.sqlite3`,'--session-cookie-name','bsp_engineering_ready'],{stdio:['ignore',fd,fd]});closeSync(fd);
 for(let i=0;i<100;i++){if(server.exitCode!==null)throw new Error('Review-readiness server exited.');try{if((await fetch(base+'/api/health')).ok)return;}catch{}await new Promise(ok=>setTimeout(ok,100));}throw new Error('Review-readiness server did not start.');
});
test.afterAll(async()=>{if(server&&server.exitCode===null){const done=once(server,'exit');server.kill('SIGTERM');await done;}});
async function idle(page){await expect(page.locator('#main')).not.toHaveAttribute('aria-busy','true');}
async function actor(page,id){
 const names={'nbfi-officer':'NBFI case officer','nbfi-reviewer':'NBFI case reviewer',officer:'Lara Santos','portfolio-viewer':'Portfolio analyst · read only'};
 await page.locator('#open-demo-settings').click();await page.locator('#identity').selectOption(id);await expect(page.locator('#identity-name')).toHaveText(names[id]);await idle(page);
}
async function open(page,screen='institution',iid='NBFI-0001',extra={}){
 await page.goto('/app/#/'+screen+'?'+new URLSearchParams({institution:iid,period:'2026Q3',bankWorkspace:'1',...extra}));await expect(page.locator('#screen')).toHaveAttribute('data-screen',screen);await idle(page);
}
async function data(page,iid='NBFI-0001',period='2026Q3'){
 const r=await page.request.get('/api/workspace?'+new URLSearchParams({institution:iid,period,hub:'1'}));expect(r.status()).toBe(200);return r.json();
}
async function save(page,form,button,command,confirm){
 const done=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().postDataJSON().command===command);
 await form.getByRole('button',{name:button,exact:true}).click();if(confirm)await page.getByRole('dialog').getByRole('button',{name:confirm,exact:true}).click();
 const response=await done;expect(response.status(),await response.text()).toBe(200);await idle(page);return response.json();
}
test('role and filters explain2of2; legitimate wider portfolio includes20banks and oneNBFI without changing bank analytics',async({page})=>{
 test.setTimeout(90000);await page.goto('/app/');await expect(page.locator('.roster-coverage')).toContainText('Lara Santos');await expect(page.locator('.roster-coverage')).toContainText('server-authorized scope: 2');await expect(page.locator('.institution-directory-table tbody tr')).toHaveCount(2);
 await page.getByRole('button',{name:'View role and scope / choose wider read-only portfolio'}).click();await expect(page.getByRole('dialog')).toContainText('INS-0007, INS-0011');await page.locator('#identity').selectOption('portfolio-viewer');await expect(page.locator('#identity-name')).toHaveText('Portfolio analyst · read only');await expect(page.locator('.institution-directory-table tbody tr')).toHaveCount(21);
 const f=page.locator('#directory-filter');await f.locator('[name=instClass]').selectOption('pawnshop_nbfi');await f.getByRole('button',{name:'Find institutions'}).click();await expect(page.locator('.institution-directory-table tbody tr')).toHaveCount(1);await expect(page.locator('.result-count')).toContainText('1 matching institutions · 21 authorized');await expect(page.locator('.record-title')).toHaveText('Sample Bayan Pawnshop');await page.getByRole('link',{name:'Clear directory filters'}).click();await expect(page.locator('.institution-directory-table tbody tr')).toHaveCount(21);
 await open(page,'institution');await expect(page.getByRole('heading',{name:'Sample Bayan Pawnshop',exact:true})).toBeVisible();await expect(page.locator('#screen')).toContainText('150.00 PHP million');await expect(page.locator('#screen')).toContainText('12.00 %');await expect(page.locator('#screen')).toContainText('No BSP service or official PSGC lookup');
 await page.locator('#institution').selectOption('INS-0007');await expect(page.getByRole('heading',{name:'Sample Thrift Bank 07',exact:true})).toBeVisible();let d=await data(page,'INS-0007');expect(d.nbfi).toBeNull();expect(d.institutionHub.financial.id).toBe('INS-0007');expect(d.resources.Assessment.every(a=>a.institutionId==='INS-0007')).toBe(true);
 await page.getByRole('navigation',{name:'Institution workspace'}).getByRole('link',{name:'Financial analysis',exact:true}).click();await expect(page.locator('#analytics-source')).toContainText('IV-0007-NPL_RATIO-2026Q3');
 await page.locator('#period').selectOption('2026Q2');await expect(page.locator('#analytics-source')).toContainText('IV-0007-NPL_RATIO-2026Q2');await open(page,'insights','INS-0011',{tool:'virtual-assistant',question:'credit'});d=await data(page,'INS-0011');expect(d.resources.EvidenceVersion.every(v=>v.institutionId==='INS-0011')).toBe(true);await expect(page.locator('.institution-tabs')).toContainText('Sample');
 await page.setViewportSize({width:683,height:900});const tabs=page.locator('.institution-tab-links');expect(await tabs.evaluate(e=>e.scrollWidth<=e.clientWidth+1)).toBe(true);expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBe(true);await page.screenshot({path:`${folder}/narrow-tabs.png`});
});
test('NBFI source and location analysis saves exact followup wording, survives refresh and receives separate review without bank authority',async({page})=>{
 test.setTimeout(90000);await page.goto('/app/');await actor(page,'nbfi-officer');await open(page);await expect(page.locator('#screen')).toContainText('Past-due advances / pledged advances');
 await page.getByRole('link',{name:'Find supporting source passages',exact:true}).click();await expect(page.locator('.retrieved-passage').first()).toContainText('30 days');await open(page);
 await page.locator('button[data-evidence]').first().click();await expect(page.getByRole('region',{name:'Document content'})).toContainText('pastDueAdvances');await page.getByRole('button',{name:'Close evidence viewer'}).click();
 const form=page.locator('[data-form=nbfi-followup]');const wording='Please reconcile past-due pledged advances of PHP15million and verify both candidate branch locations against an approved official reference. This wording is proposed for review; it is not an issued request.';await form.locator('[name=text]').fill(wording);const draft=await save(page,form,'Save NBFI follow-up for review','nbfi.saveFollowup');expect(draft.sources).toHaveLength(2);expect(draft.dispatchMode).toBe('not_sent');await page.reload();await expect(page.locator('[data-form=nbfi-followup] [name=text]')).toHaveValue(wording);
 await actor(page,'nbfi-reviewer');const review=page.locator(`[data-form=nbfi-review][data-draft="${draft.id}"]`);await review.locator('[name=reason]').fill('Exact source-linked wording inspected; no official finding, dispatch or RAM decision.');const decision=await save(page,review,'Review exact NBFI follow-up','nbfi.reviewFollowup','Record NBFI wording review');expect(decision.contentHash).toBe(draft.contentHash);expect(decision.noAuthorityTransition).toBe(true);
 let d=await data(page);for(const k of ['Action','Assessment','RAMApplication','Observation'])expect(d.resources[k]||[]).toHaveLength(0);
 await page.setViewportSize({width:1920,height:1080});await page.screenshot({path:`${folder}/nbfi-reviewed-1920.png`});await page.setViewportSize({width:683,height:900});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBe(true);await page.screenshot({path:`${folder}/nbfi-reviewed-683.png`});
 await open(page,'insights','NBFI-0001',{tool:'idea'});await expect(page.getByRole('heading',{name:'Not applicable to this NBFI example'})).toBeVisible();await open(page,'w2');await expect(page.locator('#screen')).toContainText('This bank-specific screen is not applicable here');
 await open(page,'institution','NBFI-0001',{period:'2024Q2'});await expect(page.locator('#screen')).toContainText('No NBFI return exists');await expect(page.locator('[data-form=nbfi-followup]')).toHaveCount(0);d=await data(page,'NBFI-0001','2024Q2');expect(d.nbfi.metrics).toEqual([]);
 await actor(page,'nbfi-officer');await open(page);d=await data(page);const prior=d.resources.EvidenceDocument.find(r=>r.id==='EVDOC-NBFI-2026Q2'),source=d.resources.EvidenceVersion.find(v=>v.id===prior.currentVersionId),report=JSON.parse(source.content);report.pastDueDefinition='More than90days past the redemption date, a different fictional definition.';
 const corrected=await page.request.post('/api/command',{headers:{'If-Match':'"'+prior.revision+'"','Idempotency-Key':randomUUID()},data:{command:'evidence.correct',resourceId:prior.id,institutionId:'NBFI-0001',payload:{version:'2',content:JSON.stringify(report),reason:'Reconcile a different prior-period definition.'}}});expect(corrected.status()).toBe(200);await page.reload();await expect(page.locator('#screen')).toContainText('Past-due definitions differ between quarters');await expect(page.locator('#screen')).toContainText('Previous definition: More than90days');await expect(page.locator('#screen')).toContainText('Source context changed');
});
test('available preparation actions execute and save human material; duplicate source choices have distinct version labels',async({page})=>{
 test.setTimeout(120000);await page.goto('/app/');await open(page,'institution-analytics','INS-0007');
 for(let i=0;i<2;i++)await save(page,page.locator('[data-form=analytics-capture]'),'Save analytical evidence','analytics.capture');
 for(const tool of ['brains','safr','crews']){
  await open(page,'insights','INS-0007',{tool});await expect(page.locator('.task-execution-note')).toContainText('deterministic');const f=page.locator('[data-form=task-note]');const sources=f.locator('.evidence-choice').filter({hasText:'Derived analytical evidence'});expect(await sources.count()).toBeGreaterThanOrEqual(2);const labels=await sources.locator('.evidence-choice-meta').allTextContents();expect(new Set(labels).size).toBe(labels.length);
  await f.locator('[name=text]').fill(`Human ${tool} preparation: inspect the exact source and resolve missing inputs before any judgment.`);await f.locator('[name=evidenceVersionIds]').first().check();const note=await save(page,f,'Save working material','task.saveNote');expect(note.tool).toBe(tool);expect(note.inferenceMode).toBe('human_authored');await expect(page.locator('.saved-task-note')).toContainText(`Human ${tool} preparation`);
 }
 await open(page,'operations','INS-0007',{question:'access'});await expect(page.getByRole('heading',{name:'Prepare an access or service support request'})).toBeVisible();await expect(page.locator('#screen')).toContainText('no FOSD knowledge base');
});
