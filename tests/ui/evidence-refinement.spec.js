import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { execFileSync } from 'node:child_process';

async function open(page, screen = 'evidence', institution = 'INS-0011', extra = {}) {
  // A unique document URL prevents an identical hash navigation from exposing
  // the preceding DOM while its asynchronous workspace refresh is still running.
  await page.goto('/app/?evidenceTest=' + randomUUID() + '#/' + screen + '?' + new URLSearchParams({ institution, period: '2026Q3', ...extra }));
  const rendered = page.locator('#screen[data-screen="' + screen + '"][data-institution="' + institution + '"]');
  await expect(rendered).toBeVisible();
  if (extra.assessment) await expect(rendered).toHaveAttribute('data-assessment', extra.assessment);
  await expect(rendered.locator('h1').first()).toBeVisible();
  await expect(page.locator('#main')).not.toHaveAttribute('aria-busy', 'true');
}
async function workspace(page, institution = 'INS-0011') {
  const response = await page.request.get('/api/workspace?institution=' + institution + '&period=2026Q3');
  expect(response.ok()).toBeTruthy(); return response.json();
}
async function command(page, name, resourceId, payload, revision = 0, institution = 'INS-0011') {
  const response = await page.request.post('/api/command', { headers: { 'If-Match': '"' + revision + '"', 'Idempotency-Key': randomUUID() }, data: { command: name, resourceId, institutionId: institution, payload } });
  expect(response.ok(), await response.text()).toBeTruthy(); return response.json();
}
const resource = (d, kind, id) => (d.resources[kind] || []).find(record => record.id === id);

