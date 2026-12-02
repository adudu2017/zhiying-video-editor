// Isolated API + production UI regression; never writes to the user's workspace data.
import {editorPython} from './python.mjs';
import {chromium,expect} from '@playwright/test';
import {spawn} from 'node:child_process';
import {createServer} from 'node:net';
import {mkdtemp,mkdir,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import {emptyProject,makeClip,uid} from './static/core.js';
const socket=createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
const data=await mkdtemp(path.join(tmpdir(),'zhiying-subtitle-')),base=`http://127.0.0.1:${port}`;
const proc=spawn(editorPython(),['-m','uvicorn','editor.server:app','--port',String(port)],{env:{...process.env,EDITOR_DATA:data,APP_DATA:path.join(data,'platform')},windowsHide:true,stdio:'pipe'});
let logs='';proc.stderr.on('data',b=>logs+=b);
const wait=async(fn)=>{for(let i=0;i<400;i++){if(await fn())return;await new Promise(r=>setTimeout(r,100));}throw Error('Timeout\n'+logs.slice(-2000));};
const output=path.resolve('output/subtitle-ux');await mkdir(output,{recursive:true});let browser,page;const errors=[];
try {
 await wait(async()=>{try{return(await fetch(base+'/healthz')).ok;}catch{return false;}});
 const config=await(await fetch(base+'/api/config')).json();
 const api=async(url,body)=>{const response=await fetch(base+'/api'+url,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-Editor-Token':config.token},body:body?JSON.stringify(body):undefined});assert.ok(response.ok,await response.clone().text());return response.json();};
 const demo=await api('/jobs',{kind:'demo'});await wait(async()=>(await api('/jobs/'+demo.id)).status==='done');
 const assets=await api('/assets'),asset=assets.find(a=>a.transcript?.length);
 const clips=Array.from({length:20},()=>makeClip(asset));
 const project={...emptyProject(),name:'字幕交互验收',watermark:'',clips,subtitles:[{id:uid(),start:.2,end:2,text:'臺灣企業培訓課程'},{id:uid(),start:190,end:192,text:'學習計劃與軟體'}],caption_memory:null};
 const record=await api('/projects',project);
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 page=await browser.newPage({viewport:{width:1920,height:1080}});page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base+'/?project='+record.id);await page.locator('[data-tab="captions"]').click();
 await page.locator('#caption-tools summary').first().click();
 await expect(page.locator('#apply-asr')).toHaveClass('primary');await expect(page.locator('#asr')).not.toHaveClass(/primary/);
 await expect(page.locator('.asr-preview-list li')).toHaveCount(3);
 await page.locator('#asr-preview-expand').click();await expect(page.locator('.asr-preview-list li')).toHaveCount(10);
 for(const width of [1366,1920]){
   await page.setViewportSize({width,height:width===1920?1080:768});
   assert.ok(await page.locator('.asr-preview-time').first().evaluate(el=>{
     const label=el.querySelector('span').getBoundingClientRect(),button=el.querySelector('button').getBoundingClientRect(),box=el.getBoundingClientRect();
     return label.height<25&&label.right<=button.left&&button.right<=box.right+1&&button.height>=44;
   }),'preview timestamps and audition target fit on one row');
 }
 await page.locator('#asr-preview-search').fill('不存在的结果');await expect(page.locator('.asr-preview-list li')).toHaveCount(0);await page.locator('#asr-preview-search').fill('');
 const download=page.waitForEvent('download');await page.locator('#asr-download-result').click();assert.ok((await download).suggestedFilename().endsWith('-识别结果.srt'));
 await page.locator('#apply-asr').click();await page.locator('#confirm-no').click();await expect(page.locator('#caption-list textarea').first()).toHaveValue('臺灣企業培訓課程');
 await page.locator('#asr').click();await expect(page.locator('#dialog-title')).toHaveText('重新识别全部');await page.locator('#confirm-no').click();
 await page.screenshot({path:path.join(output,'recognition-preview-desktop.png'),fullPage:true});
 await page.locator('#caption-tools summary').first().click();
 const audition=page.locator('[data-caption-listen="0"]');const box=await audition.boundingBox();assert.ok(box.height>=44 && box.width>=112);
 await audition.click({position:{x:5,y:5}});await expect(audition).toHaveAttribute('aria-pressed','true');await expect(audition).toContainText('停止试听');
 await audition.click();await expect(audition).toHaveAttribute('aria-pressed','false');
 await audition.click();await expect(audition).toHaveAttribute('aria-pressed','true');await expect(audition).toHaveAttribute('aria-pressed','false',{timeout:8000});
 await page.locator('[data-caption-seek="1"]').click();
 const visible=()=>page.evaluate(()=>{const s=document.querySelector('#timeline-scroll'),h=document.querySelector('#playhead'),r=s.getBoundingClientRect(),x=h.getBoundingClientRect().left;return s.scrollLeft>0&&x>r.left+95&&x<r.right-20;});
 await expect.poll(visible).toBe(true);
 await page.locator('[data-caption-listen="1"]').click();await expect(page.locator('[data-caption-listen="1"]')).toHaveAttribute('aria-pressed','true');
 await page.locator('#timeline-scroll').hover();await page.mouse.wheel(-400,0);await expect(page.locator('#timeline-follow')).toHaveAttribute('aria-pressed','false');
 const manual=await page.locator('#timeline-scroll').evaluate(e=>e.scrollLeft);await page.waitForTimeout(400);assert.equal(await page.locator('#timeline-scroll').evaluate(e=>e.scrollLeft),manual);
 await page.locator('#timeline-follow').click();await expect.poll(visible).toBe(true);
 await page.locator('#timeline-zoom').focus();await page.keyboard.press('End');await expect.poll(visible).toBe(true);
 for(const width of [1366,1920]){await page.setViewportSize({width,height:width===1920?1080:768});await expect.poll(visible).toBe(true);await page.screenshot({path:path.join(output,`audition-timeline-${width}.png`),fullPage:true});assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));}
 // Simplification applies to visible and cropped-away anchors, and supports undo/redo.
 await page.locator('#clip-start').fill('3');await page.locator('#clip-start').press('Tab');await expect(page.locator('#caption-list textarea')).toHaveCount(1);
 await page.locator('#caption-tools summary').first().click();await page.locator('#caption-simplify').click();await page.locator('#confirm-yes').click();
 await expect(page.locator('#caption-list textarea')).toHaveValue('学习计划与软体');
 await page.locator('#clip-start').fill('0');await page.locator('#clip-start').press('Tab');
 await expect(page.locator('#caption-list textarea').first()).toHaveValue('台湾企业培训课程');
 await page.locator('#undo').click();await page.locator('#undo').click();await expect(page.locator('#caption-list textarea')).toHaveValue('學習計劃與軟體');
 await page.locator('#undo').click();
 await page.locator('#caption-simplify').click();await page.locator('#confirm-yes').click();
 await expect(page.locator('#caption-list textarea').first()).toHaveValue('台湾企业培训课程');await page.locator('#undo').click();await expect(page.locator('#caption-list textarea').first()).toHaveValue('臺灣企業培訓課程');await page.locator('#redo').click();await expect(page.locator('#caption-list textarea').first()).toHaveValue('台湾企业培训课程');
 await expect(page.locator('#save-state')).toHaveText('已保存');const saved=(await api('/projects/'+record.id)).project;assert.equal(saved.subtitles[0].start,.2);assert.equal(saved.subtitles[0].end,2);assert.ok(saved.caption_memory.every(r=>!/[臺學訓體]/.test(r.text)));
 assert.deepEqual(errors,[]);await writeFile(path.join(output,'verification.json'),JSON.stringify({status:'passed',data,checks:['apply primary/regenerate secondary and confirmation','read-only paginated searchable preview','recognized SRT export','44px audition edge click','toggle and automatic reset','timeline seek/play/zoom/resize following','manual scroll suspension and resume','simplified conversion preserving times and anchors; undo/redo'],errors},null,2));
 console.log('PASS subtitle UX regression');
}catch(error){if(page)await page.screenshot({path:path.join(output,'failure.png'),fullPage:true}).catch(()=>{});throw error;}
finally{await browser?.close();proc.kill();}
