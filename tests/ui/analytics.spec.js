import {test,expect} from '@playwright/test';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {mkdirSync,openSync,closeSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {randomUUID} from 'node:crypto';
import {createServer} from 'node:net';

const port=Number(process.env.BSP_ANALYTICS_UI_PORT||8858),base=`http://127.0.0.1:${port}`;
const directory='.local/analytics-ui',database=`.local/analytics-ui-${randomUUID()}.sqlite3`;
let server;
test.use({baseURL:base});
async function start(){
 const socket=createServer();await new Promise((ok,fail)=>{socket.once('error',fail);socket.listen(port,'127.0.0.1',ok);});await new Promise(ok=>socket.close(ok));
 const fd=openSync(`${directory}/server.log`,'a');
 server=spawn('python3',['app/serve.py',String(port),'--demo','--assistant-mode','demo','--database',database,'--session-cookie-name','bsp_analytics_ui'],{stdio:['ignore',fd,fd]});closeSync(fd);
 const deadline=Date.now()+15000;
 while(Date.now()<deadline){if(server.exitCode!==null)throw new Error('Analytics server exited: '+readFileSync(`${directory}/server.log`,'utf8').slice(-1800));try{if((await fetch(base+'/api/health')).ok)return;}catch{}await new Promise(ok=>setTimeout(ok,100));}
 throw new Error('Analytics server did not start.');
}
async function stop(){if(server&&server.exitCode===null){const done=once(server,'exit');server.kill('SIGTERM');await done;}}
test.beforeAll(async()=>{mkdirSync(directory,{recursive:true});await start();});
test.afterAll(stop);
async function idle(page){await expect(page.locator('#main')).not.toHaveAttribute('aria-busy','true');}
async function identity(page,id){await page.locator('#open-demo-settings').click();await page.locator('#identity').selectOption(id);await expect(page.locator('.demo-settings-dialog')).toHaveCount(0);await idle(page);}
const context={institution:'INS-0007',period:'2026Q3',assessment:'ASM-INS-0007',concern:'CON-INS-0007'};
async function open(page,screen,extra={}){await page.goto('/app/#/'+screen+'?'+new URLSearchParams({...context,...extra}));await expect(page.locator(`#screen[data-screen="${screen}"]`)).toBeVisible();await idle(page);}
async function data(page){const r=await page.request.get('/api/workspace?'+new URLSearchParams({...context,analytics:'1'}));expect(r.status()).toBe(200);return r.json();}
async function save(page,form,name,command,confirm){const pending=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'&&r.request().postDataJSON().command===command);await form.getByRole('button',{name,exact:true}).click();if(confirm)await page.getByRole('dialog').getByRole('button',{name:confirm,exact:true}).click();const r=await pending;expect(r.status(),await r.text()).toBe(200);await idle(page);return r.json();}
async function apply(page){const done=page.waitForResponse(r=>r.url().includes('/api/workspace?'));await page.locator('#analytics-filters').getByRole('button',{name:'Apply filters'}).click();await done;await idle(page);}
async function reveal(form){await form.evaluate(f=>{for(let p=f.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true;});}
async function shot(page,name){await page.screenshot({path:`${directory}/${name}.png`,fullPage:true});}

test('portfolio filters share computed context, export real rows and drill through historical values to evidence',async({page})=>{
 test.setTimeout(90000);
 await page.goto('/app/#/analytics');await expect(page.getByRole('heading',{name:'Where does the portfolio need attention?'})).toBeVisible();
 await identity(page,'portfolio-viewer');await expect(page.locator('.analytics-scope')).toContainText('20 matching banks · 20 authorized banks');
 const filters=()=>page.locator('#analytics-filters');
 await filters().locator('[name=period]').selectOption('2026Q2');await apply(page);
 await expect(filters().locator('[name=period]')).toHaveValue('2026Q2');
 const before=await page.locator('.analytics-kpis').innerText();
 await filters().locator('[name=analyticsType]').selectOption('thrift_bank');await apply(page);
 await expect(page.locator('#analytics-priority-table tbody tr')).toHaveCount(5);await expect(page.locator('.analytics-scope')).toContainText('5 matching banks · 20 authorized banks');expect(await page.locator('.analytics-kpis').innerText()).not.toBe(before);
 await filters().locator('[name=analyticsInstitution]').selectOption('INS-0007');await apply(page);
 await expect(page.locator('#analytics-priority-table tbody tr')).toHaveCount(1);await expect(page.locator('.analytics-scope')).toContainText('1 matching banks · 20 authorized banks');await expect(page.locator('.analytics-kpis')).toContainText('6.1%');
 await filters().locator('[name=metric]').selectOption('CAR');await apply(page);
 await expect(page.getByRole('heading',{name:'Capital adequacy ratio · portfolio trend'})).toBeVisible();
 const dl=page.waitForEvent('download');await page.getByRole('link',{name:'Export filtered table',exact:true}).click();const file=await dl;await file.saveAs(resolve(directory,'filtered.csv'));
 const csv=readFileSync(resolve(directory,'filtered.csv'),'utf8');expect(csv).toContain('2026Q2');expect(csv).toContain('INS-0007');expect(csv).not.toContain('INS-0008');expect(csv.trim().split(/\r?\n/)).toHaveLength(2);
 await page.locator('#analytics-priority-table a.record-title').click();await expect(page.locator('#screen')).toHaveAttribute('data-screen','institution-analytics');
 await expect(page.locator('#analytics-source')).toContainText('IV-0007-CAR-2026Q2');
 // Historical points retain the clicked period, rather than opening today's value.
 await page.locator('.analytics-chart svg a').first().click();await expect(page).toHaveURL(/period=2023Q4/);await expect(page.locator('#analytics-source')).toContainText('IV-0007-CAR-2023Q4');
 await page.getByRole('link',{name:'← Back to filtered portfolio'}).click();await expect(filters().locator('[name=analyticsType]')).toHaveValue('thrift_bank');await expect(filters().locator('[name=analyticsInstitution]')).toHaveValue('INS-0007');await expect(filters().locator('[name=metric]')).toHaveValue('CAR');
 await shot(page,'01-filtered-portfolio');
 await page.setViewportSize({width:683,height:900});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy();await shot(page,'02-portfolio-683');
 // CI exercises a genuine unavailable state without calling external services.
 await page.route('**/api/powerbi/embed?*',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{message:'Approved Power BI sign-in unavailable in this offline browser check.'}})}));
 await page.getByRole('link',{name:'Power BI report',exact:true}).click();await expect(page.locator('[data-powerbi-state]')).toContainText('Approved Power BI sign-in unavailable');
 await identity(page,'officer');await page.getByRole('link',{name:'Power BI report',exact:true}).click();await expect(page.locator('#screen')).toContainText('Full portfolio access required');expect((await page.request.get('/api/powerbi/embed')).status()).toBe(403);
});