test('new evidence choices are empty and an older saved citation survives correction and a workbench save', async ({ page }) => {
  await open(page, 'drafting', 'INS-0011', { assessment: 'ASM-INS-0011', concern: 'CON-INS-0011' });
  const generation = page.locator('form[data-form="drafting-run"]');
  await expect(generation).toBeVisible();
  await expect(generation.locator('[name=evidenceVersionIds]:checked')).toHaveCount(0);
  await expect(generation.locator('.selection-count')).toHaveText('0 selected');
  const title = 'Saved earlier citation ' + randomUUID().slice(0, 6);
  const first = await command(page, 'evidence.import', 'IMPORT-' + randomUUID(), { items: [{ documentId: 'DOC-' + randomUUID(), title, sourceOwner: 'Synthetic reporting team', period: '2026Q3', receivedDate: '2026-10-15', version: '1', content: 'Synthetic report\nOriginal cited passage.\n' + Array.from({ length: 70 }, (_, i) => 'Synthetic supporting line ' + (i + 3)).join('\n'), qualityStatus: 'verified' }] });
  let d = await workspace(page);
  const v1 = resource(d, 'EvidenceVersion', first.versionIds[0]);
  const doc = resource(d, 'EvidenceDocument', v1.documentId);
  const assessment = resource(d, 'Assessment', 'ASM-INS-0011');
  const draft = resource(d, 'AssessmentDraft', assessment.currentDraftId);
  const chosen = draft.sections[0];
  const locatorLabel = 'Reviewed source passage ' + 'supervisory context '.repeat(12) + 'end';
  expect(locatorLabel.length).toBeGreaterThan(240);
  expect(locatorLabel.length).toBeLessThanOrEqual(300);
  await command(page, 'assessment.save', assessment.id, { sections: draft.sections.map(section => section.id === chosen.id ? { ...section, state: 'updated', rationale: 'Explicit review of the original cited passage.', evidenceVersionIds: [v1.id], evidenceCitations: [{ versionId: v1.id, locator: { section: locatorLabel, startLine: 2, endLine: 2 } }] } : section) }, assessment.revision);
  const correction = await command(page, 'evidence.correct', doc.id, { version: '2', content: 'Corrected report\nSuccessor source wording.\nFinal line.', reason: 'Source owner corrected the synthetic wording.' }, doc.revision);
  const v2 = correction.version;
  await page.setViewportSize({ width: 1720, height: 1000 });
  await open(page, 'w2', 'INS-0011', { assessment: assessment.id, concern: assessment.concernId, section: chosen.id });
  const editor = page.locator('form[data-form="assessment-section"]');
  await expect(editor.locator(`input[value="${v1.id}"]`)).toBeChecked();
  await expect(editor.locator(`input[value="${v2.id}"]`)).not.toBeChecked();
  await expect(editor.locator('.selection-count')).toHaveText('1 selected');
  await editor.locator('[data-evidence-search]').fill(title);
  await expect(editor.locator('.evidence-choice:visible')).toHaveCount(2);
  const original = editor.locator('.evidence-choice').filter({ has: page.locator(`input[value="${v1.id}"]`) });
  await expect(original).toContainText('Earlier version');
  await original.getByRole('button', { name: /Preview/ }).click();
  await expect(page.locator('#evidence-host')).toHaveAttribute('data-mode', 'wide');
  await expect(page.locator('#evidence-content')).toContainText('Original cited passage.');
  await expect(page.locator('#evidence-content')).not.toContainText('Successor source wording.');
  await expect(page.locator('.cited-line')).toHaveCount(1);
  await expect(page.locator('.cited-line')).toHaveAttribute('data-line', '2');
  const rationale = editor.locator('[name=rationale]');
  await rationale.fill('The older exact source remains the cited evidence after this save.');
  await rationale.focus();
  await expect(rationale).toBeFocused(); // Wide evidence is nonmodal.
  await Promise.all([page.waitForResponse(response => response.url().endsWith('/api/command') && response.request().postDataJSON()?.command === 'assessment.save'), editor.evaluate(form => form.requestSubmit())]);
  await expect(page.locator('#main')).not.toHaveAttribute('aria-busy', 'true');
  await expect(page.locator('#evidence-content')).toContainText('Original cited passage.');
  await expect(page.locator('.cited-line')).toHaveAttribute('data-line', '2');
  await expect(page.locator('form[data-form="assessment-section"] [name=rationale]')).toBeFocused();
  d = await workspace(page);
  const saved = resource(d, 'AssessmentDraft', resource(d, 'Assessment', assessment.id).currentDraftId).sections.find(section => section.id === chosen.id);
  expect(saved.evidenceVersionIds).toEqual([v1.id]);
  expect(saved.evidenceCitations[0].locator).toEqual({ section: locatorLabel, startLine: 2, endLine: 2 });
  const evidenceBody = page.locator('.evidence-body');
  await evidenceBody.evaluate(body => { body.scrollTop = 320; body.dispatchEvent(new Event('scroll')); });
  await expect.poll(() => evidenceBody.evaluate(body => body.scrollTop)).toBeGreaterThan(200);
  const savedLocation = await page.evaluate(() => Object.entries(sessionStorage).filter(([key]) => key.startsWith('bsp:evidence-viewer:v1:')).map(([, value]) => JSON.parse(value)));
  expect(savedLocation).toHaveLength(1);
  expect(Object.keys(savedLocation[0]).sort()).toEqual(['id', 'locator', 'scroll']);
  expect(savedLocation[0].id).toBe(v1.id);
  expect(JSON.stringify(savedLocation[0])).not.toContain('Original cited passage.');
  let authorizedRead = false;
  page.on('request', request => { if (request.url().includes('/api/evidence/' + v1.id + '/content')) authorizedRead = true; });
  await page.reload();
  await expect(page.locator('#evidence-content')).toContainText('Original cited passage.');
  await expect(page.locator('#evidence-content')).not.toContainText('Successor source wording.');
  await expect(page.locator('.cited-line')).toHaveAttribute('data-line', '2');
  await expect.poll(() => page.locator('.evidence-body').evaluate(body => body.scrollTop)).toBeGreaterThan(200);
  expect(authorizedRead).toBeTruthy();
});

