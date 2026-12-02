import {JSDOM} from 'jsdom';
import {readFile} from 'node:fs/promises';
import {spawn} from 'node:child_process';
import path from 'node:path';
import {createServer} from 'node:net';
import assert from 'node:assert/strict';
import {PeerLink} from './remote_static/peer.js';

// Browser signaling logic: source mapping, early ICE, directions and stale epochs.
class FakePeer{
 constructor(){this.trans=[];this.ice=[];this.remoteDescription=null;}
 addTransceiver(track,options){const t={mid:String(this.trans.length),receiver:{track:{}},direction:options.direction};this.trans.push(t);return t;}
 getTransceivers(){return this.trans;}
 async createOffer(){return {type:'offer',sdp:'offer'};}async createAnswer(){return {type:'answer',sdp:'answer'};}
 async setLocalDescription(d){this.localDescription=d;}
 async setRemoteDescription(d){this.remoteDescription=d;}
 async addIceCandidate(c){this.ice.push(c);}close(){this.closed=true;}
}
const messages=[];const pub=new PeerLink({role:'candidate',send:x=>messages.push(x),Peer:FakePeer});
const streams={camera:{getTracks:()=>[{}]},screen:{getTracks:()=>[{}]},microphone:{getTracks:()=>[{}]}};
await pub.publish(7,streams);assert.deepEqual(messages[0].sources,{'0':'camera','1':'screen','2':'microphone'});assert.ok(pub.pc.trans.every(t=>t.direction==='sendonly'));
const view=new PeerLink({role:'viewer',send:x=>messages.push(x),Peer:FakePeer});view.reset(7);await view.receive({type:'ice',epoch:7,candidate:{candidate:'early'}});assert.equal(view.pending.length,1);await view.receive(messages[0]);assert.equal(view.pc.ice.length,1);assert.equal(messages.at(-1).type,'answer');await view.receive({type:'ice',epoch:6,candidate:{candidate:'stale'}});assert.equal(view.pc.ice.length,1);pub.close();view.close();

const socket=createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
const base=`http://127.0.0.1:${port}`;const proc=spawn(path.resolve('.venv312/Scripts/python.exe'),['-m','uvicorn','proctor.remote_server:app','--host','127.0.0.1','--port',String(port),'--no-access-log'],{stdio:'ignore',windowsHide:true});
const wait=async f=>{for(let i=0;i<100;i++){if(await f())return;await new Promise(r=>setTimeout(r,50));}throw Error('timed out');};
const doms=[];
try{
 await wait(async()=>{try{return (await fetch(base+'/healthz')).ok;}catch{return false;}});
 const html=await readFile('proctor/remote_static/index.html','utf8'),code=(await readFile('proctor/remote_static/app.js','utf8')).replace("import {PeerLink} from './peer.js';",'');
 async function mount(url){const dom=new JSDOM(html,{url,runScripts:'outside-only'});doms.push(dom);const w=dom.window;w.fetch=(u,o)=>fetch(new URL(u,base),o);w.AbortSignal=AbortSignal;w.PeerLink=PeerLink;await w.eval(`(async()=>{${code}})()`);return w;}
 const admin=await mount(base);assert.equal(admin.document.querySelector('#admin').hidden,false);
 admin.document.querySelector('#create-form').dispatchEvent(new admin.Event('submit',{bubbles:true,cancelable:true}));await wait(()=>admin.document.querySelectorAll('#invites a').length===2);
 const links=[...admin.document.querySelectorAll('#invites a')].map(a=>a.href);assert.notEqual(new URL(links[0]).hash,new URL(links[1]).hash);
 for(const link of links){const w=await mount(link);assert.equal(w.document.querySelector('#participant').hidden,false);assert.equal(w.document.querySelector('#admin').hidden,true);assert.equal(w.document.querySelector('#mode').textContent,'动态模拟画面');assert.ok(w.document.querySelector('#session-note').textContent.includes('没有访问'));}
 const invalid=await mount(base+'/#role=viewer&room=invalid&key=invalid');assert.equal(invalid.document.querySelector('#error').hidden,false);
 console.log('PASS sender-only source mapping, receiver signaling, early ICE/stale epoch, admin create/invites, candidate/viewer pages and invalid invite rejection.');
}finally{doms.forEach(d=>d.window.close());proc.kill();}
