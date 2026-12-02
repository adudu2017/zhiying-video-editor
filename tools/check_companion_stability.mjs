import {chromium,expect} from '@playwright/test';
import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
const base=process.env.EDITOR_TEST_URL||'http://localhost:5177';
const out='output/local-companion/stability';await mkdir(out,{recursive:true});
const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
const errors=[],checks=[];
async function setup(insecure=false,path='/'){
 const context=await browser.newContext({viewport:{width:1440,height:1000},serviceWorkers:'block'});
 const state={installer:0,health:0,jobs:0,tasks:0,offline:false,unauthorized:false,ready:true,active:false,pairGate:null,version:'1.1.0',protocol:1,sessions:0,caps:0,outputs:0,media:'test-only-media'};
 if(insecure)await context.route('http://portal.invalid:5187/**',async route=>{
  const u=new URL(route.request().url());const r=await fetch(base+u.pathname+u.search);await route.fulfill({status:r.status,body:Buffer.from(await r.arrayBuffer()),headers:{'content-type':r.headers.get('content-type')||'application/octet-stream'}});
 });
 await context.route('**/api/**',async route=>{
  const u=new URL(route.request().url());let value;
  if(u.pathname==='/api/runtime')value={mode:'companion',base:'http://127.0.0.1:17877',protocol:1,minimum_version:'1.1.0',latest_version:'1.1.2'};
  else if(u.pathname==='/api/installer'){state.installer++;value={available:true,version:'1.1.2',url:'/downloads/test.exe',size:335000000};}
  else {
   assert.equal(u.origin,'http://127.0.0.1:17877','compute requests must never reach portal');
   if(state.offline)return route.abort('connectionrefused');
   if(state.unauthorized)return route.fulfill({status:401,json:{detail:'授权已失效'}});
   if(u.pathname==='/api/outputs'){state.outputs++;value={items:[],pages:1,total:0,page:1};}
   else if(u.pathname==='/api/config')value={token:'test',asr:true,asr_unavailable:null,max_upload_mb:500,pptx:true};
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
  if(p==='/agent/health'){state.health++;return route.fulfill({json:{product:'zhiying-companion',protocol:state.protocol,version:state.version}});}
  if(p==='/agent/pair'){
   if(state.pairGate)await state.pairGate;
   if(route.request().postDataJSON().code!=='123456')return route.fulfill({status:403,json:{detail:'连接码无效或已过期，请重新打开本地连接面板'}});
   return route.fulfill({json:{token:'test-only-token',media_token:'test-only-media'}});
  }
  if(p==='/agent/session'){state.sessions++;if(state.unauthorized)return route.fulfill({status:401,json:{detail:'授权已失效'}});return route.fulfill({json:{media_token:state.media}});}
  if(p==='/agent/capabilities'){state.caps++;return route.fulfill({json:{version:state.version,protocol:state.protocol,ready:state.ready,checks:[{id:'ffmpeg',name:'FFmpeg 视频引擎',ready:state.ready,detail:state.ready?'已连接':'视频处理暂不可用'},{id:'asr',name:'SenseVoice 中文字幕',ready:true,detail:'就绪'}]}});}
  return route.fulfill({json:{ok:true}});
 });
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));
 await page.clock.install();await page.goto((insecure?'http://portal.invalid:5187':base)+path);
 await expect(page.locator('#recheck-companion')).toBeEnabled();
 return {context,page,state};
}
async function connect(page){await page.locator('#pair-code-input').fill('123456');await page.getByRole('button',{name:'连接',exact:true}).click();await expect(page.locator('#compute-title')).not.toBeVisible();}
async function advance(page,ms){await page.clock.runFor(ms);await page.waitForTimeout(100);}

