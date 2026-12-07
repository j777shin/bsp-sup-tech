/** Capture service-command evaluation checkpoints without changing their databases.
 * Requires npm ci and Chrome or Playwright Chromium. No external browser target.
 */
import {chromium} from '@playwright/test';
import {spawn} from 'node:child_process';
import {copyFileSync,existsSync,mkdirSync,mkdtempSync,rmSync} from 'node:fs';
import net from 'node:net';
import path from 'node:path';

const root=process.cwd(),source=path.resolve(process.argv[2]||'.local/evaluation-visual'),output=path.resolve(process.argv[3]||'.local/pr2-checkpoint-screenshots');
for(const target of [source,output])if(path.relative(root,target).startsWith('..')||target===root)throw new Error('Use workspace-local checkpoint and screenshot directories.');
const stages=[['01-submitted-review','review','w5','reviewer'],['02-approved-ram','approved-ram','w2','officer'],['03-partial-follow-up','partial-follow-up','w6','reviewer'],['04-verified-follow-up','verified-follow-up','w6','reviewer']];
for(const [name] of stages)if(!existsSync(path.join(source,name+'.sqlite3')))throw new Error('Missing evaluation checkpoint: '+name);
mkdirSync(output,{recursive:true});mkdirSync('.local',{recursive:true});
const temporary=mkdtempSync(path.join(root,'.local/capture-pr2-'));
const chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser=await chromium.launch(existsSync(chrome)?{executablePath:chrome}:{});
const port=()=>new Promise((resolve,reject)=>{const listener=net.createServer();listener.on('error',reject);listener.listen(0,'127.0.0.1',()=>{const value=listener.address().port;listener.close(()=>resolve(value));});});
const screenshot=async(page,name)=>{await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));await page.screenshot({path:path.join(output,name+'.png')});};
const scrollTo=async(page,selector,offset=18)=>page.locator(selector).evaluate((element,offset)=>{const main=document.querySelector('#main');main.scrollTop+=element.getBoundingClientRect().top-main.getBoundingClientRect().top-offset;},offset);
try{
 for(const [db,name,screen,identity] of stages){
  const database=path.join(temporary,db+'.sqlite3');copyFileSync(path.join(source,db+'.sqlite3'),database);
  const chosenPort=await port(),base='http://127.0.0.1:'+chosenPort;
  const server=spawn('python3',['app/serve.py',String(chosenPort),'--demo','--assistant-mode','demo','--database',database,'--session-cookie-name','bsp_capture'+chosenPort],{stdio:'ignore'});
  let wide,narrow;
  try{
   let ready=false;
   for(let attempt=0;attempt<50;attempt++){
    if(server.exitCode!==null)throw new Error('Local capture service exited before startup.');
    try{if((await fetch(base+'/app/')).ok){ready=true;break;}}catch{}
    await new Promise(resolve=>setTimeout(resolve,100));
   }
   if(!ready)throw new Error('Local capture service did not start.');
   const open=async(width)=>{
    const context=await browser.newContext({viewport:{width,height:768}}),page=await context.newPage();
    const session=await page.request.post(base+'/api/session',{data:{identity}});if(!session.ok())throw new Error(await session.text());
    const response=await page.request.get(base+'/api/workspace?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007');if(!response.ok())throw new Error(await response.text());
    const data=await response.json(),assessment=data.resources.Assessment.find(item=>item.id==='ASM-INS-0007');
    const extra=screen==='w5'?{review:assessment.activeReviewId}:screen==='w2'?{view:'approved'}:{action:'ACT-evaluation-credit-follow-up'};
    if(screen==='w5'&&!extra.review)throw new Error('The submitted checkpoint has no active exact review.');
    await page.goto(base+'/app/#/'+screen+'?'+new URLSearchParams({institution:'INS-0007',period:'2026Q3',assessment:assessment.id,...extra}));
    await page.locator('#screen[data-screen='+screen+']').waitFor();
    await page.locator('.brand img').evaluate(img=>img.complete?Promise.resolve():new Promise(resolve=>img.onload=resolve));
    if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw new Error('Horizontal page overflow at '+width+'px.');
    return {context,page};
   };
   wide=await open(1366);await screenshot(wide.page,name+'-1366');
   if(screen==='w5'){await scrollTo(wide.page,'.review-comparison');await screenshot(wide.page,'exact-review-comparison-1366');}
   if(screen==='w2'){await scrollTo(wide.page,'.assessment-matrix',40);await screenshot(wide.page,'approved-matrix-1366');}
   if(screen==='w6'){
    await scrollTo(wide.page,'.coverage-strip',55);await screenshot(wide.page,name+'-coverage-1366');
    if(name==='verified-follow-up'){const history=wide.page.getByText('History and approved extensions',{exact:true});await history.click();await history.scrollIntoViewIfNeeded();await screenshot(wide.page,'verified-follow-up-audit-1366');}
   }
   narrow=await open(683);await screenshot(narrow.page,name+'-683');
   console.log(name+': 1366px and 683px, logo loaded, no page overflow');
  }finally{
   await wide?.context.close();await narrow?.context.close();
   const stopped=new Promise(resolve=>server.once('exit',resolve));server.kill('SIGTERM');if(server.exitCode===null)await stopped;
  }
 }
}finally{await browser.close();rmSync(temporary,{recursive:true,force:true});}
