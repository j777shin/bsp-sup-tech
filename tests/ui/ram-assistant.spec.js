import {test,expect} from '@playwright/test';
import {randomUUID} from 'node:crypto';
import {mkdirSync} from 'node:fs';

const productionPort=Number(process.env.BSP_UI_PORT||8781);
const assistantPort=Number(process.env.BSP_ASSISTANT_UI_PORT||8782);
const testBase=`http://127.0.0.1:${assistantPort}`;
const productionBase=`http://127.0.0.1:${productionPort}`;
const IID='INS-0007';
test.use({baseURL:testBase});
const pane=page=>page.locator('#ram-assistant');

async function workspace(page,base=testBase){const response=await page.request.get(base+'/api/workspace?institution='+IID+'&period=2026Q3&assessment=ASM-'+IID);expect(response.ok(),await response.text()).toBeTruthy();return response.json();}
async function open(page,{base=testBase,assistant=true,extra={}}={}){
  const response=await page.request.get(base+'/api/session');expect(response.ok()).toBeTruthy();
  let d=await workspace(page,base),a=d.resources.Assessment.find(a=>a.id==='ASM-'+IID);
  if(!a.currentDraftId){expect(a.activeReviewId||null).toBeNull();await command(page,'assessment.start',a,{},base);d=await workspace(page,base);a=d.resources.Assessment.find(a=>a.id==='ASM-'+IID);}
  const draft=d.resources.AssessmentDraft.find(v=>v.id===a.currentDraftId),s=draft.sections.find(s=>s.type==='ram');
  await page.goto(base+'/app/?assistantTest='+randomUUID()+'#/w2?'+new URLSearchParams({institution:IID,period:'2026Q3',assessment:a.id,section:s.id,assistant:assistant?'1':'',...extra}));
  await expect(page.locator('#screen[data-screen="w2"]')).toBeVisible();
  if(assistant)await expect(pane(page)).toBeVisible();
  return {d,a,draft,s};
}
async function command(page,name,resource,payload,base=testBase,key=randomUUID()){
  const r=await page.request.post(base+'/api/command',{headers:{'If-Match':'"'+String(resource?.revision||0)+'"','Idempotency-Key':key},data:{command:name,resourceId:resource?.id||'RAMRUN-'+randomUUID(),institutionId:IID,payload}});expect(r.ok(),await r.text()).toBeTruthy();return r.json();
}
async function save(page,name,action,confirmation=null){
  const response=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().postDataJSON()?.command===name);
  await action();if(confirmation)await page.getByRole('dialog').getByRole('button',{name:confirmation,exact:true}).click();
  const r=await response;expect(r.ok(),await r.text()).toBeTruthy();await expect(page.locator('#main')).not.toHaveAttribute('aria-busy','true');return r.json();
}
async function request(page,instructions='Propose concise wording supported by the selected source.',base=testBase){
  const form=pane(page).locator('form[data-form=ram-assistant-request]');
  if(!await form.isVisible())await pane(page).getByText('Request a proposed section update',{exact:true}).click();
  await form.locator('[name=evidenceVersionIds][value="EVDV-'+IID+'-1"]').check();
  await form.locator('[name=instructions]').fill(instructions);
  const run=await save(page,'ramAssistant.request',()=>form.getByRole('button',{name:'Request proposed update',exact:true}).click());
  await expect(page).toHaveURL(new RegExp('assistantRun='+run.id));await expect(pane(page)).toHaveAttribute('data-assistant-run',run.id);
  return run;
}
async function ready(page){await expect(pane(page).locator('.assistant-run-heading .status')).toHaveText('Ready for your review',{timeout:12000});return workspace(page);}
async function accept(page){
  const form=pane(page).locator('form[data-form=ram-assistant-accept]');await form.locator('[name=reviewed]').check();
  return save(page,'ramAssistant.accept',()=>form.getByRole('button',{name:'Use in draft',exact:true}).click(),'Apply to working draft');
}
async function capture(page,name,target=null){
  mkdirSync('docs/screenshots/evidence-ram-assistant',{recursive:true});
  await (target||pane(page)).evaluate(element=>{const main=document.querySelector('#main');main.scrollTop+=element.getBoundingClientRect().top-main.getBoundingClientRect().top-16;});await page.evaluate(()=>window.scrollTo(0,0));
  await page.screenshot({path:'docs/screenshots/evidence-ram-assistant/'+name+'-1366.png'});
}

