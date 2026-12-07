import {test,expect} from '@playwright/test';
const port=process.env.BSP_ASSISTANT_UI_PORT||8782;
test('action preparation requires officer adoption before a separate action proposal',async({page})=>{
 await page.goto(`http://127.0.0.1:${port}/app/#/w6?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007&concern=CON-INS-0007&compose=action`);
 await expect(page.locator('#screen[data-screen=w6]')).toBeVisible();
 const request=page.locator('[data-form=action-ai-request]');await request.locator('[name=sectionId]').selectOption({index:1});await request.locator('[name=evidenceVersionIds]').first().check();await request.locator('[name=instructions]').fill('Prepare an evidence-linked action proposal for officer review.');expect(await request.evaluate(f=>f.checkValidity())).toBeTruthy();const saved=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST');await request.getByRole('button').click();const result=await saved;expect(result.status(),await result.text()).toBe(200);
 await expect(page).toHaveURL(/actionAssistantRun=ACTRUN/);await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');const edit=page.locator('[data-form=action-ai-edit]');await expect(edit).toBeVisible({timeout:20000});await expect(page.locator('#screen')).toContainText('Automated test provider');
 await edit.locator('textarea').fill('Request updated documentation and independently verify the institution’s completion claim against the selected evidence.');const edited=page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().postDataJSON()?.command==='actionAssistant.edit');await edit.getByRole('button').click();expect((await edited).status()).toBe(200);await expect(page.locator('main')).not.toHaveAttribute('aria-busy','true');
 await expect(edit.locator('textarea')).toHaveValue(/Request updated documentation/);
 const accept=page.locator('[data-form=action-ai-accept]');await accept.locator('input').check();await accept.getByRole('button').click();await page.getByRole('button',{name:'Copy reviewed wording to action form'}).click();
 const form=page.locator('[data-form=action-propose]');await expect(form.locator('[name=terms]')).toHaveValue(/Request updated documentation/);await expect(form.locator('[name=assistantDecisionId]')).toHaveValue(/ACTDEC/);
 await expect(form.locator('[name=deadline]')).toHaveValue('');await expect(form.locator('[name=commitments]')).toHaveValue('');
 // Copying a reviewed draft cannot issue or authorize an action.
 const r=await page.request.get(`http://127.0.0.1:${port}/api/workspace?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007`);const d=await r.json();const runs=d.actionAssistant.runs;expect(runs.at(-1).status).toBe('accepted');expect(d.resources.Action.filter(a=>a.preparation?.runId===runs.at(-1).id)).toEqual([]);
});
