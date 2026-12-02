import {chromium,expect} from '@playwright/test';
import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
const base=process.env.EDITOR_TEST_URL||'http://localhost:5177';
const out='output/local-companion/feedback-fix';await mkdir(out,{recursive:true});
const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
const errors=[],checks=[];
async function setup(insecure=false,path='/'){
 const context=await browser.newContext({viewport:{width:1440,height:1000},serviceWorkers:'block'});
 const state={installer:0,health:0,jobs:0,tasks:0,offline:false,unauthorized:false,ready:true,active:false,pairGate:null};
 if(insecure)await context.route('http://portal.invalid:5187/**',async route=>{
  const u=new URL(route.request().url());const r=await fetch(base+u.pathname+u.search);await route.fulfill({status:r.status,body:Buffer.from(await r.arrayBuffer()),headers:{'content-type':r.headers.get('content-type')||'application/octet-stream'}});
 });
 await context.route('**/api/**',async route=>{
  const u=new URL(route.request().url());let value;
  if(u.pathname==='/api/runtime')value={mode:'companion',base:'http://127.0.0.1:17877',protocol:1,minimum_version:'1.0.0',latest_version:'1.0.0'};
  else if(u.pathname==='/api/installer'){state.installer++;value={available:true,version:'1.0.'+state.installer,url:'/downloads/test.exe',size:335000000};}
  else {
   assert.equal(u.origin,'http://127.0.0.1:17877','compute requests must never reach portal');
   if(state.offline)return route.abort('connectionrefused');
   if(state.unauthorized)return route.fulfill({status:401,json:{detail:'授权已失效'}});
   if(u.pathname==='/api/config')value={token:'test',asr:true,asr_unavailable:null,max_upload_mb:500,pptx:true};
   else if(u.pathname==='/api/jobs'||u.pathname==='/api/tasks'){
    const rows=state.active?[{id:'a'.repeat(24),kind:'asr',status:'running',stage:'识别中',progress:20,created:1,error:'',result:{}}]:[];
    if(u.pathname==='/api/jobs'){state.jobs++;value=rows;}
    else {state.tasks++;value={items:rows,total:rows.length,page:1,pages:1};}
   }else value=[];
  }
  await route.fulfill({json:value});
 });
 await context.route('http://127.0.0.1:17877/agent/**',async route=>{
  if(state.offline)return route.abort('connectionrefused');
  const p=new URL(route.request().url()).pathname;
  if(p==='/agent/health'){state.health++;return route.fulfill({json:{product:'zhiying-companion',protocol:1,version:'1.0.0'}});}
  if(p==='/agent/pair'){
   if(state.pairGate)await state.pairGate;
   if(route.request().postDataJSON().code!=='123456')return route.fulfill({status:403,json:{detail:'连接码无效或已过期，请重新打开本地连接面板'}});
   return route.fulfill({json:{token:'test-only-token',media_token:'test-only-media'}});
  }
  if(p==='/agent/session')return route.fulfill({json:{media_token:'test-only-media'}});
  if(p==='/agent/capabilities')return route.fulfill({json:{version:'1.0.0',protocol:1,ready:state.ready,checks:[{id:'ffmpeg',name:'FFmpeg 视频引擎',ready:state.ready,detail:state.ready?'已连接':'视频处理暂不可用'},{id:'asr',name:'SenseVoice 中文字幕',ready:true,detail:'就绪'}]}});
  return route.fulfill({json:{ok:true}});
 });
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));
 await page.clock.install();await page.goto((insecure?'http://portal.invalid:5187':base)+path);
 await expect(page.locator('#recheck-companion')).toBeEnabled();
 return {context,page,state};
}
async function connect(page){await page.locator('#pair-code-input').fill('123456');await page.getByRole('button',{name:'连接',exact:true}).click();await expect(page.locator('#compute-title')).not.toBeVisible();}
async function advance(page,ms){await page.clock.runFor(ms);await page.waitForTimeout(100);}
try{
 const {page,state,context}=await setup();
 await expect(page.locator('.compute-panel')).not.toContainText(/本地计算|本地运行环境|本地助手|安装包校验|SHA-256|FFmpeg|SenseVoice|Python/);
 for(const [width,height] of [[1366,768],[1920,1080],[390,844]]){
  await page.setViewportSize({width,height});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'setup has no horizontal overflow');
  await expect(page.locator('#download-companion')).toBeVisible();await expect(page.locator('#open-local-connect')).toBeVisible();
  await page.screenshot({path:out+`/preparation-${width}.png`,fullPage:true});
 }
 await page.setViewportSize({width:1440,height:1000});
 checks.push('preparation copy and responsive layout at 1366, 1920 and 390 pixels');
 let release;state.pairGate=new Promise(r=>release=r);
 await page.locator('#pair-code-input').fill('000000');await page.getByRole('button',{name:'连接',exact:true}).click();
 // Before the fix there is neither a connecting label nor a nearby error.
 await expect(page.getByRole('button',{name:'连接中…',exact:true})).toBeDisabled();
 release();state.pairGate=null;
 await expect(page.locator('#pair-error')).toContainText('连接码无效或已过期');checks.push('invalid PIN has inline error and visible pending state');
 const prior=state.installer;await page.locator('#recheck-companion').click();await expect(page.locator('#recheck-companion')).toBeEnabled();
 assert.ok(state.installer>prior);await expect(page.locator('#compute-last-check')).toContainText('已完成 3 次检测');checks.push('recheck reloads manifest and records completion');
 await connect(page);await expect(page.locator('#empty-stage')).toBeVisible();await expect.poll(()=>state.jobs).toBeGreaterThan(0);
 await page.addInitScript(()=>{window.authFlashes=0;new MutationObserver(()=>{if(document.querySelector('#pair-code-input'))window.authFlashes++;}).observe(document,{subtree:true,childList:true});});
 await page.reload();await expect(page.locator('#empty-stage')).toBeVisible();assert.equal(await page.evaluate(()=>window.authFlashes),0);checks.push('saved authorization restores without flashing setup form');

 const idle=state.jobs;await advance(page,10000);assert.equal(state.jobs,idle,'no 1.8s polling while idle');
 await advance(page,21000);assert.equal(state.jobs,idle+1,'idle interval refreshes at 30 seconds');
 state.active=true;await page.evaluate(()=>window.dispatchEvent(new Event('zhiying-jobs-changed')));await expect.poll(()=>state.jobs).toBeGreaterThan(idle);
 const running=state.jobs;await advance(page,2100);assert.ok(state.jobs>running,'active task refreshes in 2s');checks.push('idle polling 30s; active polling 2s; submission triggers refresh');
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'));});
 const hidden=state.jobs;await advance(page,31000);assert.equal(state.jobs,hidden);checks.push('hidden page pauses polling');
 state.offline=true;await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'));});
 await expect(page.locator('#compute-status')).toContainText('连接已中断');const lost=state.jobs;await advance(page,61000);assert.equal(state.jobs,lost);checks.push('disconnect pauses requests and preserves mounted editor');
 await page.locator('#pair-code-input').fill('123456');await page.getByRole('button',{name:'连接',exact:true}).click();await expect(page.locator('#pair-error')).toContainText('无法连接剪辑服务');
 state.offline=false;state.active=false;state.ready=false;await page.locator('#recheck-companion').click();await expect(page.locator('.compute-checks')).toContainText('视频处理暂不可用');
 state.ready=true;await page.locator('#recheck-companion').click();await expect(page.locator('#compute-status')).toContainText('已连接');await expect(page.locator('.compute-checks')).not.toContainText('视频处理暂不可用');
 await expect(page.locator('.compute-panel')).not.toContainText(/本地计算|本地运行环境|本地助手|安装包校验|SHA-256|FFmpeg|SenseVoice|Python/);
 await expect(page.locator('.compute-install-grid')).toHaveCount(0);
 for(const [width,height] of [[1366,768],[1920,1080],[390,844]]){
  await page.setViewportSize({width,height});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'ready panel has no horizontal overflow');
  await page.screenshot({path:out+`/ready-${width}.png`,fullPage:true});
 }
 await page.setViewportSize({width:1440,height:1000});
 await page.screenshot({path:out+'/rechecked.png',fullPage:true});checks.push('recheck replaces stale dependencies and restores connection');await context.close();
 const http=await setup(true);assert.equal(await http.page.evaluate(()=>isSecureContext),false);
 await expect(http.page.locator('#compute-status')).toContainText('HTTPS');await http.page.locator('#pair-code-input').fill('123456');await http.page.getByRole('button',{name:'连接',exact:true}).click();await expect(http.page.locator('#pair-error')).toContainText('HTTPS');
 assert.equal(http.state.health,0,'insecure context fails early without loopback requests');await advance(http.page,61000);assert.equal(http.state.jobs,0);
 await http.page.screenshot({path:out+'/http-guidance.png',fullPage:true});checks.push('HTTP LAN origin explains secure-context blocker; no job requests');await http.context.close();
 const tasks=await setup(false,'/tasks');await connect(tasks.page);await expect.poll(()=>tasks.state.tasks).toBeGreaterThan(0);const before=tasks.state.tasks;await advance(tasks.page,10000);assert.equal(tasks.state.tasks,before);
 tasks.state.unauthorized=true;await advance(tasks.page,31000);await expect(tasks.page.locator('#compute-status')).toContainText('授权失效');const unauthorized=tasks.state.tasks;await advance(tasks.page,61000);assert.equal(tasks.state.tasks,unauthorized);checks.push('task page idle throttling and 401 suspension');await tasks.context.close();
 assert.deepEqual(errors,[]);await writeFile(out+'/verification.json',JSON.stringify({status:'passed',checks,errors,scope:'Browser regression with mocked companion responses; no user media mutated'},null,2));console.log('FEEDBACK_FIX_PASSED',checks);
}finally{await browser.close();}