// This is the production path with no configured provider, not a successful model call.
test('unconfigured assistant records a blocked request and keeps all original named views',async({page})=>{
  const initial=await open(page,{base:productionBase});
  await expect(pane(page).getByText('AI connection not configured',{exact:true}).first()).toBeVisible();
  const form=pane(page).locator('form[data-form=ram-assistant-request]');
  await expect(form.locator('[name=evidenceVersionIds]:checked')).toHaveCount(0);
  await form.getByRole('button',{name:/Preview/}).first().click();
  await expect(page.locator('#evidence-content')).toContainText(initial.d.resources.EvidenceVersion.find(v=>v.id==='EVDV-'+IID+'-1').content.split(/\r?\n/)[0]);
  await page.getByRole('button',{name:'Close evidence viewer',exact:true}).click();
  await request(page,'Review the selected stored evidence.',productionBase);
  await expect(pane(page)).toContainText('AI connection not configured');
  await expect(pane(page).locator('form[data-form=ram-assistant-accept]')).toHaveCount(0);
  const after=await workspace(page,productionBase),run=after.ramAssistant.runs.at(-1);
  expect(run.status).toBe('not_configured');expect(after.ramAssistant.proposals).toHaveLength(0);
  expect(after.resources.AssessmentDraft.find(v=>v.id===initial.draft.id)).toEqual(initial.draft);
  const navigation=page.getByRole('navigation',{name:'Primary navigation'});
  for(const title of ['My work','One view of a bank','Risk-area dashboard','Signals queue','RAM working paper','AI signal summary','Requests and evidence','Findings and review','Decisions and CAPs','Indicator and threshold library','Management view','One place for supervisory work','Data flow, end to end','Architecture coverage','Demo scenarios'])await expect(navigation.getByRole('link',{name:title,exact:true})).toBeAttached();
  await capture(page,'production-not-configured');
});

