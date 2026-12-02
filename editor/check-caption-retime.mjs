import assert from 'node:assert/strict';
import {clone,emptyProject,makeClip,initializeCaptionMemory,retimeCaptionProject,syncCaptionMemory,uid} from './static/core.js';

const asset={id:'a'.repeat(24),duration:12,transcript:[{start:0,end:5,text:'第一句原文'},{start:5,end:12,text:'第二句原文'}]};
let p={...emptyProject(),watermark:'',clips:[],subtitles:[]};initializeCaptionMemory(p);
let before=clone(p);p.clips.push(makeClip(asset));retimeCaptionProject(before,p,[asset]);
const shape=p=>p.subtitles.map(({start,end,text})=>({start,end,text}));
const trim=(start,end)=>{const before=clone(p);Object.assign(p.clips[0],{start,end});retimeCaptionProject(before,p,[asset]);};
before=clone(p);p.subtitles[0].text='人工校对内容';syncCaptionMemory(before,p);
trim(6,9);assert.deepEqual(shape(p),[{start:0,end:3,text:'第二句原文'}]);
p=JSON.parse(JSON.stringify(p));initializeCaptionMemory(p);trim(0,12);
assert.deepEqual(shape(p),[{start:0,end:5,text:'人工校对内容'},{start:5,end:12,text:'第二句原文'}]);
trim(2,4);before=clone(p);p.subtitles[0].text='裁短后再次校对';syncCaptionMemory(before,p);trim(0,12);
assert.equal(p.subtitles[0].text,'裁短后再次校对');assert.equal(p.subtitles[0].start,0);assert.equal(p.subtitles[0].end,5);
// A manual end edit retains a clipped-but-unchanged source start.
trim(2,4);before=clone(p);p.subtitles[0].end=1.5;syncCaptionMemory(before,p);trim(0,12);
assert.equal(p.subtitles[0].start,0);assert.equal(p.subtitles[0].end,3.5);
// Manual deletion is deliberate, and must not be resurrected by extending.
trim(2,3);before=clone(p);p.subtitles=[];syncCaptionMemory(before,p);trim(0,12);
assert.deepEqual(shape(p),[{start:5,end:12,text:'第二句原文'}]);
// Split a clip inside a subtitle: contiguous pieces remain one visible sentence.
before=clone(p);const left=p.clips[0],right={...clone(left),id:uid(),start:8};left.end=8;p.clips.push(right);
retimeCaptionProject(before,p,[asset],{[right.id]:left.id},true);
assert.deepEqual(shape(p),[{start:5,end:12,text:'第二句原文'}]);
before=clone(p);p.clips[0].start=2;retimeCaptionProject(before,p,[asset]);
assert.deepEqual(shape(p),[{start:3,end:10,text:'第二句原文'}]);
// Duplicate occurrences remain independent when one is edited.
before=clone(p);const copy={...clone(right),id:uid()};p.clips.push(copy);retimeCaptionProject(before,p,[asset],{[copy.id]:right.id});
assert.equal(p.subtitles.length,2);before=clone(p);p.subtitles[1].text='只校对复制段';syncCaptionMemory(before,p);
assert.equal(p.subtitles[0].text,'第二句原文');assert.equal(p.subtitles[1].text,'只校对复制段');
// Explicit import replaces hidden captions as well, rather than restoring old text.
before=clone(p);p.subtitles=[{start:0,end:1,text:'新导入'}];syncCaptionMemory(before,p,{reset:true});
assert.equal(p.caption_memory.length,1);before=clone(p);p.clips[0].start=0;retimeCaptionProject(before,p,[asset]);
assert.deepEqual(shape(p),[{start:2,end:3,text:'新导入'}]);
// Legacy drafts bootstrap from the user's current text, never the asset transcript.
const legacy={...emptyProject(),clips:[makeClip(asset)],subtitles:[{start:2,end:6,text:'旧草稿人工校对'}]};initializeCaptionMemory(legacy);
assert.equal(legacy.caption_memory[0].text,'旧草稿人工校对');
assert.ok(p.subtitles.every(r=>r.end>r.start));
console.log('PASS caption anchors: trim/restore after serialization, edited text preservation, hidden boundaries, explicit delete/import, split without duplicate sentences, independent duplicate and legacy drafts');
