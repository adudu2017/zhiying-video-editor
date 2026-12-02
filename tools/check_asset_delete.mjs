import { editorPython } from "../editor/python.mjs";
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
let browser,page,dev;const errors=[];const output=path.resolve('output/asset-delete-fix');await mkdir(output,{recursive:true});
try{
 await wait(async()=>{try{return (await fetch(base+'/healthz')).ok;}catch{return false;}},'server');
 const config=await (await fetch(base+'/api/config')).json();
 const api=async(url,body,method)=>{const response=await fetch(base+'/api'+url,{method:method||(body?'POST':'GET'),headers:{'Content-Type':'application/json','X-Editor-Token':config.token},body:body?JSON.stringify(body):undefined});assert.ok(response.ok,await response.clone().text());return response.json();};
 const task=await api('/jobs',{kind:'demo'});await wait(async()=>{const row=(await api('/jobs')).find(j=>j.id===task.id);if(row.status==='failed')throw Error(row.error);return row.status==='done';},'demo');
 const initial=await api('/assets');
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 page=await browser.newPage({viewport:{width:1366,height:768}});page.on('pageerror',e=>errors.push(e.message));

 const checks=[];
 await page.goto(base);await expect(page.locator('[data-add]')).toHaveCount(2);
 const aid=await page.locator('[data-add]').first().getAttribute('data-add');
 await page.locator(`[data-add="${aid}"]`).click();await expect(page.locator('#save-state')).toHaveText('已保存');
 const saved=(await api('/projects'))[0];
 await page.locator('#new-project').click();await expect(page.locator('#empty-stage')).toBeVisible();
 await page.locator(`[data-delete="${aid}"]`).click();await expect(page.locator('#dialog-body')).toContainText('其他草稿');
 await expect(page.locator('#confirm-yes')).toBeDisabled();await expect(page.locator('#dialog-body')).toContainText(saved.id.slice(-6));
 await page.screenshot({path:path.join(output,'actual-references.png'),fullPage:true});
 checks.push('empty current timeline lists exact other draft reference instead of generic warning');
 await page.getByRole('button',{name:'打开草稿',exact:true}).click();await expect(page.locator('.clip')).toHaveCount(1);
 let release;const gate=new Promise(r=>release=r);let intercepted=false;
 await page.route('**/api/projects/'+saved.id,async route=>{if(route.request().method()==='PUT'){intercepted=true;await gate;}await route.continue();});
 await page.locator('.timeline-toolbar').getByRole('button',{name:'删除',exact:true}).click();
 await page.locator(`[data-delete="${aid}"]`).click();await expect.poll(()=>intercepted).toBe(true);
 await expect(page.locator('#confirm-yes')).toBeDisabled();release();
 await expect(page.locator('[data-unused]')).toBeVisible();await page.unroute('**/api/projects/'+saved.id);
 checks.push('delete waits for pending save; removed final clip no longer counts as a reference');
 const conflict=await api('/projects',{...saved.project,name:'另一页面刚新增的引用'});
 await page.locator('#confirm-yes').click();await expect(page.locator('#dialog-body')).toContainText('另一页面刚新增的引用');
 await expect(page.locator('#confirm-yes')).toBeDisabled();assert.ok((await api('/assets')).some(a=>a.id===aid));
 await api('/projects/'+conflict.id+'?revision='+conflict.revision,undefined,'DELETE');
 await page.getByRole('button',{name:'重新检查',exact:true}).click();await expect(page.locator('[data-unused]')).toBeVisible();
 checks.push('confirmation rechecks concurrent references and protects other drafts');
 let fail=true;await page.route('**/api/assets/'+aid,async route=>{if(fail&&route.request().method()==='DELETE'){fail=false;return route.fulfill({status:500,json:{detail:'模拟删除失败，请重试'}});}return route.continue();});
 await page.locator('#confirm-yes').click();await expect(page.locator('#dialog-body [role="alert"]')).toContainText('模拟删除失败');
 await expect(page.locator('#confirm-yes')).toBeEnabled();await page.screenshot({path:path.join(output,'inline-error.png'),fullPage:true});
 await page.locator('#confirm-yes').click();await expect(page.locator('#dialog')).not.toBeVisible();await expect(page.locator(`[data-delete="${aid}"]`)).toHaveCount(0);
 await expect(page.locator('#undo')).toBeDisabled();assert.ok((await api('/assets?trash=true')).some(a=>a.id===aid));
 checks.push('failure stays inside dialog; retry moves asset to trash and cannot undo into missing source');
 await api('/assets/'+aid+'/restore',{});assert.ok((await api('/assets')).some(a=>a.id===aid));checks.push('deleted source can be restored');
 assert.deepEqual(errors,[]);await writeFile(path.join(output,'verification.json'),JSON.stringify({status:'passed',checks,errors,scope:'Isolated real backend and production React UI, only save delay and deletion failure injected'},null,2));
 console.log('ASSET_DELETE_BROWSER_PASSED',checks);
}catch(error){if(page)await page.screenshot({path:path.join(output,'failure.png'),fullPage:true});throw error;}
finally{await browser?.close();proc.kill();}
