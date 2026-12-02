// Real media composition + responsive layout, with a deliberately tall subtitle list.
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
const data=await mkdtemp(path.join(tmpdir(),'zhiying-preview-')),base=`http://127.0.0.1:${port}`;
const proc=spawn(editorPython(),['-m','uvicorn','editor.server:app','--port',String(port)],{env:{...process.env,EDITOR_DATA:data,APP_DATA:path.join(data,'platform')},windowsHide:true,stdio:'pipe'});
let logs='';proc.stderr.on('data',b=>logs+=b);
const wait=async(fn)=>{for(let i=0;i<300;i++){if(await fn())return;await new Promise(r=>setTimeout(r,100));}throw Error('Timeout\n'+logs.slice(-2000));};
const output=path.resolve('output/sensevoice-preview');await mkdir(output,{recursive:true});let browser,page;const errors=[],measurements=[];
try {
 await wait(async()=>{try{return(await fetch(base+'/healthz')).ok;}catch{return false;}});
 const config=await(await fetch(base+'/api/config')).json();
 const api=async(url,body)=>{const r=await fetch(base+'/api'+url,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-Editor-Token':config.token},body:body?JSON.stringify(body):undefined});assert.ok(r.ok,await r.clone().text());return r.json();};
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 page=await browser.newPage({viewport:{width:1920,height:900}});page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base);await expect(page.locator('#empty-stage')).toBeVisible();
 const pixels=await page.evaluate(()=>{const c=document.createElement('canvas');c.width=1600;c.height=900;const x=c.getContext('2d');for(const [i,color] of ['#ff0000','#00ff00','#0000ff','#ffff00'].entries()){x.fillStyle=color;x.fillRect((i%2)*800,Math.floor(i/2)*450,800,450);}x.fillStyle='white';x.font='64px sans-serif';x.fillText('16:9 — 四角完整可见',420,440);return c.toDataURL().split(',')[1];});
 const uploaded=await fetch(base+'/api/assets?name=preview-fixture.png',{method:'POST',headers:{'X-Editor-Token':config.token},body:Buffer.from(pixels,'base64')});assert.ok(uploaded.ok);const asset=await uploaded.json();
 const project={...emptyProject(),name:'预览比例回归',watermark:'',clips:[makeClip(asset,0,30)],subtitles:Array.from({length:160},(_,i)=>({id:uid(),start:i*.18,end:i*.18+.15,text:'字幕编辑列表不能撑高预览区域 '+i})),caption_memory:null};
 const saved=await api('/projects',project);await page.goto(base+'/?project='+saved.id);await page.locator('[data-tab="captions"]').click();
 const geometry=()=>page.evaluate(()=>{
   const box=e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,bottom:r.bottom,right:r.right};};
   return {stage:box(document.querySelector('.stage')),canvas:box(document.querySelector('#live-canvas')),panel:box(document.querySelector('.preview-panel')),timeline:box(document.querySelector('.timeline-panel')),workspace:box(document.querySelector('.workspace')),viewport:{w:innerWidth,h:innerHeight},scrollWidth:document.documentElement.scrollWidth};
 });
 for(const [width,height] of [[1920,900],[1920,1080],[1536,864],[1366,768],[1280,720],[1024,768],[960,768],[390,844]]) {
   await page.setViewportSize({width,height});
   for(const aspect of ['16:9','9:16','1:1']) {
     await page.locator('#aspect').selectOption(aspect);const ratio=aspect==='16:9'?16/9:aspect==='9:16'?9/16:1;
     await expect.poll(async()=>{const {stage:s,canvas:c}=await geometry();return c.w>0&&Math.abs(c.w/c.h-ratio)<.01&&Math.abs(c.x+c.w/2-s.x-s.w/2)<1&&Math.abs(c.y+c.h/2-s.y-s.h/2)<1&&c.h<=s.h+1&&c.w<=s.w+1;}).toBe(true);
     await expect.poll(()=>page.locator('#live-canvas').evaluate(c=>{
       const x=c.getContext('2d'),w=c.width,h=c.height,scale=Math.min(w/1600,h/900),iw=1600*scale,ih=900*scale,ox=(w-iw)/2,oy=(h-ih)/2;
       return [[.05,.05,[255,0,0]],[.95,.05,[0,255,0]],[.05,.95,[0,0,255]],[.95,.95,[255,255,0]]].every(([a,b,color])=>{const p=x.getImageData(ox+iw*a,oy+ih*b,1,1).data;return color.every((v,i)=>Math.abs(v-p[i])<5);});
     })).toBe(true);
     const g=await geometry();assert.ok(g.panel.h<Math.max(height,540));assert.ok(g.scrollWidth<=width+1);if(width>1000)assert.ok(g.timeline.bottom<=height+2);
     measurements.push({width,height,aspect,...g});
     if([1920,1366,390].includes(width))await page.screenshot({path:path.join(output,`preview-${width}-${height}-${aspect.replace(':','x')}.png`),fullPage:true});
   }
 }
 // Remove dvh declarations as an old enterprise Chromium would, then retest.
 await page.setViewportSize({width:1920,height:900});await page.locator('#aspect').selectOption('16:9');
 await page.evaluate(()=>{function visit(rules){for(const rule of rules){if(rule.style)for(const key of ['height','min-height','max-height'])if(rule.style.getPropertyValue(key).includes('dvh'))rule.style.removeProperty(key);if(rule.cssRules)visit(rule.cssRules);}}for(const sheet of document.styleSheets)visit(sheet.cssRules);});
 await expect.poll(async()=>{const g=await geometry();return g.panel.h<700&&g.timeline.bottom<=901;}).toBe(true);
 // Exercise the empty state at both normal and scaled-desktop viewport sizes.
 await page.locator('#new-project').click();await expect(page.locator('#empty-stage')).toBeVisible();
 for(const [width,height] of [[1920,900],[1536,720],[1366,768]]){await page.setViewportSize({width,height});await expect.poll(()=>page.locator('#empty-stage').evaluate(e=>{const r=e.getBoundingClientRect();return [...e.children].every(c=>{const b=c.getBoundingClientRect();return b.top>=r.top&&b.bottom<=r.bottom&&b.left>=r.left&&b.right<=r.right;});})).toBe(true);}
 assert.deepEqual(errors,[]);await writeFile(path.join(output,'preview-verification.json'),JSON.stringify({status:'passed',data,checks:['160 captions do not size preview','three aspect ratios at eight viewport sizes','all four image corners rendered','canvas centered and contained','legacy dvh fallback','complete empty state'],measurements,errors},null,2));
 console.log('PASS preview responsive geometry and composed pixels');
}catch(error){if(page)await page.screenshot({path:path.join(output,'preview-failure.png'),fullPage:true}).catch(()=>{});throw error;}
finally{await browser?.close();proc.kill();}