test('structured text-file import previews safely, commits, and keeps unauthorized content unavailable', async ({ page }) => {
  await open(page);
  await page.getByRole('button', { name: 'Import evidence', exact: true }).click();
  const form = page.locator('form[data-form="import-preview"]');
  await expect(form.locator('[name=items]')).toBeHidden();
  await form.locator('[data-import-file]').setInputFiles({ name: 'unsupported.pdf', mimeType: 'application/pdf', buffer: Buffer.from('unsupported') });
  await expect(form.locator('[data-import-error]')).toContainText('Other formats are not supported');
  const title = 'Inert file import ' + randomUUID().slice(0, 6);
  await form.locator('[data-import-file]').setInputFiles({ name: title + '.txt', mimeType: 'text/plain', buffer: Buffer.from('Synthetic source\n<script>window.evidenceExecuted = true</script>\nThis is inert evidence text.') });
  await expect(form.locator('[name=title]')).toHaveValue(title);
  await form.locator('[name=sourceOwner]').fill('Synthetic source owner');
  await form.locator('[name=receivedDate]').fill('2026-10-20');
  await Promise.all([page.waitForResponse(response => response.url().endsWith('/api/command')), form.getByRole('button', { name: 'Preview import', exact: true }).click()]);
  await expect(page.locator('#import-preview')).toContainText('1 valid item(s)');
  await page.locator('#import-preview').getByText('Inspect proposed plain text', { exact: true }).click();
  await expect(page.locator('.import-text-preview')).toContainText('<script>window.evidenceExecuted = true</script>');
  expect(await page.evaluate(() => window.evidenceExecuted)).toBeUndefined();
  await Promise.all([page.waitForResponse(response => response.url().includes('/api/workspace?')), page.getByRole('button', { name: 'Commit validated items', exact: true }).click()]);
  await expect(page.locator('#import-result')).toContainText('1 new document version(s) imported');
  const row = page.locator('.evidence-library tbody tr').filter({ hasText: title });
  await row.getByRole('button', { name: 'Open current version', exact: true }).click();
  await expect(page.locator('#evidence-content')).toContainText('<script>window.evidenceExecuted = true</script>');
  expect(await page.evaluate(() => window.evidenceExecuted)).toBeUndefined();
  const d = await workspace(page);
  const doc = d.resources.EvidenceDocument.find(document => document.title === title);
  await page.request.post('/api/session', { data: { identity: 'restricted' } });
  const denied = await page.request.get('/api/evidence/' + doc.currentVersionId + '/content');
  expect(denied.status()).toBe(403);
});

test('evidence uses a nonmodal laptop drawer and a narrow modal with trapping, inert background and restored focus', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await open(page, 'evidence', 'INS-0007');
  const trigger = page.locator('.evidence-library tbody tr').first().getByRole('button', { name: 'Open current version', exact: true });
  await trigger.focus(); await page.keyboard.press('Enter');
  await expect(page.locator('#evidence-host')).toHaveAttribute('data-mode', 'drawer');
  await expect(page.locator('#close-evidence')).toBeFocused();
  expect(await page.locator('#main').evaluate(main => main.inert)).toBeFalsy();
  await page.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
  await page.setViewportSize({ width: 683, height: 768 });
  await trigger.click();
  const dialog = page.locator('dialog.evidence-viewer');
  await expect(dialog).toBeVisible();
  await expect(dialog).toHaveAttribute('aria-modal', 'true');
  expect(await page.locator('#main').evaluate(main => main.inert)).toBeTruthy();
  await expect(dialog.locator('#close-evidence')).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(dialog.locator('summary').last()).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(dialog.locator('#close-evidence')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  expect(await page.locator('#main').evaluate(main => main.inert)).toBeFalsy();
  await expect(trigger).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBeTruthy();
});


