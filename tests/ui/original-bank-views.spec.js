import {test,expect} from '@playwright/test';
const IID='INS-0007';
async function open(page,screen,extra={}){await page.goto('/app/?parity='+crypto.randomUUID()+'#/'+screen+'?'+new URLSearchParams({institution:IID,period:'2026Q3',...extra}));await expect(page.locator('#screen')).toHaveAttribute('data-screen',screen);}
async function workspace(page,iid=IID,extra={}){const r=await page.request.get('/api/workspace?'+new URLSearchParams({institution:iid,period:'2026Q3',...extra}));expect(r.ok()).toBeTruthy();return r.json();}
async function submitted(page,form,button){const command=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST');const refresh=page.waitForResponse(r=>r.url().includes('/api/workspace?'));await form.getByRole('button',{name:button,exact:true}).click();expect((await command).status()).toBeLessThan(400);await refresh;await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');}
const panel=(page,title)=>page.getByRole('heading',{name:title,exact:true}).locator('xpath=ancestor::section[1]');

test('original bank overview keeps source panels and a real persistent tickler write',async({page})=>{
 await open(page,'w1',{view:'detail'});await expect(page.getByRole('heading',{name:'One view of a bank',exact:true})).toBeVisible();
 for(const title of ['Core indicators','Open signals','Tickler','Teams channel preview','Outstanding directives and corrective actions','Requests pending','Current assessments'])await expect(page.getByRole('heading',{name:title,exact:true})).toBeVisible();
 await expect(page.locator('#screen')).toContainText('PHP 18.4 billion');
 await expect(panel(page,'Teams channel preview')).toContainText('nothing is sent to Microsoft Teams');
 const before=await workspace(page);const form=page.locator('form[data-form="tickler-add"]');await page.locator('#add-tickler > summary').click();await form.locator('[name=category]').selectOption('board_and_management');await form.locator('[name=text]').fill('Original overview parity: board discussion recorded once and retained.');await submitted(page,form,'Add entry');
 await expect(panel(page,'Tickler')).toContainText('Original overview parity: board discussion recorded once and retained.');
 await page.reload();await expect(page.locator('#screen')).toHaveAttribute('data-screen','w1');
 const after=await workspace(page);expect(after.prototypeViews.bank.tickler).toHaveLength(before.prototypeViews.bank.tickler.length+1);expect(after.prototypeViews.bank.tickler.filter(r=>r.text==='Original overview parity: board discussion recorded once and retained.')).toHaveLength(1);
 await panel(page,'Tickler').locator('[name=ticklerCategory]').selectOption('board_and_management');await panel(page,'Tickler').getByRole('button',{name:'Apply filter',exact:true}).click();await expect(page).toHaveURL(/ticklerCategory=board_and_management/);await expect(panel(page,'Tickler')).toContainText('Original overview parity:');
});

test('risk dashboard restores full source history, threshold lines, peers and report validation',async({page})=>{
 await open(page,'w7',{risk:'credit'});await expect(page.getByRole('heading',{name:'Risk-area dashboard',exact:true})).toBeVisible();
 let data=await workspace(page);const initial=data.prototypeViews.risk.analysis.indicators.find(r=>r.code==='NPL_RATIO'),chosen=initial.candidates.find(r=>r.id==='OBS-'+IID+'-NPL_RATIO-2026Q3');expect(chosen).toBeTruthy();
 const npl=page.locator('[data-indicator-code=NPL_RATIO]'),source=npl.locator('form[data-indicator-source]');
 if(await source.count()){await source.locator('[name=observationId]').selectOption(chosen.id);await source.getByRole('button',{name:'Use selected source',exact:true}).click();await expect(npl.locator('.indicator-trend')).toBeVisible();}
 data=await workspace(page,IID,{['observation.'+IID+'.2026Q3.individual.NPL_RATIO']:chosen.id});const item=data.prototypeViews.risk.analysis.indicators.find(r=>r.code==='NPL_RATIO');expect(item.series.length).toBeGreaterThan(2);
 await expect(npl.locator('.indicator-trend')).toBeVisible();await expect(npl).toContainText('Demonstration rule');
 await expect(npl.locator('.indicator-trend circle')).toHaveCount(item.series.filter(point=>point.value!==null).length);expect(await npl.locator('[data-period-label]').count()).toBeLessThanOrEqual(5);expect(await npl.locator('[data-value-label]').count()).toBeLessThanOrEqual(4);await expect(npl.locator('[data-period-label]').last()).toHaveText('Q3 2026');
 await npl.locator('details.peer-context > summary').click();await expect(npl.locator('details.peer-context')).toContainText('Authorized member subset');
 await npl.getByText('View reported data and source details',{exact:true}).click();await expect(npl).toContainText('Selected source series');await expect(npl.getByRole('link',{name:'Inspect linked submission'})).toBeVisible();
 const submission=data.prototypeViews.risk.submissions.find(s=>data.prototypeViews.risk.validations[s.submission_id]?.length)||data.prototypeViews.risk.submissions[0];
 await panel(page,'Latest submissions and validation issues').locator(`a[href*="submission=${submission.id}"]`).click();await expect(page.getByRole('heading',{name:'Submission detail',exact:true})).toBeVisible();await expect(panel(page,'Submission detail')).toContainText(submission.report_type);
 await page.getByRole('navigation',{name:'Risk area'}).getByRole('link',{name:/Liquidity/}).click();await expect(page).toHaveURL(/risk=liquidity/);await expect(page.getByRole('heading',{name:'Liquid assets to deposits',exact:true})).toBeVisible();await expect(page.locator('[data-indicator-code]').first()).toBeVisible();
 await page.locator('[name=analysisBasis]').selectOption('consolidated');await page.getByRole('button',{name:'Apply reporting basis'}).click();await expect(page).toHaveURL(/analysisBasis=consolidated/);await expect(page.locator('#screen')).toContainText(/No reported observations|No observation was reported for this quarter/);await expect(page.locator('.indicator-trend')).toHaveCount(0);
});

