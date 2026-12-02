import {JSDOM} from 'jsdom';
import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const script=await readFile('editor/static/form-limits.js','utf8');
for(const page of ['index','drafts','library','tasks']){
 const dom=new JSDOM(await readFile(`editor/static/${page}.html`,'utf8'),{url:'http://127.0.0.1:5177/',runScripts:'outside-only'}),w=dom.window,d=w.document;
 try{
  w.eval(script);
  for(const el of d.querySelectorAll('input:not([type]),input[type=text],input[type=search],textarea:not([readonly])'))assert.ok(el.maxLength>0,`${page}: ${el.id} must have an explicit limit`);
  const field=d.getElementById(page==='index'?'project-name':'output-search');field.focus();field.value='测'.repeat(101);field.dispatchEvent(new w.InputEvent('input',{bubbles:true}));assert.equal(field.value.length,100);assert.equal(d.getElementById('input-limit-hint').textContent,'100 / 100 字符');assert.equal(d.getElementById('input-limit-notice').hidden,false);
  field.dispatchEvent(new w.CompositionEvent('compositionstart',{bubbles:true}));field.value='文'.repeat(101);field.dispatchEvent(new w.InputEvent('input',{bubbles:true,isComposing:true}));assert.equal(field.value.length,101,'do not interrupt IME composition');field.dispatchEvent(new w.CompositionEvent('compositionend',{bubbles:true}));assert.equal(field.value.length,100);
  field.value='中'.repeat(99)+'😀';field.dispatchEvent(new w.InputEvent('input',{bubbles:true}));assert.equal(field.value,'中'.repeat(99),'never leave a broken surrogate');
  // Dynamically created publication dialog, with count visible in its top layer.
  const modal=d.querySelector('dialog');modal.innerHTML='<input id="category-test" maxlength="40"><textarea id="caption-test" maxlength="1000"></textarea><input id="number-test" type="number" min="0" max="12" value="2">';modal.open=true;
  await new Promise(r=>w.setTimeout(r,0));const category=d.getElementById('category-test');category.focus();category.value='类'.repeat(41);category.dispatchEvent(new w.Event('input',{bubbles:true}));assert.equal(category.value.length,40);assert.equal(d.getElementById('input-limit-hint').parentElement,modal);assert.equal(d.getElementById('input-limit-notice').parentElement,modal);
  const caption=d.getElementById('caption-test');caption.focus();caption.value='字'.repeat(1001);caption.dispatchEvent(new w.Event('input',{bubbles:true}));assert.equal(caption.value.length,1000);
  const number=d.getElementById('number-test');number.focus();number.value='1'.repeat(21);number.dispatchEvent(new w.Event('input',{bubbles:true}));assert.equal(number.value,'2');assert.match(d.getElementById('input-limit-hint').textContent,/0～12/);
  number.blur();assert.equal(d.getElementById('input-limit-hint').hidden,true);
  console.log(`PASS ${page}: bounded text fields, paste/input, IME, Unicode, dynamic dialogs, numeric entry and non-layout-shifting hints`);
 }finally{dom.window.close();}
}