test('saved viewer metadata is isolated by selected assessment and persona, and closing removes it', async ({ page }) => {
  await page.setViewportSize({ width: 1720, height: 1000 });
  await open(page, 'w2', 'INS-0011', { assessment: 'ASM-INS-0011', concern: 'CON-INS-0011' });
  const initial = await workspace(page);
  const original = resource(initial, 'Assessment', 'ASM-INS-0011');
  const draft = resource(initial, 'AssessmentDraft', original.currentDraftId);
  const section = draft.sections.find(item => item.evidenceVersionIds?.length);
  const assessmentId = 'ASM-viewer-' + randomUUID(), concernId = 'CON-viewer-' + randomUUID();
  // Create only two disposable mutable fixture records in the isolated UI database.
  // No immutable snapshot or user database is changed by this context check.
  execFileSync('python3', ['-c', `import sys
from app.backend.core import Store
s=Store('.local/ui-test.sqlite3')
with s.transaction():
 s.create('Concern',sys.argv[2],'INS-0011',{'title':'Separate viewer concern','status':'investigating','ownerId':'officer','rationale':'Isolated viewer context test','nextReviewDate':'2026-12-23'})
 s.create('Assessment',sys.argv[1],'INS-0011',{'title':'Separate viewer assessment','concernId':sys.argv[2],'period':'2026Q3','assessmentType':'continuing_offsite','approvedVersionId':None,'currentDraftId':None,'activeReviewId':None,'lastSubmittedVersionId':None})
s.close()`, assessmentId, concernId]);
  try {
    await open(page, 'w2', 'INS-0011', { assessment: original.id, concern: original.concernId, section: section.id });
    const preview = page.locator('form[data-form="assessment-section"] .evidence-choice').filter({ has: page.locator('input[value="' + section.evidenceVersionIds[0] + '"]') }).getByRole('button', { name: /Preview/ });
    await preview.click();
    await expect(page.locator('#evidence-content .document-line').first()).toBeVisible();
    const source = await page.locator('#evidence-content').textContent();
    await page.evaluate(hash => { location.hash = hash; }, '/w2?' + new URLSearchParams({ institution: 'INS-0011', period: '2026Q3', assessment: assessmentId, concern: concernId }));
    await expect(page.locator('#screen h1')).toHaveText('Separate viewer assessment');
    await expect(page.locator('.evidence-viewer')).toHaveCount(0);
    await open(page, 'w2', 'INS-0011', { assessment: original.id, concern: original.concernId, section: section.id });
    await expect(page.locator('#evidence-content')).toHaveText(source);
    await page.locator('#open-demo-settings').click();
    await page.locator('#identity').selectOption('reviewer');
    await expect(page.locator('#identity-name')).toContainText('Teresa');
    await expect(page.locator('.evidence-viewer')).toHaveCount(0);
    await page.locator('#open-demo-settings').click();
    await page.locator('#identity').selectOption('officer');
    await expect(page.locator('#identity-name')).toContainText('Lara');
    await expect(page.locator('#evidence-content')).toHaveText(source);
    await page.getByRole('button', { name: 'Close evidence viewer', exact: true }).click();
    await expect(page.locator('.evidence-viewer')).toHaveCount(0);
    const scoped = await page.evaluate(() => Object.entries(sessionStorage).filter(([key]) => key.startsWith('bsp:evidence-viewer:v1:')));
    expect(scoped).toHaveLength(0);
    await page.reload();
    await expect(page.locator('#screen h1')).toBeVisible();
    await expect(page.locator('.evidence-viewer')).toHaveCount(0);
  } finally {
    execFileSync('python3', ['-c', `import sys
from app.backend.core import Store
s=Store('.local/ui-test.sqlite3')
with s.transaction():
 s.conn.execute("DELETE FROM resources WHERE kind='Assessment' AND id=?",(sys.argv[1],))
 s.conn.execute("DELETE FROM resources WHERE kind='Concern' AND id=?",(sys.argv[2],))
s.close()`, assessmentId, concernId]);
  }
});


