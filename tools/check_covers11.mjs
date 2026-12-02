import {chromium,expect} from '@playwright/test';
import {spawn,execFileSync} from 'node:child_process';
import {createServer} from 'node:net';
import {mkdtemp,mkdir,writeFile,readFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
const folder=await mkdtemp(path.join(tmpdir(),'zhiying-cover-')),python=path.resolve('.venv312/Scripts/python.exe');
const socket=createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
const base=`http://127.0.0.1:${port}`,out=path.resolve('output/cover-fix');await mkdir(out,{recursive:true});
const proc=spawn(python,['-m','uvicorn','editor.server:app','--host','127.0.0.1','--port',String(port)],{env:{...process.env,EDITOR_COMPANION:'0',EDITOR_DATA:folder,APP_DATA:path.join(folder,'platform')},windowsHide:true,stdio:'ignore'});
let browser;const errors=[];
try{
 for(let i=0;i<200;i++){try{if((await fetch(base+'/healthz')).ok)break;}catch{}await new Promise(r=>setTimeout(r,100));}
 const video=path.join(folder,'black-intro.mp4');
 execFileSync(python,['-c','from editor.media import run;import sys;run(["-f","lavfi","-i","color=black:s=320x180:r=10:d=3","-f","lavfi","-i","testsrc2=s=320x180:r=10:d=3","-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]","-c:v","libx264","-pix_fmt","yuv420p",sys.argv[1]],sys.argv[2])',video,folder],{windowsHide:true});
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:900}});page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base);await page.locator('#asset-upload').setInputFiles(video);await expect(page.locator('[data-add]')).toHaveCount(1);
 const color=async selector=>page.locator(selector).evaluate(img=>{const c=document.createElement('canvas');c.width=c.height=1;c.getContext('2d').drawImage(img,0,0,1,1);return [...c.getContext('2d').getImageData(0,0,1,1).data].slice(0,3).reduce((a,b)=>a+b,0);});
 await page.waitForFunction(()=>document.querySelector('.asset-art img')?.naturalWidth>0);assert.ok(await color('.asset-art img')>100,'thumbnail must not be a black first frame');
 await page.locator('[data-add]').click();await expect(page.locator('#save-state')).toHaveText('已保存');
 await expect(page.locator('.composition-poster')).toBeVisible();await page.waitForFunction(()=>document.querySelector('.composition-poster img')?.naturalWidth>0);assert.ok(await color('.composition-poster img')>100);
 await page.screenshot({path:out+'/poster.png',fullPage:true});
 await page.locator('#live-play').click();await expect(page.locator('.composition-poster')).toHaveCount(0);
 await page.waitForTimeout(300);
 const dark=await page.locator('#live-canvas').evaluate(c=>{const p=c.getContext('2d').getImageData(480,270,1,1).data;return p[0]+p[1]+p[2];});assert.ok(dark<30,'playback must preserve intentional black intro');
 await page.locator('#live-play').click();
 await page.reload();await expect(page.locator('.composition-poster')).toBeVisible();
 await page.locator('[data-source]').click();await expect(page.locator('#player')).toBeVisible();assert.match(await page.locator('#player').getAttribute('poster'),/\/cover\?cover_rev=3/);assert.equal(await page.locator('#player').getAttribute('crossorigin'),'anonymous');
 await page.locator('#back-timeline').click();await page.locator('#playhead').focus();await page.keyboard.press('ArrowRight');await expect(page.locator('.composition-poster')).toHaveCount(0);
 for(const width of [1366,1920]){await page.setViewportSize({width,height:768});await page.reload();await expect(page.locator('.composition-poster')).toBeVisible();const rect=await page.locator('.stage').boundingBox();assert.ok(rect.y+rect.height<=768);}
 assert.deepEqual(errors,[]);await writeFile(out+'/verification.json',JSON.stringify({status:'passed',checks:['real imported video with three-second black intro','nonblack material thumbnail','initial composition cover visible','play returns to exact black first frame without skipping source','reload restores cover','native source player has authorized poster','seeking dismisses cover','preview fits 1366 and 1920 desktop widths'],errors},null,2));console.log('COVER_BROWSER_PASSED');
}finally{await browser?.close();proc.kill();}
