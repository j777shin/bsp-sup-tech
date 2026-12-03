import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';

const IID='INS-0011';
const value=(d,kind,id)=>(d.resources[kind]||[]).find(row=>row.id===id);
async function open(page,screen,extra={}){
  await page.goto('/app/?analysisTest='+randomUUID()+'#/'+screen+'?'+new URLSearchParams({institution:IID,period:'2026Q3',...extra}));
  await expect(page.locator('#screen[data-screen="'+screen+'"][data-institution="'+IID+'"]')).toBeVisible();
  await expect(page.locator('#main')).not.toHaveAttribute('aria-busy','true');
}
async function workspace(page){const response=await page.request.get('/api/workspace?institution='+IID+'&period=2026Q3');expect(response.ok()).toBeTruthy();return response.json();}
async function command(page,name,id,payload,revision=0){const response=await page.request.post('/api/command',{headers:{'If-Match':'"'+revision+'"','Idempotency-Key':randomUUID()},data:{command:name,resourceId:id,institutionId:IID,payload}});expect(response.ok(),await response.text()).toBeTruthy();return response.json();}
async function choose(page,code,id){
  const form=page.locator('[data-indicator-code="'+code+'"] form[data-indicator-source]');
  await form.locator('[name=observationId]').selectOption(id);
  const loaded=page.waitForResponse(response=>response.url().includes('/api/workspace?')&&response.url().includes(id));
  await form.getByRole('button',{name:'Use selected source',exact:true}).click();await loaded;
}
async function screenshot(page,name,target=null){mkdirSync('.local/screenshots/ui-review',{recursive:true});if(target)await target.evaluate(element=>element.scrollIntoView({block:'start'}));await page.screenshot({path:'.local/screenshots/ui-review/'+name+'.png'});}

test('multiple published sources stay ambiguous until chosen and reporting bases never mix',async({page})=>{
  await open(page,'w7',{risk:'credit'});
  const source='Independent published source '+randomUUID().slice(0,6);
  const imported=await command(page,'indicators.import','IMPORT-'+randomUUID(),{items:[
    {indicatorCode:'NPL_RATIO',period:'2026Q3',value:'0.09',source,qualityStatus:'published'},
    {indicatorCode:'NPL_RATIO',period:'2026Q2',value:'0.20',source:'Consolidated synthetic return',qualityStatus:'published',aggregation:'consolidated'},
    {indicatorCode:'NPL_RATIO',period:'2026Q3',value:'0.25',source:'Consolidated synthetic return',qualityStatus:'published',aggregation:'consolidated'}
  ]});
  await open(page,'w7',{risk:'credit'});
  const panel=page.locator('[data-indicator-code=NPL_RATIO]');
  await expect(panel.locator('.reported-value')).toHaveText('Choose an observation');
  await expect(panel.locator('.indicator-heading')).toContainText('Source choice required');
  await expect(panel.locator('.indicator-trend')).toHaveCount(0);
  await screenshot(page,'npl-source-ambiguity-1366',panel);
  await choose(page,'NPL_RATIO',imported.observationIds[0]);
  await expect(panel.locator('.reported-value')).toHaveText('9.0%');
  await expect(panel.locator('.indicator-change')).toContainText('No comparable observation from this source');
  await expect(panel.locator('.indicator-trend > title')).toContainText('9.0%');
  await expect(panel.locator('.indicator-trend > title')).not.toContainText('6.8%');
  await page.locator('#analysis-basis-filter [name=analysisBasis]').selectOption('consolidated');
  await page.locator('#analysis-basis-filter').getByRole('button',{name:'Apply reporting basis'}).click();
  await expect(panel.locator('.reported-value')).toHaveText('25.0%');
  await expect(panel.locator('.indicator-change')).toContainText('+5 percentage points');
  await expect(panel.locator('.indicator-trend > title')).toContainText('20.0%');
  await expect(panel.locator('.indicator-trend > title')).not.toContainText('9.0%');
  await screenshot(page,'npl-consolidated-source-1366',panel);
  await page.reload();await expect(panel.locator('.reported-value')).toHaveText('25.0%');
  await page.locator('#analysis-basis-filter [name=analysisBasis]').selectOption('individual');
  await page.locator('#analysis-basis-filter').getByRole('button',{name:'Apply reporting basis'}).click();
  await expect(panel.locator('.reported-value')).toHaveText('9.0%');
});