test('handback offers authorized recipients and displays the exact work manifest before acceptance', async ({ page }) => {
  const institution = 'INS-0011';
  const actionId = 'ACT-transfer-' + randomUUID();
  let handbackId = null;
  await open(page, 'w6', institution, { assessment: 'ASM-INS-0011', concern: 'CON-INS-0011' });
  let d = await workspace(page, institution);
  const assessment = resource(d, 'Assessment', 'ASM-INS-0011');
  const finding = d.resources.Finding.find(item => item.concernId === assessment.concernId && item.approvedVersionId);
  await command(page, 'action.propose', actionId, { concernId: assessment.concernId, findingVersionId: finding.approvedVersionId, terms: 'Transfer this synthetic portfolio evidence follow-up.', deadline: '2026-12-30', requiredItems: [{ id: 'return', label: 'Synthetic portfolio return' }], commitments: [{ id: 'verify-return', label: 'Verify the transferred portfolio return', required: true, deadline: '2026-12-30' }] }, 0, institution);
  try {
    await open(page, 'w6', institution, { assessment: assessment.id, concern: assessment.concernId });
    await page.locator('.conditional-transfer > summary').click();
    await page.getByText('Prepare transfer package', { exact: true }).click();
    const proposal = page.locator('form[data-form="handback-propose"]');
    await expect(proposal.locator('[name=receivingPartyId] option[value=restricted]')).toHaveCount(0);
    await expect(proposal.locator('[name=receivingPartyId] option[value=reviewer]')).toHaveCount(1);
    await proposal.locator('[name=assessmentVersionId]').selectOption(assessment.approvedVersionId);
    await proposal.locator('[name=receivingPartyId]').selectOption('reviewer');
    await proposal.locator('[name=recordsCustodian]').fill('Separate synthetic records custodian');
    await proposal.locator('[name=reviewedManifest]').check();
    await proposal.locator('[name=reason]').fill('Transfer the exact listed synthetic work to the authorized receiving reviewer.');
    const proposed = page.waitForResponse(response => response.url().endsWith('/api/command') && response.request().postDataJSON()?.command === 'handback.propose');
    await proposal.getByRole('button', { name: 'Prepare handback package', exact: true }).click();
    const response = await proposed;
    expect(response.ok()).toBeTruthy();
    const handback = await response.json();
    handbackId = handback.id;
    await expect(page.locator('#main')).not.toHaveAttribute('aria-busy', 'true');
    await page.locator('#open-demo-settings').click();
    await page.locator('#identity').selectOption('reviewer');
    await expect(page.locator('#identity-name')).toContainText('Teresa');
    if (!(await page.locator('.conditional-transfer').evaluate(panel => panel.open))) await page.locator('.conditional-transfer > summary').click();
    const transfer = page.locator('[data-handback-package="' + handbackId + '"]');
    await transfer.locator(':scope > summary').click();
    await expect(transfer.getByRole('heading', { name: 'Exact open-work manifest', exact: true })).toBeVisible();
    const row = transfer.locator('.handback-manifest tbody tr').filter({ hasText: 'Transfer this synthetic portfolio evidence follow-up.' });
    await expect(row).toContainText('Revision 1');
    await expect(row).toContainText('Teresa Villanueva');
    await expect(row).toContainText('Verify the transferred portfolio return');
    await expect(row).toContainText('Unchanged');
    await transfer.locator('.handback-version-details summary').click();
    d = await workspace(page, institution);
    const frozen = resource(d, 'HandbackVersion', handback.versionId);
    await expect(transfer.locator('.handback-version-details')).toContainText(frozen.assessmentVersionId);
    await expect(transfer.locator('.handback-version-details')).toContainText(frozen.assessmentContentHash);
    await expect(transfer).toContainText('Separate synthetic records custodian');
    const accept = transfer.locator('form[data-form="handback-accept"]');
    await accept.locator('[name=reviewedPackage]').check();
    await accept.locator('[name=reason]').fill('Reviewed the exact assessment version, action revision and unverified commitment manifest before accepting ownership.');
    const accepted = page.waitForResponse(response => response.url().endsWith('/api/command') && response.request().postDataJSON()?.command === 'handback.accept');
    await accept.getByRole('button', { name: 'Accept package and open-work ownership', exact: true }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Accept ownership', exact: true }).click();
    expect((await accepted).ok()).toBeTruthy();
    d = await workspace(page, institution);
    expect(resource(d, 'Handback', handbackId).status).toBe('accepted');
    expect(resource(d, 'Action', actionId).ownerId).toBe('reviewer');
  } finally {
    // Remove only this test's mutable records; immutable package/audit history stays intact.
    execFileSync('python3', ['-c', `import sys
from app.backend.core import Store
s=Store('.local/ui-test.sqlite3')
with s.transaction():
 s.conn.execute("DELETE FROM resources WHERE kind='Action' AND id=?",(sys.argv[1],))
 s.conn.execute("DELETE FROM resources WHERE kind='Handback' AND id=?",(sys.argv[2],))
s.close()`, actionId, handbackId || '']);
  }
});