test('management restores department heatmap distributions pipeline reports and live queue audit views',async({page})=>{
 await open(page,'m1');await expect(page.getByRole('heading',{name:'Management view',exact:true})).toBeVisible();
 for(const title of ['Portfolio heatmap · core indicators','Signals by status','Signals by source','Open signal age','Signal decisions recorded','Source RAM status','Source composite ratings','Source supervisory overlays','Pending reviews by reviewer','Examination pipeline','Late prudential reports'])await expect(page.getByRole('heading',{name:title,exact:true})).toBeVisible();
 await page.locator('#management-department [name=dept]').selectOption('DEP-FSD5');await page.getByRole('button',{name:'Apply department'}).click();await expect(page).toHaveURL(/dept=DEP-FSD5/);
 let data=await workspace(page,IID,{dept:'DEP-FSD5'});expect(data.prototypeViews.management.banks).toHaveLength(2);
 const heatmap=panel(page,'Portfolio heatmap · core indicators');await expect(heatmap.locator('tbody tr')).toHaveCount(2);await heatmap.getByRole('link',{name:'Inspect',exact:true}).last().click();await expect(page.locator('#screen')).toHaveAttribute('data-screen','w7');await expect(page.getByRole('heading',{name:'Risk-area dashboard',exact:true})).toBeVisible();
 await open(page,'m1',{dept:'DEP-FSD5',managementTab:'queues'});data=await workspace(page,IID,{dept:'DEP-FSD5'});await expect(page.locator('.summary-strip a[href*="managementQueue=reviews"] strong')).toHaveText(String(data.portfolio.queues.reviews.length));
 await page.getByRole('navigation',{name:'Management views'}).getByRole('link',{name:'Audit history',exact:true}).click();await expect(page.getByRole('heading',{name:'Audit history',exact:true})).toBeVisible();await page.locator('#audit-filter [name=auditSearch]').fill('tickler');await page.locator('#audit-filter').getByRole('button',{name:'Apply filters'}).click();await expect(page).toHaveURL(/auditSearch=tickler/);await expect(page.locator('#screen')).toContainText('Actual UTC recording times');
});

test('original decision and CAP registers retain institution filters and finding detail destinations',async({page})=>{
 await open(page,'w6',{sourceTab:'decisions',sourceInstitution:IID});await expect(page.getByRole('heading',{name:'Supervisory decision register',exact:true})).toBeVisible();
 const data=await workspace(page);expect(data.prototypeViews.tables.SupervisoryDecision.filter(r=>r.institutionId===IID).length).toBeGreaterThan(0);
 await page.locator('#source-action-filters [name=sourceState]').selectOption('outstanding');await page.locator('#source-action-filters').getByRole('button',{name:'Apply filters'}).click();await expect(page).toHaveURL(/sourceState=outstanding/);
 const decisions=panel(page,'Supervisory decision register');await expect(decisions).toContainText('Outstanding');
 const finding=decisions.locator('a[href*="tab=issues"]').first();await finding.click();await expect(page.locator('#screen')).toHaveAttribute('data-screen','w5');await expect(page.getByRole('heading',{name:'Original finding detail',exact:true})).toBeVisible();
 await open(page,'w6',{sourceTab:'caps',sourceInstitution:IID});await expect(page.getByRole('heading',{name:'CAP tracker',exact:true})).toBeVisible();await expect(panel(page,'CAP tracker')).toContainText('Closure evidence');
 await page.getByRole('navigation',{name:'Decisions and corrective action views'}).getByRole('link',{name:'Current actions & follow-up',exact:true}).click();await expect(page.getByRole('heading',{name:'Actions & follow-up',exact:true})).toBeVisible();
});
