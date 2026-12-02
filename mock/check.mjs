import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import {JSDOM} from 'jsdom';
import {seed,tools} from './data.js';

// DOM integration checks; no browser, cloud requests or real user data.
const html=await readFile(new URL('./index.html',import.meta.url),'utf8');
const app=await readFile(new URL('./app.js',import.meta.url),'utf8');
const dom=new JSDOM(html,{url:'http://127.0.0.1:5173',runScripts:'outside-only'});
const w=dom.window,d=w.document,errors=[];
w.addEventListener('error',e=>errors.push(e.error));
w.structuredClone=structuredClone;w.scrollTo=()=>{};
w.seed=seed;w.tools=tools;
w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};
w.HTMLDialogElement.prototype.close=function(){this.open=false;};
Object.defineProperty(w.HTMLElement.prototype,'innerText',{get(){return this.textContent;}});
w.eval(app.replace("import {seed, tools} from './data.js';",''));
const route=(value)=>{w.history.replaceState({},'',`#${value}`);w.eval('render()');assert.ok(d.querySelector('h1')?.textContent,value);};
const click=(selector)=>{const el=d.querySelector(selector);assert.ok(el,selector);el.click();};
const fill=(selector,value)=>{const el=d.querySelector(selector);assert.ok(el,selector);el.value=value;};
const submit=(selector)=>{const el=d.querySelector(selector);assert.ok(el,selector);el.dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));};
const state=()=>JSON.parse(w.localStorage.getItem('zhiying-mock-v1'));
try{
 const routes=['dashboard','library','courses','learning','search','assistant','studio','sop','screenshot','practice','experts','governance','analytics','jobs','settings',...seed.videos.map(v=>'video/'+v.id),...seed.courses.map(c=>'course/'+c.id),...tools.map(t=>'studio/'+t.id)];
 for(const r of routes)route(r);
 console.log(`PASS ${routes.length} screen renders`);
 route('library');click('[data-action="upload"]');fill('[name="title"]','测试视频 <草稿>');submit('#upload-form');assert.equal(state().videos.length,9);assert.ok(d.querySelector('#content').textContent.includes('测试视频 <草稿>'));
 route('video/v1');click('[data-action="bookmark"]');assert.ok(state().bookmarks.includes('v1'));click('[data-action="note"]');fill('[name="text"]','测试笔记');submit('#note-form');assert.equal(state().notes[0].text,'测试笔记');
 route('search');fill('#knowledge-search input','项目验收');submit('#knowledge-search');assert.ok(d.querySelectorAll('.search-result').length>0);assert.ok(d.querySelector('.citation-list button'));
 for(const t of tools){route('studio/'+t.id);submit('#generate-form');assert.ok(d.querySelector('.document-preview'),t.id);}
 click('[data-action="save-artifact"]');assert.equal(state().artifacts.length,3);assert.ok(state().artifacts[0].content.includes('项目交付'));
 route('studio');click('[data-action="artifacts"]');click('[data-action="review-artifact"]');click('[data-action="publish-artifact"]');assert.equal(state().artifacts[0].status,'已发布');
 route('course/c1');click('[data-action="advance-course"]');assert.ok(state().courses[0].progress>50);
 route('screenshot');click('[data-action="sample-screenshot"]');click('[data-action="find-screenshot"]');assert.ok(d.querySelector('#screenshot-results').textContent.includes('供应商'));
 route('practice');click('[data-action="start-practice"]');fill('[name="answer"]','我会先确认问题并安排跟进。');submit('#practice-form');click('[data-action="practice-report"]');assert.ok(d.querySelector('#dialog').textContent.includes('练习已完成'));d.querySelector('#dialog').close();
 route('governance');click('[data-action="review-issue"]');click('[data-action="resolve-issue"]');assert.equal(state().issues[0].status,'已处理');
 route('settings');fill('[name="space"]','本地验收空间');fill('[name="login"]','企业微信（示例）');submit('#settings-form');assert.equal(d.querySelector('[name="login"]').value,'企业微信（示例）');assert.ok(d.querySelector('#sidebar').textContent.includes('本地验收空间'));
 fill('#role-select','学员');d.querySelector('#role-select').dispatchEvent(new w.Event('change',{bubbles:true}));route('dashboard');assert.equal(d.querySelector('nav a[href="#settings"]'),null);
 assert.deepEqual(errors,[]);
 console.log('PASS mock upload, notes, bookmarks, search citations, 12 generators, draft review, learning, screenshot, practice, governance, settings and role switch');
}finally{w.close();}
