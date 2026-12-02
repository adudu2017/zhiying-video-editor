import {JSDOM} from 'jsdom';
import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import * as core from './static/core.js';
const dom=new JSDOM('<canvas id="canvas" width="960" height="540"></canvas><video id="player"></video><button id="live-play"></button><p id="preview-kind"></p><p id="preview-note"></p>',{runScripts:'outside-only'});
const w=dom.window,d=w.document;Object.assign(w,core);w.requestAnimationFrame=()=>0;
w.HTMLMediaElement.prototype.pause=function(){this._playing=false;};w.HTMLMediaElement.prototype.play=async function(){this._playing=true;};
const draws=[];
w.HTMLCanvasElement.prototype.getContext=function(){const canvas=this;return {fillRect(){},save(){},restore(){},translate(){},rotate(){},clearRect(){},beginPath(){},rect(){},clip(){},strokeText(){},fillText(){},measureText(t){return {width:t.length*10};},drawImage(source,...args){assert.notEqual(source.tagName,'AUDIO','audio element must never be drawn onto canvas');if(source.tagName==='CANVAS'&&args.length===8){assert.ok(args[0]+args[2]<=source.width+.01,'source rectangle overflows canvas width');assert.ok(args[1]+args[3]<=source.height+.01,'source rectangle overflows canvas height');}draws.push({canvas,source,args});}};};
w.eval((await readFile('editor/static/preview.js','utf8')).replace(/^import .*?;\s*/gm,'').replaceAll('export ','')+'\nwindow.LivePreview=LivePreview;');
const asset={id:'a'.repeat(24),width:1280,height:720,video:1,audio:0,media_kind:'image',duration:5};
let project={...core.emptyProject(),watermark:'',clips:[core.makeClip(asset)]};
const live=new w.LivePreview(d.getElementById('canvas'),()=>({project,assets:[asset]}),()=>{},e=>{throw Error(e);});
const picture=d.createElement('img');Object.defineProperties(picture,{complete:{value:true},naturalWidth:{value:1280}});live.cache.set('main:'+asset.id,picture);
for(const [aspect,width,height] of [['16:9',960,540],['9:16',540,960],['1:1',720,720],['16:9',960,540]]){
 project.aspect=aspect;live.draw();for(const canvas of [live.canvas,live.scratch,live.buffer])assert.deepEqual([canvas.width,canvas.height],[width,height]);
}
assert.ok(draws.some(r=>r.source===picture));
asset.media_kind='audio';asset.video=0;asset.audio=1;asset.width=0;asset.height=0;
live.cache.delete('main:'+asset.id);const audio=d.createElement('audio');Object.defineProperty(audio,'readyState',{value:4});live.cache.set('main:'+asset.id,audio);live.cache.set('audio-cover:'+asset.id,picture);
live.draw();assert.ok(draws.at(-1).source.tagName==='CANVAS');assert.equal(live.buffering,false);
live.toggle();live.draw();assert.equal(audio._playing,true);live.pause();assert.equal(audio._playing,false);
console.log('PASS preview: initial offscreen backing stores, landscape/portrait/square switches, audio playback with image cover (never draw audio elements)');dom.window.close();