test('test-only proposal is cited, edited and accepted once into only the selected working section',async({page})=>{
  const initial=await open(page);
  await expect(pane(page)).toContainText('Automated test provider');
  await request(page);let data=await ready(page);
  expect(data.resources.AssessmentDraft.find(v=>v.id===initial.draft.id)).toEqual(initial.draft);
  await expect(pane(page).locator('.assistant-workflow')).toContainText('Bounded workflow');
  await expect(pane(page).locator('.assistant-checks')).toContainText('Human judgment required');
  const original=data.ramAssistant.proposals.at(-1),source=data.resources.EvidenceVersion.find(v=>v.id===original.citations[0].versionId),citation=original.citations[0];
  expect(citation.quote).toBe(source.content.split(/\r?\n/).slice(citation.startLine-1,citation.endLine).join('\n'));
  await expect(pane(page).locator('[data-assistant-current]')).toHaveText(initial.s.rationale);
  await pane(page).locator('.assistant-passage .citation').click();
  for(let line=citation.startLine;line<=citation.endLine;line++)await expect(page.locator('#evidence-content .document-line[data-line="'+line+'"]>span').last()).toHaveText(source.content.split(/\r?\n/)[line-1]);
  await page.getByRole('button',{name:'Close evidence viewer',exact:true}).click();
  await capture(page,'test-only-proposal-review');
  const edit=pane(page).locator('form[data-form=ram-assistant-edit]'),wording='Examiner-reviewed wording: the sampled credit files require updated collateral documentation. Obtain current follow-up evidence and verify completion before reaching a final supervisory judgment.';
  await edit.locator('[name=wording]').fill(wording);
  await expect(pane(page).getByRole('button',{name:'Use in draft',exact:true})).toBeDisabled();
  await save(page,'ramAssistant.edit',()=>edit.getByRole('button',{name:'Save proposed wording',exact:true}).click());
  data=await workspace(page);expect(data.ramAssistant.proposals.some(p=>p.id===original.id&&p.proposedWording===original.proposedWording)).toBeTruthy();
  expect(data.resources.AssessmentDraft.find(v=>v.id===initial.draft.id)).toEqual(initial.draft);
  const run=data.ramAssistant.runs.at(-1),proposal=data.ramAssistant.proposals.find(p=>p.id===run.currentProposalVersionId);
  expect(proposal.proposedWording).toBe(wording);expect(proposal.id).not.toBe(original.id);
  await accept(page);await expect(pane(page)).toContainText('Applied to the working draft.');
  data=await workspace(page);let draft=data.resources.AssessmentDraft.find(v=>v.id===initial.draft.id),target=draft.sections.find(s=>s.id===initial.s.id);
  expect(target.rationale).toBe(wording);expect(target.inherentRisk).toBe(initial.s.inherentRisk);expect(target.netRisk).toBe(initial.s.netRisk);
  expect(draft.sections.filter(s=>s.id!==initial.s.id)).toEqual(initial.draft.sections.filter(s=>s.id!==initial.s.id));
  expect(data.resources.AssessmentVersion.find(v=>v.id===initial.a.approvedVersionId)).toEqual(initial.d.resources.AssessmentVersion.find(v=>v.id===initial.a.approvedVersionId));
  const accepted=data.ramAssistant.runs.find(r=>r.id===run.id);
  await command(page,'ramAssistant.accept',accepted,{proposalVersionId:proposal.id,proposalHash:proposal.contentHash});
  const retried=await workspace(page);expect(retried.resources.AssessmentDraft.find(v=>v.id===initial.draft.id).revision).toBe(draft.revision);
  expect(retried.ramAssistant.decisions.filter(d=>d.runId===run.id&&(d.decision==='accepted'||d.outcome==='accepted'))).toHaveLength(1);
  await page.reload();await expect(pane(page)).toContainText('Applied to the working draft.');await capture(page,'test-only-accepted-proposal');
});

test('a concurrent RAM edit preserves the proposal and explains why acceptance was not applied',async({page})=>{
  const initial=await open(page);await request(page);const data=await ready(page);
  const assessment=data.resources.Assessment.find(a=>a.id===initial.a.id),draft=data.resources.AssessmentDraft.find(v=>v.id===assessment.currentDraftId);
  const concurrent='A newer examiner edit saved in another session must be preserved.';
  await command(page,'assessment.save',assessment,{sectionIds:[initial.s.id],sections:draft.sections.map(s=>s.id===initial.s.id?{...s,state:'updated',rationale:concurrent}:s)});
  await accept(page);await expect(pane(page)).toContainText('Not applied — the proposal is preserved');
  const after=await workspace(page),run=after.ramAssistant.runs.at(-1);
  expect(run.status).toBe('conflicted');expect(after.ramAssistant.proposals.find(p=>p.id===run.currentProposalVersionId)).toBeTruthy();
  expect(after.resources.AssessmentDraft.find(v=>v.id===draft.id).sections.find(s=>s.id===initial.s.id).rationale).toBe(concurrent);
  await expect(pane(page).locator('[data-assistant-current]')).toHaveText(concurrent);await capture(page,'test-only-stale-proposal');
});

