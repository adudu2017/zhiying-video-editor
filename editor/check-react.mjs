import { editorPython } from "./python.mjs";
// Real production React build, isolated backend/data and an independent Chrome profile.
import {chromium,expect} from '@playwright/test';
import {spawn} from 'node:child_process';
import {createServer} from 'node:net';
import {mkdtemp,mkdir,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
const socket=createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
const folder=await mkdtemp(path.join(tmpdir(),'zhiying-react-')),base=`http://127.0.0.1:${port}`;
const proc=spawn(editorPython(),['-m','uvicorn','editor.server:app','--host','127.0.0.1','--port',String(port)],{env:{...process.env,EDITOR_DATA:folder,APP_DATA:path.join(folder,'platform')},windowsHide:true,stdio:'pipe'});let logs='';proc.stderr.on('data',b=>logs+=b);
const wait=async(fn,label,limit=300)=>{for(let i=0;i<limit;i++){if(await fn())return;await new Promise(r=>setTimeout(r,100));}throw Error('Timeout '+label+'\n'+logs.slice(-3000));};
let browser,page,dev;const errors=[];const output=path.resolve('output/react-migration');await mkdir(output,{recursive:true});
try{
 await wait(async()=>{try{return (await fetch(base+'/healthz')).ok;}catch{return false;}},'server');
 const config=await (await fetch(base+'/api/config')).json();
 const api=async(url,body,method)=>{const response=await fetch(base+'/api'+url,{method:method||(body?'POST':'GET'),headers:{'Content-Type':'application/json','X-Editor-Token':config.token},body:body?JSON.stringify(body):undefined});assert.ok(response.ok,await response.clone().text());return response.json();};
 const task=await api('/jobs',{kind:'demo'});await wait(async()=>{const row=(await api('/jobs')).find(j=>j.id===task.id);if(row.status==='failed')throw Error(row.error);return row.status==='done';},'demo');
 const initial=await api('/assets');
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 page=await browser.newPage({viewport:{width:1366,height:768}});page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base);await expect(page.locator('[data-add]')).toHaveCount(2);
 assert.equal(await page.locator('script[type="module"]').getAttribute('src').then(s=>s.startsWith('/editor-assets/')),true,'production Vite entry');
 await expect(page.locator('#empty-stage')).toBeVisible();
 for(const width of [1366,1920]){await page.setViewportSize({width,height:width===1920?1080:768});const geometry=await page.evaluate(()=>{const stage=document.querySelector('.stage').getBoundingClientRect();return {vw:innerWidth,width:document.documentElement.scrollWidth,height:innerHeight,panel:document.querySelector('.preview-panel').getBoundingClientRect().height,children:[...document.querySelectorAll('.empty-stage>*')].map(el=>{const r=el.getBoundingClientRect();return r.top>=stage.top&&r.bottom<=stage.bottom&&r.left>=stage.left&&r.right<=stage.right;})};});assert.ok(geometry.width<=geometry.vw+1);assert.ok(geometry.panel<geometry.height);assert.ok(geometry.children.every(Boolean));}
 await page.setViewportSize({width:1366,height:768});await page.waitForFunction(()=>[...document.querySelectorAll('.asset-art img')].every(img=>img.complete&&img.naturalWidth>0));await page.screenshot({path:path.join(output,'empty-laptop.png'),fullPage:true});
 await page.locator('[data-add]').first().click();await expect(page.locator('.clip')).toHaveCount(1);
 await page.locator('.subtitle-chip').first().click();await expect(page.locator('#caption-list textarea')).toHaveCount(2);
 const box=page.locator('#caption-list textarea').first();await box.fill('React 迁移后保留人工校对字幕');await expect(page.locator('#save-state')).toHaveText('已保存');
 assert.equal(await box.evaluate(el=>document.activeElement===el),true,'React updates keep input focus');
 await box.press('Tab');await page.locator('#undo').click();await expect(box).not.toHaveValue('React 迁移后保留人工校对字幕');await page.locator('#redo').click();await expect(box).toHaveValue('React 迁移后保留人工校对字幕');
 await page.locator('#caption-replace').click();await page.locator('#replace-find').fill('React');await page.locator('#replace-with').fill('新版');await page.locator('#replace-all').click();await expect(box).toHaveValue('新版 迁移后保留人工校对字幕');await page.locator('#undo').click();await expect(box).toHaveValue('React 迁移后保留人工校对字幕');
 await page.locator('#caption-search').fill('不存在的字幕');await expect(page.locator('#caption-list textarea')).toHaveCount(0);await page.locator('#caption-search').fill('');await expect(page.locator('#caption-list textarea')).toHaveCount(2);
 const setNumber=async(id,value)=>{await page.locator('#'+id).fill(value);await page.locator('#'+id).press('Tab');};
 await setNumber('clip-start','6');await setNumber('clip-end','9');await expect(page.locator('#caption-list')).not.toContainText('React 迁移后保留人工校对字幕');await expect(page.locator('#save-state')).toHaveText('已保存');const croppedUrl=page.url();
 await page.reload();await expect(page.locator('#clip-start')).toHaveValue('6');await setNumber('clip-start','0');await setNumber('clip-end','12');await page.locator('[data-tab="captions"]').click();await expect(page.locator('#caption-list textarea').first()).toHaveValue('React 迁移后保留人工校对字幕');
 await page.locator('[data-tab="assets"]').click();
 let handle=await page.locator('.clip.selected [data-edge="end"]').boundingBox();await page.mouse.move(handle.x+handle.width/2,handle.y+handle.height/2);await page.mouse.down();await page.mouse.move(handle.x-50,handle.y+handle.height/2);await page.mouse.up();await expect(page.locator('#clip-end')).not.toHaveValue('12');await page.locator('#undo').click();await expect(page.locator('#clip-end')).toHaveValue('12');
 await page.locator('#seek').evaluate(el=>{el.value='3';el.dispatchEvent(new Event('input',{bubbles:true}));});
 // Native slider keyboard events exercise React's controlled onChange.
 await page.locator('#playhead').focus();await page.keyboard.press('Home');await page.keyboard.press('Shift+ArrowRight');await page.keyboard.press('Shift+ArrowRight');await page.keyboard.press('Shift+ArrowRight');await expect(page.locator('#seek')).toHaveValue('3');
 await page.locator('#split').click();await expect(page.locator('.clip')).toHaveCount(2);await page.locator('#duplicate').click();await expect(page.locator('.clip')).toHaveCount(3);await page.locator('#remove-clip').click();await expect(page.locator('.clip')).toHaveCount(2);
 // A failed save must block navigation and keep the user's edit available for retry.
 await expect(page.locator('#save-state')).toHaveText('已保存');
 await page.route('**/api/projects/*',async route=>{if(route.request().method()==='PUT')await route.fulfill({status:409,contentType:'application/json',body:JSON.stringify({detail:'模拟保存冲突'})});else await route.continue();});
 await page.locator('#project-name').fill('冲突草稿');await page.locator('#project-name').press('Tab');await expect(page.locator('#save-state')).toHaveText('保存失败 · 点击重试');await page.locator('#open-project').click();await expect(page.locator('#toast')).toContainText('保存冲突');assert.ok(!page.url().includes('/drafts'));await page.unroute('**/api/projects/*');await page.locator('#save-state').click();await expect(page.locator('#save-state')).toHaveText('已保存');
 await page.locator('#project-name').fill('React 全流程验收');await page.locator('#project-name').press('Tab');await expect(page.locator('#save-state')).toHaveText('已保存');
 await page.screenshot({path:path.join(output,'timeline-laptop.png'),fullPage:true});
 await page.locator('#export').click();await page.locator('#confirm-export').click();await expect(page.locator('#dialog-title')).toHaveText('导出任务已提交');
 let rendered;await wait(async()=>{const job=(await api('/jobs')).find(j=>j.kind==='export');if(job?.status==='failed')throw Error(job.error);if(job?.status==='done'){rendered=job;return true;}},'real FFmpeg export',1200);
 await page.goto(base+'/library');await expect(page.locator('.output-card')).toHaveCount(1);await page.locator('[data-play]').click();await expect(page.locator('dialog video')).toBeVisible();await page.locator('#close-dialog').click();await page.locator('[data-publish]').click();await page.locator('#publish-category').fill('React 验收');await page.locator('#publish-confirm').click();await expect(page.locator('.pill.published')).toHaveText('已发布');assert.equal((await api('/platform/assets')).length,1);
 await page.locator('[data-unpublish]').click();await page.locator('#confirm-no').click();await expect(page.locator('.pill.published')).toBeVisible();await page.locator('[data-unpublish]').click();await page.locator('#confirm-yes').click();await expect(page.locator('.output-title .pill')).toHaveText('待发布');assert.equal((await api('/platform/assets')).length,0);
 await page.locator('[data-edit]').click();await expect(page.locator('#project-name')).toHaveValue(/再编辑/);assert.notEqual(page.url(),croppedUrl);
 await page.goto(base+'/drafts');await expect(page.locator('.output-card')).toHaveCount(2);await page.locator('[data-delete]').first().click();await page.locator('#confirm-yes').click();await expect(page.locator('.output-card')).toHaveCount(1);
 await page.goto(base+'/library');await page.locator('[data-delete]').click();await page.locator('#confirm-yes').click();await expect(page.locator('.output-card')).toHaveCount(0);
 await page.goto(base+'/tasks');await expect(page.locator('.task-card')).not.toHaveCount(0);await page.locator('[data-status="done"]').click();await expect(page.locator('#output-count')).not.toHaveText('正在加载…');
 await page.goto(croppedUrl);await expect(page.locator('#project-name')).toHaveValue('React 全流程验收');await page.locator('#new-project').click();await expect(page.locator('.clip')).toHaveCount(0);
 const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jK3sAAAAASUVORK5CYII=','base64');
 await page.locator('#asset-upload').setInputFiles({name:'React 图片.png',mimeType:'image/png',buffer:png});await expect(page.locator('#add-imported')).toBeVisible();await page.locator('#add-imported').click();await page.locator('[data-tab="captions"]').click();await expect(page.locator('#asr')).toBeDisabled();await expect(page.locator('#asr-state')).toContainText('没有音轨');
 await page.locator('#subtitle-upload').setInputFiles({name:'测试.srt',mimeType:'text/plain',buffer:Buffer.from('1\n00:00:00,000 --> 00:00:02,000\nReact 导入字幕\n')});await expect(page.locator('#caption-list textarea')).toHaveValue('React 导入字幕');
 await page.setViewportSize({width:1920,height:1080});await page.screenshot({path:path.join(output,'captions-desktop.png'),fullPage:true});
 // Real local AI audio pipeline plus explicit application and failure guidance.
 if(config.asr){
  await expect(page.locator('#save-state')).toHaveText('已保存');
  const speech=await api('/jobs',{kind:'tts',text:'欢迎参加企业培训。今天我们学习项目管理的基本方法。首先需要明确项目目标，然后制定详细计划。完成工作以后，请认真检查结果，并及时总结经验。'});let voice;
  await wait(async()=>{const j=(await api('/jobs')).find(j=>j.id===speech.id);if(j.status==='failed')throw Error(j.error);if(j.status==='done'){voice=j.result.asset;return true;}},'test narration',1200);
  await page.reload();await expect(page.locator('#project-name')).toBeVisible();await page.locator('#new-project').click();await expect(page.locator('.clip')).toHaveCount(0);await page.locator(`[data-add="${voice.id}"]`).click();await page.locator('[data-tab="captions"]').click();
  await page.route('**/api/jobs',async route=>{if(route.request().method()==='POST')await route.fulfill({status:429,contentType:'application/json',body:JSON.stringify({detail:'任务队列已满，请等待后再提交'})});else await route.continue();});
  await page.locator('#asr').click();await expect(page.locator('#asr-failures')).toContainText('队列已满');await expect(page.locator('#asr-retry')).toBeEnabled();await page.unroute('**/api/jobs');
  await page.locator('#asr-retry').click();await expect(page.locator('#asr')).toBeDisabled();
  await wait(async()=>{const j=(await api('/jobs')).find(j=>j.kind==='asr');if(j?.status==='failed')throw Error(j.error);return j?.status==='done';},'actual local ASR',2400);
  await expect(page.locator('#asr-status-title')).toHaveText('识别成功，可以应用字幕',{timeout:15000});await page.locator('#apply-asr').click();await expect(page.locator('#asr-status-title')).toHaveText('字幕已应用');await expect(page.locator('#caption-list textarea').first()).not.toHaveValue('');
  await page.screenshot({path:path.join(output,'asr-success.png'),fullPage:true});await expect(page.locator('#save-state')).toHaveText('已保存');
  await page.locator('#export').click();await page.locator('#export-format').selectOption('audio_export');await page.locator('#confirm-export').click();
  await wait(async()=>{const j=(await api('/jobs')).find(j=>j.kind==='audio_export');if(j?.status==='failed')throw Error(j.error);return j?.status==='done';},'MP3 export',1200);
 }
 // The same renderer must retain legacy data without exposing destructive editing.
 const legacy={...(await api('/projects'))[0].project,name:'历史高级效果',watermark:'历史水印'};
 const legacyRow=await api('/projects',legacy);await page.goto(base+'/?project='+legacyRow.id);await expect(page.locator('#legacy-banner')).toBeVisible();await expect(page.locator('#export')).toBeDisabled();await expect(page.locator('#clip-fields')).toHaveAttribute('disabled','');await expect(page.locator('#clip-start')).toBeDisabled();assert.equal((await api('/projects/'+legacyRow.id)).revision,1);
 // Development proxy must support API writes with the backend's Origin guard intact.
 const devSocket=createServer();await new Promise(r=>devSocket.listen(0,'127.0.0.1',r));const devPort=devSocket.address().port;await new Promise(r=>devSocket.close(r));const devBase=`http://127.0.0.1:${devPort}`;
 dev=spawn(process.execPath,['node_modules/vite/bin/vite.js','--config','editor/frontend/vite.config.ts','--port',String(devPort)],{env:{...process.env,EDITOR_API_TARGET:base},windowsHide:true,stdio:'pipe'});dev.stderr.on('data',b=>logs+=b);
 await wait(async()=>{try{return (await fetch(devBase)).ok;}catch{return false;}},'Vite development server');await page.goto(devBase);await expect(page.locator('[data-add]').first()).toBeVisible();await page.locator('[data-add]').first().click();await expect(page.locator('#save-state')).toHaveText('已保存');assert.ok(page.url().includes('?project='));
 assert.deepEqual(errors,[],'no browser runtime errors');
 await writeFile(path.join(output,'verification.json'),JSON.stringify({status:'passed',data:folder,checks:['Vite production entry','React focused subtitle edits and undo','trim/save/reload/restore captions','pointer trim','playhead keyboard seek','split/copy/delete','real FFmpeg export','preview/publish/unpublish','secondary edit','draft/output deletion','task route','image and SRT import','ASR failure guidance and real local recognition','MP3 export','legacy readonly','save-conflict recovery','search/replace','responsive empty state','Vite dev proxy POST'],errors,rendered:rendered.id,sourceAssets:initial.length},null,2));
 console.log('PASS React production E2E: editing, subtitles, preview, real export, publication, collections, imports and legacy readonly');
}catch(error){if(page){await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}).catch(()=>{});await writeFile(path.join(output,'failure.html'),await page.content()).catch(()=>{});}console.error('Browser errors:',errors);throw error;}
finally{await browser?.close();dev?.kill();proc.kill();}
