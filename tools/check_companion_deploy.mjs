import {chromium,expect} from '@playwright/test';
import {readFile,writeFile} from 'node:fs/promises';
import {execFileSync,spawnSync} from 'node:child_process';
import path from 'node:path';
import assert from 'node:assert/strict';
const release=path.resolve(process.argv[2]);
const extracted=path.join(release,'_verification/deployment space 5187/zhiying-web-local-5187');
const base='http://localhost:5187',agent='http://127.0.0.1:17877';
const shell='C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe';
const python=path.join(extracted,'web-runtime/python.exe');
let browser,token;const errors=[];
try{
 const health=await (await fetch(base+'/healthz')).json();assert.equal(health.compute,false);
 assert.equal((await fetch(base+'/api/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:'{"kind":"demo"}'})).status,404);
 const config=await(await fetch(base+'/api/runtime')).json();assert.equal(config.base,agent);
 const installer=await(await fetch(base+'/api/installer')).json();assert.equal(installer.available,true);
 const bootstrap=await fetch(base+installer.url);assert.equal(bootstrap.status,200);assert.equal(Buffer.from(await bootstrap.arrayBuffer()).subarray(0,2).toString(),'PK');
 const download=await fetch(base+'/downloads/'+installer.filename,{headers:{Range:'bytes=0-31'}});assert.equal(download.status,206);assert.equal((await download.arrayBuffer()).byteLength,32);
 const moduleCheck=execFileSync(python,['-I','-c',"import importlib.util,json; print(json.dumps({k:importlib.util.find_spec(k) is None for k in ('numpy','av','sherpa_onnx','onnxruntime')}))"],{encoding:'utf8',windowsHide:true});
 assert.ok(Object.values(JSON.parse(moduleCheck)).every(Boolean),'web runtime has no native compute dependencies');
 browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 const context=await browser.newContext({viewport:{width:1366,height:768}}),page=await context.newPage();
 page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base);await expect(page.locator('#compute-status')).toContainText('剪辑服务已启动');await expect(page.locator('#download-companion')).toBeVisible();
 await page.screenshot({path:path.join(release,'deployment-setup.png'),fullPage:true});
 const consent=await context.newPage();await consent.goto(agent+'/connect');const code=(await consent.locator('#pair-code').textContent()).trim();await consent.close();
 await page.locator('#pair-code-input').fill(code);await page.getByRole('button',{name:'连接',exact:true}).click();await expect(page.locator('#empty-stage')).toBeVisible({timeout:20000});
 token=await page.evaluate(()=>localStorage.getItem('zhiying-local-companion-v1'));
 await page.locator('.compute-indicator').click();await expect(page.locator('.compute-checks')).toContainText('视频剪辑与导出');await expect(page.locator('.compute-checks')).toContainText('AI 字幕');
 await page.screenshot({path:path.join(release,'deployment-connected.png'),fullPage:true});
 // No user media is exported: publication verification uses a synthetic test payload.
 const csrf=(await(await fetch(base+'/api/portal-config')).json()).token;
 const claim=await(await fetch(base+'/api/transfers',{method:'POST',headers:{Origin:base,'X-Portal-Token':csrf,'Content-Type':'application/json'},body:JSON.stringify({title:'Deployment verification only',category:'test',format:'mp4',duration:1,size:5})})).json();
 const auth={Authorization:'Bearer '+claim.secret};
 assert.equal((await fetch(base+'/api/transfers/'+claim.id+'/media',{method:'PUT',headers:auth,body:Buffer.from('check')})).status,200);
 assert.equal((await(await fetch(base+'/api/published-exports/'+claim.id+'/media')).text()),'check');
 assert.equal((await fetch(base+'/api/transfers/'+claim.id+'/withdraw',{method:'POST',headers:auth})).status,200);
 assert.equal((await fetch(base+'/api/published-exports/'+claim.id+'/media')).status,404);
 // A second start may not stop or replace the listening process.
 const duplicate=spawnSync(shell,['-NoProfile','-File',path.join(extracted,'start-packaged.ps1')],{encoding:'utf8',windowsHide:true});assert.notEqual(duplicate.status,0);
 assert.equal((await(await fetch(base+'/healthz')).json()).mode,'web-portal');
 execFileSync(shell,['-NoProfile','-File',path.join(extracted,'restart.ps1')],{windowsHide:true,timeout:60000,stdio:'ignore'});
 let restarted=false;
 for(let attempt=0;attempt<10;attempt++){
  try{restarted=(await(await fetch(base+'/healthz',{headers:{Connection:'close'}})).json()).compute===false;if(restarted)break;}catch{}
  await new Promise(resolve=>setTimeout(resolve,250));
 }
 assert.ok(restarted,'portal returns healthy after restart (fresh connection)');
 await page.reload();await expect(page.locator('#empty-stage')).toBeVisible({timeout:20000});
 assert.deepEqual(errors,[]);
 await writeFile(path.join(release,'deployment-verification.json'),JSON.stringify({status:'passed',extracted_directory:extracted,portal_port:5187,listen:'0.0.0.0',client_port:17877,checks:['ZIP extracted to path containing spaces','start on 5187 with bundled Python, no pip/Poetry/Node needed','no FFmpeg/ASR dependencies in web runtime','compute submission returns 404','installer availability and HTTP Range download','new-origin pairing and dependency UI','synthetic payload publication and withdrawal','occupied-port protection','restart script','browser reconnect after portal restart'],installer_sha256:installer.sha256,errors,limitations:['Windows x64 localhost validation','Enterprise HTTPS/SSO and remote browser policy still require target-environment validation','Publication sample checks byte streaming, not a new video-encoding benchmark']},null,2));
 console.log('DEPLOYMENT_5187_PASSED');
}finally{
 if(token)await fetch(agent+'/agent/revoke',{method:'POST',headers:{Origin:base,Authorization:'Bearer '+token}}).catch(()=>{});
 if(browser)await browser.close();
}