test('invalid citation, provider failure and timeout never produce usable wording or change RAM',async({page})=>{
  for(const instruction of ['TEST_INVALID_CITATION','TEST_PROVIDER_FAILURE','TEST_PROVIDER_TIMEOUT']){
    const initial=await open(page);await request(page,instruction);
    await expect(pane(page).locator('.assistant-run-heading .status')).toHaveText('Proposal unavailable',{timeout:12000});
    await expect(pane(page).locator('form[data-form=ram-assistant-accept]')).toHaveCount(0);
    const after=await workspace(page),run=after.ramAssistant.runs.at(-1);expect(run.status).toBe('failed');expect(run.currentProposalVersionId).toBeNull();
    expect(after.resources.AssessmentDraft.find(v=>v.id===initial.draft.id)).toEqual(initial.draft);
  }
  await capture(page,'test-only-provider-failure');
});

test('corrected sources conflict while explicit rejection preserves the working paper and proposal history',async({page})=>{
  const initial=await open(page);await request(page);const data=await ready(page),source=data.resources.EvidenceVersion.find(v=>v.id==='EVDV-'+IID+'-1'),doc=data.resources.EvidenceDocument.find(v=>v.id===source.documentId);
  await command(page,'evidence.correct',doc,{version:'assistant-'+randomUUID().slice(0,8),receivedDate:'2026-12-14',content:source.content+'\nAdditional synthetic follow-up evidence.',reason:'Synthetic correction after requesting a proposal.'});
  await accept(page);await expect(pane(page)).toContainText('A source document was corrected after this request.');
  let after=await workspace(page);expect(after.resources.AssessmentDraft.find(v=>v.id===initial.draft.id)).toEqual(initial.draft);
  await open(page);await request(page,'Inspect this deliberately selected earlier source version.');await ready(page);
  await pane(page).getByText('Reject this proposal',{exact:true}).click();const reject=pane(page).locator('form[data-form=ram-assistant-reject]');
  const reason='The evidence is insufficient for this proposed wording.';await reject.locator('[name=reason]').fill(reason);
  await save(page,'ramAssistant.reject',()=>reject.getByRole('button',{name:'Reject proposal',exact:true}).click(),'Reject proposal');
  await expect(pane(page)).toContainText('Proposal rejected. The RAM section was not changed.');
  after=await workspace(page);expect(after.resources.AssessmentDraft.find(v=>v.id===initial.draft.id)).toEqual(initial.draft);expect(after.ramAssistant.decisions.some(d=>d.reason===reason)).toBeTruthy();
  await page.reload();await expect(pane(page)).toContainText('Proposal rejected.');await capture(page,'test-only-rejected-proposal');
});

