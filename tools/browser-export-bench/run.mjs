import {chromium} from '../../node_modules/playwright/index.mjs';
import {build} from './node_modules/esbuild/lib/main.js';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {readFile,writeFile,mkdir,unlink,open} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const here=path.dirname(fileURLToPath(import.meta.url)), root=path.resolve(here,'../..'),out=path.join(root,'output/browser-export-bench');
const py=path.join(root,'.venv312/Scripts/python.exe');
await mkdir(out,{recursive:true});
const engine=process.argv[2]||'mediabunny',duration=Number(process.argv[3]||20),mode=process.argv[4]||'software';
const name=`${engine}-${duration}s-${mode}`;
await unlink(path.join(out,`${name}-error.json`)).catch(()=>{});
const memfile=path.join(out,`${name}-memory.json`),stopfile=memfile.replace(/\.json$/,'.stop');await unlink(stopfile).catch(()=>{});
function monitor(pid){return spawn(py,[path.join(here,'monitor.py'),String(pid),memfile],{windowsHide:true,stdio:'ignore'});}
async function stopMonitor(p){await writeFile(stopfile,'stop');if(p.exitCode===null)await new Promise(r=>p.once('exit',r));}
let proc,browser,server,mon;
try{
 console.log('START',name);
 if(engine==='native'){
   proc=spawn(py,[path.join(here,'native.py'),String(duration),name],{cwd:root,windowsHide:true,stdio:['ignore','pipe','pipe']});
   mon=monitor(proc.pid);let log='';proc.stdout.on('data',x=>{log+=x;process.stdout.write(x);});proc.stderr.on('data',x=>log+=x);
   const code=await new Promise(r=>proc.once('exit',r));await writeFile(path.join(out,`${name}.log`),log);
   if(code!==0)throw Error(log.slice(-3000));
 }else{
   await build({entryPoints:[path.join(here,'client.js')],bundle:true,format:'esm',outfile:path.join(out,'bundle.js'),platform:'browser'});
   server=createServer(async(req,res)=>{res.setHeader('Cross-Origin-Opener-Policy','same-origin');res.setHeader('Cross-Origin-Embedder-Policy','require-corp');
    if(req.url.startsWith('/save?')){
      const url=new URL(req.url,'http://localhost'),n=url.searchParams.get('name'),offset=Number(url.searchParams.get('offset'));
      if(n!==name||!Number.isSafeInteger(offset)||offset<0){res.writeHead(400);res.end();return;}
      const chunks=[];for await(const b of req)chunks.push(b);
      const handle=await open(path.join(out,`${name}.mp4`),offset===0?'w':'r+');await handle.write(Buffer.concat(chunks),0,undefined,offset);await handle.close();res.end('ok');
    }else if(req.url==='/bundle.js'){res.setHeader('Content-Type','text/javascript');res.end(await readFile(path.join(out,'bundle.js')));}else{res.setHeader('Content-Type','text/html');res.end('<!doctype html><meta charset="utf-8"><title>独立导出基准测试</title><input type="file"><script type="module" src="/bundle.js"></script>');}});
   await new Promise(r=>server.listen(0,'127.0.0.1',r));
   const args=['--disable-background-timer-throttling','--disable-renderer-backgrounding'];
   if(mode==='software')args.push('--disable-accelerated-video-decode','--disable-accelerated-video-encode','--disable-gpu');
   proc=await chromium.launchServer({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args});
   console.log('Browser launched',proc.process().pid);browser=await chromium.connect(proc.wsEndpoint());
   const page=await browser.newPage({acceptDownloads:true});
   const logs=[];page.on('console',m=>{if(m.type()==='error'||m.type()==='warning')logs.push(m.text());});page.on('pageerror',e=>logs.push(e.stack));
   console.log('Loading harness');await page.goto(`http://127.0.0.1:${server.address().port}`);await page.waitForFunction(()=>window.runBench,{},{timeout:30000});
   await page.locator('input').setInputFiles(path.join(out,'mit-sicp-1a-original.mp4'));
   const cdp=await browser.newBrowserCDPSession();const info=await cdp.send('SystemInfo.getInfo');
   await writeFile(path.join(out,`${name}-environment.json`),JSON.stringify({args,gpu:info.gpu},null,2));
   mon=monitor(proc.process().pid);
   const timer=setInterval(async()=>{try{console.log(name,'progress',Math.round((await page.evaluate(()=>window.benchProgress||0))*100)+'%');}catch{}},15000);
   let result;
   try{result=await page.evaluate(options=>window.runBench(options),{engine,duration,mode,name});}
   finally{clearInterval(timer);await stopMonitor(mon);mon=null;await writeFile(path.join(out,`${name}.log`),logs.join('\n'));}
   await writeFile(path.join(out,`${name}.json`),JSON.stringify(result,null,2));
   await page.evaluate(()=>window.benchDownload());
   console.log(JSON.stringify(result,null,2));
 }
}catch(error){await writeFile(path.join(out,`${name}-error.json`),JSON.stringify({name,error:String(error),stack:error.stack},null,2));throw error;}
finally{if(mon)await stopMonitor(mon);await browser?.close();if(engine!=='native')await proc?.close();server?.close();}