test('changed source drives calculation, exact analytical material reaches reviewed RAM and an opened communication',async({page,browser})=>{
 test.setTimeout(180000);
 await open(page,'institution-analytics');
 let d=await data(page);expect(d.analytics.detail.selected.current.value).toBe('6.8');const initialForecast=d.analytics.detail.selected.baseline.forecast.points;
 let form=page.locator('[data-form=analytics-adjust]');await reveal(form);await form.locator('[name=valuePercent]').fill('7.2');await form.locator('[name=reason]').fill('Synthetic reconciliation: corrected reported value, subject to review.');await save(page,form,'Save working input','analytics.adjust');
 d=await data(page);expect(d.analytics.detail.selected.current.value).toBe('7.2');expect(d.analytics.detail.selected.change).toBe('1.1');expect(d.analytics.detail.selected.baseline.forecast.points).not.toEqual(initialForecast);await expect(page.locator('.analytics-metric-tabs')).toContainText('+1.1 pp');
 const capture=await save(page,page.locator('[data-form=analytics-capture]'),'Save analytical evidence','analytics.capture');
 await page.locator(`button[data-evidence="${capture.evidenceVersionId}"]`).first().click();await expect(page.getByRole('region',{name:'Document content'})).toContainText('7.2%');await page.getByRole('button',{name:'Close evidence viewer'}).click();
 await save(page,page.locator('[data-form=analytics-explain]'),'Ask Azure','analytics.explain');await expect(page.locator('.analytics-ai-state')).toContainText('Azure unavailable');
 form=page.locator('[data-form=analytics-note]');await form.locator('[name=text]').fill('Observed NPL ratio 7.2%, previously 6.1%, an increase of 1.1 percentage points. Cause remains unverified. Request portfolio reconciliation.');const note=await save(page,form,'Save investigation note','analytics.saveNote');
 await page.reload();await expect(page.locator('[data-form=analytics-note] [name=text]')).toHaveValue(note.text);await shot(page,'03-investigation');
 await page.getByRole('link',{name:'Continue with saved material in assessment'}).click();const pane=page.locator('#ram-assistant');await expect(pane).toBeVisible();
 const picker=pane.locator('[data-assistant-section-picker]');await picker.locator('[name=sectionId]').selectOption({index:1});await picker.getByRole('button',{name:'Open section',exact:true}).click();
 let request=pane.locator('[data-form=ram-assistant-request]');await expect(request.locator(`[name=evidenceVersionIds][value="${capture.evidenceVersionId}"]`)).toBeChecked();await expect(request.locator('[name=instructions]')).toContainText('Observed NPL ratio 7.2%');
 await save(page,request,'Request proposed update','ramAssistant.request');await expect(pane.locator('.assistant-run-heading .status')).toHaveText('Ready for your review',{timeout:20000});
 form=pane.locator('[data-form=ram-assistant-edit]');await form.locator('[name=wording]').fill(note.text+' The officer checked the exact synthetic analytical evidence.');await save(page,form,'Save proposed wording','ramAssistant.edit');
 form=pane.locator('[data-form=ram-assistant-accept]');await form.locator('[name=reviewed]').check();await save(page,form,'Use in draft','ramAssistant.accept','Apply to working draft');
 d=await data(page);let assessment=d.resources.Assessment[0],draft=d.resources.AssessmentDraft.find(x=>x.id===assessment.currentDraftId);const target=draft.sections.find(s=>s.evidenceVersionIds.includes(capture.evidenceVersionId));expect(target).toBeTruthy();
 await open(page,'w2',{section:target.id});form=page.locator('[data-form=assessment-carried]');if(await form.count()){await reveal(form);await form.getByRole('button',{name:'Select eligible sections',exact:true}).click();await save(page,form,'Review selected sections','assessment.reviewCarried','Confirm review');}
 await save(page,page.locator('[data-form=assessment-submit]'),'Submit for review','assessment.submit','Submit for review');
 await identity(page,'reviewer');d=await data(page);await open(page,'w5',{review:d.resources.Assessment[0].activeReviewId});form=page.locator('[data-form=assessment-review]');await form.locator('[name=reason]').fill('Exact analytical evidence and proposed judgment reviewed.');await save(page,form,'Approve assessment','assessment.review','Approve assessment');
 d=await data(page);const approvedId=d.resources.Assessment[0].approvedVersionId;expect(d.ramApplication.appliedVersionId).not.toBe(approvedId);
 form=page.locator('[data-form=ram-apply]');await form.getByRole('checkbox').check();await form.locator('[name=reason]').fill('Apply this exact reviewed synthetic version.');await save(page,form,'Apply approved version to RAM','assessment.applyRAM','Apply to RAM');
 await identity(page,'officer');await open(page,'w6',{compose:'action'});form=page.locator('[data-form=action-propose]');await form.locator('[name=concernId]').selectOption('CON-INS-0007');await form.locator('[name=findingVersionId]').selectOption('FNV-INS-0007-baseline');await form.locator('[name=terms]').fill('Reconcile the NPL change from 6.1% to 7.2% and provide board review evidence.');await form.locator('[name=deadline]').fill('2026-12-21');await form.locator('[name=requiredItems]').fill('Portfolio reconciliation\nBoard review evidence');await form.locator('[name=commitments]').fill('Verify exact submitted evidence');const action=await save(page,form,'Propose action','action.propose');
 await identity(page,'reviewer');form=page.locator('[data-form=action-authorize]');await form.locator('[name=reason]').fill('Exact communication terms reviewed.');await save(page,form,'Authorize action','action.authorize','Authorize action');
 await identity(page,'officer');form=page.locator('[data-form=action-issue]');await form.locator('[name=dispatchReference]').fill('SIM-ANALYTICS-NO-SEND');await form.locator('[name=reason]').fill('Synthetic simulated dispatch only.');await save(page,form,'Record issuance','action.issue');
 form=page.locator('[data-form=communication-prepare]');await form.getByRole('checkbox').check();const artifact=await save(page,form,'Save communication draft','communication.prepare');
 const download=page.waitForEvent('download');await page.getByRole('link',{name:'Download saved communication draft'}).click();await(await download).saveAs(resolve(directory,'communication.html'));
 const html=readFileSync(resolve(directory,'communication.html'),'utf8');expect(html).toContain(artifact.id);expect(html).toContain(action.termsHash);expect(html).toContain('7.2%');expect(html).toContain('6.1%');expect(html).toContain(approvedId);
 const opened=await page.context().newPage();await opened.goto('file://'+resolve(directory,'communication.html'));await expect(opened.getByRole('heading',{name:'Supervisory follow-up',exact:true})).toBeVisible();await expect(opened.locator('header img')).toBeVisible();await shot(opened,'04-opened-communication');await opened.close();
 const denied=await browser.newContext();await denied.request.post(base+'/api/session',{data:{identity:'dsib-officer'}});expect((await denied.request.get(base+'/api/communications/'+artifact.id+'/download')).status()).toBe(403);await denied.close();
 await open(page,'institution-analytics');form=page.locator('[data-form=analytics-adjust]');await reveal(form);await form.locator('[name=valuePercent]').fill('7.5');await form.locator('[name=reason]').fill('Later correction; preserve previous exact review and communication.');await save(page,form,'Save working input','analytics.adjust');
 await expect(page.getByText(note.text,{exact:true})).toBeAttached();await stop();await start();await page.reload();d=await data(page);expect(d.analytics.detail.selected.current.value).toBe('7.5');expect(d.resources.Assessment[0].approvedVersionId).toBe(approvedId);expect(d.ramApplication.appliedVersionId).toBe(approvedId);expect(d.analytics.detail.notes.some(n=>n.id===note.id)).toBeTruthy();expect((await page.request.get('/api/communications/'+artifact.id+'/download')).status()).toBe(200);
});