test('an exact evidence version opens the assistant without silently choosing a RAM section',async({page})=>{
  const initial=await open(page,{base:productionBase,assistant:false});
  await page.goto(productionBase+'/app/?versionLink='+randomUUID()+'#/evidence?'+new URLSearchParams({institution:IID,period:'2026Q3',assessment:initial.a.id,document:initial.d.resources.EvidenceVersion.find(v=>v.id==='EVDV-'+IID+'-1').documentId}));
  await expect(page.locator('#screen[data-screen=evidence]')).toBeVisible();
  await page.locator('[data-library-search]').fill('Quarterly');await expect(page).toHaveURL(/#\/evidence\?/);
  await page.reload();await expect(page.locator('#screen[data-screen=evidence]')).toBeVisible();await expect(page.locator('[data-library-search]')).toHaveValue('Quarterly');
  await expect(page.getByRole('heading',{name:'Quarterly credit quality review — synthetic source',exact:true})).toBeVisible();
  const links=page.locator('a.assistant-evidence-link[href*="assistantEvidence=EVDV-'+IID+'-1"]');await expect(links).toHaveCount(1);
  await links.click();await expect(pane(page)).toBeVisible();
  const chooser=pane(page).locator('[data-assistant-section-picker]');await expect(chooser.locator('[name=sectionId]')).toHaveValue('');
  await expect(pane(page).locator('form[data-form=ram-assistant-request]')).toHaveCount(0);
  await chooser.locator('[name=sectionId]').selectOption(initial.s.id);await chooser.getByRole('button',{name:'Open section',exact:true}).click();
  const request=pane(page).locator('form[data-form=ram-assistant-request]');await expect(request.locator('[name=evidenceVersionIds]:checked')).toHaveCount(1);await expect(request.locator('[name=evidenceVersionIds][value="EVDV-'+IID+'-1"]')).toBeChecked();
});

test('mixed newline citations highlight the actual stored second source line',async({page})=>{
  const initial=await open(page),content='First\rSecond\u2028Third';
  const imported=await command(page,'evidence.import',null,{items:[{title:'Synthetic mixed newline citation '+randomUUID(),sourceOwner:'Automated test fixture',period:'2026Q3',receivedDate:'2026-12-14',version:'1',content,qualityStatus:'verified'}]});
  await open(page);const form=pane(page).locator('form[data-form=ram-assistant-request]');
  await form.locator('[name=evidenceVersionIds][value="'+imported.versionIds[0]+'"]').check();await form.locator('[name=instructions]').fill('TEST_MIXED_NEWLINES');
  const run=await save(page,'ramAssistant.request',()=>form.getByRole('button',{name:'Request proposed update',exact:true}).click());await expect(pane(page)).toHaveAttribute('data-assistant-run',run.id);await ready(page);
  await expect(pane(page).locator('.assistant-passage blockquote')).toHaveText('Second');await pane(page).locator('.assistant-passage .citation').click();
  const source=page.locator('#evidence-content');await expect(source.locator('.document-line')).toHaveCount(3);await expect(source.locator('.document-line[data-line="2"]')).toHaveClass(/cited-line/);await expect(source.locator('.document-line[data-line="2"]>span').last()).toHaveText('Second');
  const data=await workspace(page);expect(data.resources.AssessmentDraft.find(v=>v.id===initial.draft.id)).toEqual(initial.draft);
  await capture(page,'test-only-mixed-newline-citation',pane(page).locator('.assistant-passage'));
});

test('a proposal cannot follow a matrix change or crafted URL into a different section',async({page})=>{
  const initial=await open(page);const created=await request(page);await ready(page);
  const other=initial.draft.sections.find(s=>s.type==='ram'&&s.id!==initial.s.id);
  await page.locator('a[data-section-link="'+other.id+'"]').click();
  await expect(page).toHaveURL(new RegExp('section='+other.id));
  await expect(pane(page)).toHaveAttribute('data-assistant-run','');await expect(pane(page).locator('[data-assistant-wording]')).toHaveCount(0);await expect(pane(page).locator('form[data-form=ram-assistant-accept]')).toHaveCount(0);
  await open(page,{extra:{section:other.id,assistantRun:created.id}});
  await expect(pane(page)).toContainText('This proposal belongs to a different RAM section.');
  await expect(pane(page).locator('[data-assistant-wording]')).toHaveCount(0);await expect(pane(page).locator('form[data-form=ram-assistant-accept]')).toHaveCount(0);
  await pane(page).getByRole('link',{name:'Open the proposal’s RAM section',exact:true}).click();await expect(pane(page)).toHaveAttribute('data-assistant-run',created.id);
  const acceptForm=pane(page).locator('form[data-form=ram-assistant-accept]');await acceptForm.locator('[name=reviewed]').check();await acceptForm.getByRole('button',{name:'Use in draft',exact:true}).click();
  const confirmation=page.getByRole('dialog');await expect(confirmation).toContainText(initial.s.label);await expect(confirmation).toContainText('Q3 2026');await expect(confirmation).toContainText('Sample Thrift Bank 07');await confirmation.getByRole('button',{name:'Cancel',exact:true}).click();
  await page.getByRole('link',{name:'View approved assessment',exact:true}).click();await expect(pane(page)).toContainText('This is the preserved approved assessment.');await expect(pane(page).locator('form[data-form=ram-assistant-accept]')).toHaveCount(0);
  const after=await workspace(page);expect(after.resources.AssessmentDraft.find(v=>v.id===initial.draft.id)).toEqual(initial.draft);
});