try {
 const {page,state,context}=await setup();
 await connect(page);await expect(page.locator('#empty-stage')).toBeVisible();
 checks.push('portal 1.1.2 accepts installed 1.1.0 (same protocol)');
 await page.evaluate(()=>{window.workbenchSentinel='keep-unsaved-state';});
 const initialCaps=state.caps,initialHealth=state.health;
 await advance(page,61000);
 assert.ok(state.health>initialHealth);assert.equal(state.caps,initialCaps,'heartbeat does not rerun capabilities every minute');
 await page.locator('.compute-indicator').click();await advance(page,61000);
 await expect(page.locator('#compute-title')).toBeVisible();
 await page.getByRole('button',{name:'返回工作台'}).click();
 checks.push('lightweight heartbeat and manually opened status panel remains open');
 state.offline=true;await page.evaluate(()=>window.dispatchEvent(new Event('zhiying-compute-error')));
 await advance(page,1100);await advance(page,2100);
 await expect(page.locator('#compute-status')).toContainText('无需重复下载安装兼容版本');
 const installedDownloads=state.installer,oldJobs=state.jobs;
 state.offline=false;await advance(page,4100);
 await expect(page.locator('#compute-title')).not.toBeVisible();
 assert.equal(await page.evaluate(()=>window.workbenchSentinel),'keep-unsaved-state');
 assert.equal(state.installer,installedDownloads,'reconnect does not download or fetch installer');
 await expect.poll(()=>state.jobs).toBeGreaterThan(oldJobs);
 checks.push('component interruption reconnects automatically without remount, pairing or installer download');
 const before=state.health;
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'));});
 await advance(page,120000);assert.equal(state.health,before);
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:false});document.dispatchEvent(new Event('visibilitychange'));});
 await advance(page,1100);assert.ok(state.health>before);
 checks.push('hidden tab suspends connection probes; visibility resumes');
 await page.addInitScript(()=>{window.authFlashes=0;new MutationObserver(()=>{if(document.querySelector('#pair-code-input'))window.authFlashes++;}).observe(document,{subtree:true,childList:true});});
 await page.reload();await expect(page.locator('#empty-stage')).toBeVisible();assert.equal(await page.evaluate(()=>window.authFlashes),0);
 checks.push('reopening website restores saved authorization without form flash');
 state.version='1.1.3';await page.evaluate(()=>window.dispatchEvent(new Event('focus')));await advance(page,1100);
 await page.locator('.compute-indicator').click();await expect(page.locator('#compute-status')).toContainText('已连接');
 await expect(page.locator('.compute-update')).toHaveCount(0);await page.getByRole('button',{name:'返回工作台'}).click();
 checks.push('newer compatible component works with older portal; no downgrade recommendation');
 state.protocol=2;await page.evaluate(()=>window.dispatchEvent(new Event('focus')));await advance(page,1100);await advance(page,2100);
 await expect(page.locator('#compute-title')).toBeVisible();
 state.protocol=1;await page.evaluate(()=>window.dispatchEvent(new Event('focus')));await advance(page,1100);await expect(page.locator('#compute-title')).not.toBeVisible();
 checks.push('incompatible protocol cannot enter editor until compatible component returns');
 state.unauthorized=true;await page.evaluate(()=>window.dispatchEvent(new Event('zhiying-compute-error')));await advance(page,1100);
 await expect(page.locator('#pair-code-input')).toBeVisible();
 assert.equal(await page.evaluate(()=>localStorage.getItem('zhiying-local-companion-v1')),null);
 const revoked=state.sessions;await advance(page,120000);assert.equal(state.sessions,revoked);
 checks.push('revoked authorization stops automatic retries; installation is remembered');
 const library=await setup(false,'/library');await connect(library.page);await expect.poll(()=>library.state.outputs).toBeGreaterThan(0);const count=library.state.outputs;library.state.media='renewed-media';await library.page.clock.fastForward(13*3600000);await expect.poll(()=>library.state.outputs).toBeGreaterThan(count);await library.context.close();
 checks.push('media ticket renewal refreshes library without page reload');
 assert.deepEqual(errors,[]);
 await writeFile(out+'/verification.json',JSON.stringify({status:'passed',checks,scope:'Production browser build with deterministic network failures and protocol versions; actual reboot not simulated by browser'},null,2));
 console.log('STABILITY_PASSED',checks);await context.close();
}finally{await browser.close();}