test('identity change disposes a full-portfolio report even if the restricted workspace cannot load',async({page})=>{
 await open(page,'analytics');await identity(page,'portfolio-viewer');
 await page.clock.install();let issues=0;
 await page.evaluate(()=>{window.__analyticsResets=0;window.powerbi={embed(canvas){canvas.innerHTML='<iframe title="Prior full portfolio fixture" src="about:blank"></iframe>';return{on(){},setAccessToken(){}};},reset(canvas){window.__analyticsResets++;canvas.replaceChildren();}};});
 await page.route('**/api/powerbi/embed?*',async route=>{issues++;const now=await page.evaluate(()=>Date.now());await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({available:true,accessToken:'explicit-test-only-not-a-service-token',tokenType:'Embed',allowEdit:false,reportId:'fixture-report',semanticModelId:'fixture-model',embedUrl:'https://app.powerbi.com/reportEmbed?reportId=fixture',webUrl:'https://app.powerbi.com/groups/fixture/reports/fixture',expiration:new Date(now+90000).toISOString(),source:{tablesSha256:'fixture'},publishedAt:'fixture'})});});
 await page.getByRole('link',{name:'Power BI report',exact:true}).click();await expect(page.getByTitle('Prior full portfolio fixture')).toBeVisible();
 await page.clock.fastForward(1000);expect(issues).toBe(1);
 await page.clock.fastForward(45000);await expect.poll(()=>issues).toBe(2);
 await page.route('**/api/workspace?*',route=>route.fulfill({status:503,contentType:'application/json',body:JSON.stringify({error:{message:'Replacement workspace unavailable for this test.'}})}));
 await page.locator('#open-demo-settings').click();await page.locator('#identity').selectOption('officer');
 await expect(page.getByRole('heading',{name:'Workspace unavailable'})).toBeVisible();await expect(page.getByTitle('Prior full portfolio fixture')).toHaveCount(0);expect(await page.evaluate(()=>window.__analyticsResets)).toBe(1);
});