test('pp fractions and scalar changes use their actual units and the library identifies drafts',async({page})=>{
  await open(page,'w7');let d=await workspace(page);
  const source='Unit contract '+randomUUID().slice(0,6);
  const imported=await command(page,'indicators.import','IMPORT-'+randomUUID(),{items:[
    {indicatorCode:'CAPITAL_HEADROOM',period:'2026Q2',value:'0.035',source,qualityStatus:'published'},
    {indicatorCode:'CAPITAL_HEADROOM',period:'2026Q3',value:'0.0323',source,qualityStatus:'published'},
    {indicatorCode:'RESERVE_DEFICIENCY',period:'2026Q2',value:'2',source,qualityStatus:'published'},
    {indicatorCode:'RESERVE_DEFICIENCY',period:'2026Q3',value:'5',source,qualityStatus:'published'}
  ]});
  const capital=d.resources.IndicatorDefinition.find(def=>def.code==='CAPITAL_HEADROOM'&&def.sourceStatus==='approved');
  await open(page,'w7',{risk:capital.riskArea});
  await choose(page,'CAPITAL_HEADROOM',imported.observationIds[1]);
  const pp=page.locator('[data-indicator-code=CAPITAL_HEADROOM]');
  await expect(pp.locator('.reported-value')).toHaveText('3.23 pp');
  await expect(pp.locator('.indicator-change')).toContainText('-0.27 percentage points');
  const countDef=d.resources.IndicatorDefinition.find(def=>def.code==='RESERVE_DEFICIENCY'&&def.sourceStatus==='approved');
  await open(page,'w7',{risk:countDef.riskArea});
  const count=page.locator('[data-indicator-code=RESERVE_DEFICIENCY]');
  if(await count.locator('form[data-indicator-source]').count())await choose(page,'RESERVE_DEFICIENCY',imported.observationIds[3]);
  await expect(count.locator('.reported-value')).toHaveText('5 count');
  await expect(count.locator('.indicator-change')).toContainText('+3 count');
  await expect(count.locator('.indicator-change')).not.toContainText('percentage points');
  await open(page,'c1',{libraryCode:'NPL_RATIO'});
  const definitionTable=page.locator('section').filter({has:page.getByRole('heading',{name:'Indicator definitions',exact:true})}).locator('table');
  const draft=definitionTable.locator('tbody tr').filter({hasText:'(npl_amount + restructured_past_due) / gross_loans'});
  await expect(draft).toContainText('Draft');
  await expect(draft).toContainText('1 Jan 2027');
  await expect(page.locator('#screen')).not.toContainText('Current');
});

test('a partial response keeps unassessed items visible and later item decisions preserve earlier acceptance',async({page})=>{
  await open(page,'w6');let d=await workspace(page);
  const concern='CON-'+IID,finding=d.resources.Finding.find(record=>record.concernId===concern&&record.approvedVersionId),id='ACT-partial-'+randomUUID();
  let action=await command(page,'action.propose',id,{concernId:concern,findingVersionId:finding.approvedVersionId,terms:'Assess these two synthetic response items separately.',deadline:'2026-12-30',requiredItems:[{id:'one',label:'Portfolio return'},{id:'two',label:'Supporting review minutes'}],commitments:[{id:'verify',label:'Verify the response-supported review',required:true,deadline:'2026-12-30'}]});
  try{
    await page.request.post('/api/session',{data:{identity:'reviewer'}});
    action=await command(page,'action.authorize',id,{termsHash:action.termsHash,reason:'Exact synthetic terms reviewed.'},action.revision);
    await page.request.post('/api/session',{data:{identity:'officer'}});
    action=await command(page,'action.issue',id,{mode:'simulated',dispatchReference:'SIM-PARTIAL',reason:'Synthetic test issuance only.'},action.revision);
    action=await command(page,'action.respond',id,{items:[{itemId:'one',content:'Synthetic return received.',evidenceVersionIds:['EVDV-'+IID+'-1']},{itemId:'two',content:'Synthetic minutes received.',evidenceVersionIds:['EVDV-'+IID+'-1']}],commitmentClaims:['verify'],reason:'Two received items with a completion claim.'},action.revision);
    const responseId=action.responseIds.at(-1);
    await page.request.post('/api/session',{data:{identity:'reviewer'}});
    action=await command(page,'action.assessResponse',id,{responseId,itemAssessments:[{itemId:'one',accepted:true,reason:'Portfolio return is adequate.'}],reason:'Only the first item has been assessed.'},action.revision);
    d=await workspace(page);
    expect(d.portfolio.queues.responses.find(row=>row.responseId===responseId).unassessedItemIds).toEqual(['two']);
    await open(page,'w6',{action:id,concern});
    const response=page.locator('[data-response-record="'+responseId+'"]');
    await expect(response.locator(':scope>summary')).toContainText('Partially assessed · 1/2');
    await response.locator(':scope>summary').click();
    await expect(response.locator('[data-response-item-status=one]')).toContainText('Adequacy · Accepted');
    await expect(response.locator('[data-response-item-status=two]')).toContainText('Not yet assessed');
    await expect(page.locator('form[data-form=action-verify]')).toHaveCount(0);
    await response.getByText('Assess remaining response items',{exact:true}).click();
    const form=response.locator('form[data-form=action-assess-response]');
    await screenshot(page,'partial-response-assessment-1366',response);
    await form.locator('[name=decision-two]').selectOption('accepted');
    await form.locator('[name=itemReason-two]').fill('The outstanding minutes have now been assessed as adequate.');
    await form.locator('[name=reason]').fill('Complete the remaining item assessment without replacing the earlier decision.');
    const saved=page.waitForResponse(result=>result.url().endsWith('/api/command')&&result.request().postDataJSON()?.command==='action.assessResponse');
    await form.getByRole('button',{name:'Save response assessment',exact:true}).click();
    const outcome=await saved;expect(outcome.ok()).toBeTruthy();
    expect(outcome.request().postDataJSON().payload.itemAssessments.map(item=>item.itemId)).toEqual(['two']);
    await expect(response.locator(':scope>summary')).toContainText('Assessed · 2/2');
    d=await workspace(page);
    expect(d.portfolio.queues.responses.some(row=>row.responseId===responseId)).toBeFalsy();
    expect(value(d,'Action',id).responseCoverage.accepted).toBe(2);
    await expect(page.locator('form[data-form=action-verify]')).toHaveCount(1);
  }finally{
    execFileSync('python3',['-c',`import sys\nfrom app.backend.core import Store\ns=Store('.local/ui-test.sqlite3')\nwith s.transaction():s.conn.execute("DELETE FROM resources WHERE kind='Action' AND id=?",(sys.argv[1],))\ns.close()`,id]);
  }
});
