// Render snapshots produced by check-asr-feedback with isolated local Chrome.
import {readFile,writeFile,mkdtemp} from 'node:fs/promises';
import {spawn} from 'node:child_process';
import {tmpdir} from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
const reports=[];
for(const [state,width,height] of [['failure',1366,768],['failure',1920,1080],['success',1366,768]]){
 const dir=path.resolve('output/asr-feedback'),name=`${state}-${width}`,file=path.join(dir,name+'.html');
 let html=await readFile(path.join(dir,state+'.html'),'utf8');
 html=html.replace('</body>',`<script>addEventListener('load',()=>{const status=document.getElementById('asr-status'),panel=document.getElementById('tab-captions');status.scrollIntoView({block:'center'});const r=status.getBoundingClientRect(),p=panel.getBoundingClientRect();const report={width:innerWidth,pageWidth:document.documentElement.scrollWidth,pageHeight:document.documentElement.scrollHeight,height:innerHeight,status:{left:r.left,right:r.right,width:r.width,height:r.height,scrollWidth:status.scrollWidth,clientWidth:status.clientWidth},panel:{left:p.left,right:p.right,scrollHeight:panel.scrollHeight,clientHeight:panel.clientHeight}};const pre=document.createElement('pre');pre.id='report';pre.hidden=true;pre.textContent=JSON.stringify(report);document.body.append(pre);});</script></body>`);
 await writeFile(file,html);const profile=await mkdtemp(path.join(tmpdir(),'zhiying-asr-layout-'));
 const output=await new Promise((resolve,reject)=>{const child=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-first-run','--disable-gpu','--hide-scrollbars','--force-device-scale-factor=1',`--window-size=${width},${height}`,'--virtual-time-budget=1000','--user-data-dir='+profile,'--screenshot='+path.join(dir,name+'.png'),'--dump-dom','file:///'+file.replaceAll('\\','/')],{windowsHide:true});let out='',err='';child.stdout.on('data',b=>out+=b);child.stderr.on('data',b=>err+=b);child.on('error',reject);child.on('exit',code=>code?reject(Error(err)):resolve(out));});
 const data=JSON.parse(output.match(/<pre id="report" hidden="">(.*?)<\/pre>/s)?.[1]||'null');assert.ok(data);
 assert.ok(data.pageWidth<=data.width+1,'no horizontal page overflow');assert.ok(data.status.scrollWidth<=data.status.clientWidth+1,'status text wraps within the panel');
 assert.ok(data.status.left>=data.panel.left&&data.status.right<=data.panel.right,'status fits caption panel');assert.ok(data.pageHeight<=data.height+200,'long guidance must not stretch the whole page');
 reports.push({state,...data});console.log(`PASS ASR ${state} ${width}x${height}: bounded panel and wrapped messages`);
}
await writeFile('output/asr-feedback/layout-verification.json',JSON.stringify({status:'passed',reports},null,2));