test('bank exports and report requests use bank context after navigating from an NBFI',async({page})=>{
 await open(page,'analytics');await identity(page,'portfolio-viewer');
 await open(page,'institution',{institution:'NBFI-0001',assessment:'',concern:''});
 await page.getByRole('navigation',{name:'Primary navigation'}).getByRole('link',{name:'Portfolio analytics',exact:true}).click();
 await expect(page.locator('.analytics-scope')).toContainText('20 matching banks');
 let href=await page.getByRole('link',{name:'Export filtered table',exact:true}).getAttribute('href');
 expect(new URL(href,base).searchParams.get('institution')).toBe('INS-0001');
 let response=await page.request.get(href);expect(response.status()).toBe(200);let csv=await response.text();expect(csv.trim().split(/\r?\n/)).toHaveLength(21);expect(csv).not.toContain('NBFI-0001');
 await page.locator('#analytics-filters [name=analyticsInstitution]').selectOption('INS-0007');await apply(page);
 href=await page.getByRole('link',{name:'Export filtered table',exact:true}).getAttribute('href');expect(new URL(href,base).searchParams.get('institution')).toBe('INS-0007');
 response=await page.request.get(href);expect(response.status()).toBe(200);csv=await response.text();expect(csv.trim().split(/\r?\n/)).toHaveLength(2);expect(csv).toContain('INS-0007');
 let reportContext;
 await page.evaluate(()=>{window.powerbi={embed(canvas){canvas.innerHTML='<iframe title="Explicit bank-context test fixture" src="about:blank"></iframe>';return{on(){},setAccessToken(){}};},reset(canvas){canvas.replaceChildren();}};});
 await page.route('**/api/powerbi/embed?*',async route=>{reportContext=new URL(route.request().url()).searchParams.get('institution');await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({available:true,accessToken:'explicit-test-only-not-a-service-token',tokenType:'Embed',allowEdit:false,reportId:'fixture-report',semanticModelId:'fixture-model',embedUrl:'https://app.powerbi.com/reportEmbed?reportId=fixture',webUrl:'https://app.powerbi.com/groups/fixture/reports/fixture',expiration:new Date(Date.now()+90000).toISOString(),source:{tablesSha256:'fixture'},publishedAt:'fixture'})});});
 await page.getByRole('link',{name:'Power BI report',exact:true}).click();await expect(page.getByTitle('Explicit bank-context test fixture')).toBeVisible();expect(reportContext).toBe('INS-0007');
 const direct=await page.request.get('/api/analytics/export?institution=NBFI-0001&period=2026Q3');expect(direct.status()).toBe(422);
});
