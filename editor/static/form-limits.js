// Shared limits for static controls and dynamically created subtitle/dialog fields.
(()=>{
 const composing=new WeakSet(),previous=new WeakMap();let current=null,noticeTimer;
 const textField=el=>el instanceof HTMLTextAreaElement||(el instanceof HTMLInputElement&&['text','search','email','url','tel','password'].includes(el.type));
 const editable=el=>el instanceof HTMLElement&&!el.disabled&&!el.readOnly;
 const help=document.createElement('div');help.id='input-limit-hint';help.hidden=true;help.setAttribute('role','status');document.body.append(help);
 function notice(message){let box=document.getElementById('input-limit-notice');if(!box){box=document.createElement('div');box.id='input-limit-notice';box.setAttribute('role','status');document.body.append(box);}const host=document.activeElement?.closest('dialog')||document.body;if(box.parentElement!==host)host.append(box);box.textContent=message;box.hidden=false;clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>box.hidden=true,3500);}
 function configure(el){if(!editable(el))return;if(textField(el)&&el.maxLength<0)el.maxLength=100;if(textField(el)&&!el.title)el.title=`最多 ${el.maxLength} 个字符`;if(el instanceof HTMLInputElement&&el.type==='number')el.dataset.inputLength='20';}
 function describe(el){if(textField(el))return `${el.value.length} / ${el.maxLength} 字符`;if(el.type==='number')return `范围 ${el.min||'不限'}～${el.max||'不限'} · 最多 20 个输入字符`;return '';}
 function update(){if(!current||!current.isConnected){help.hidden=true;return;}const message=describe(current);if(!message){help.hidden=true;return;}const r=current.getBoundingClientRect();help.textContent=message;help.hidden=false;help.style.left=Math.max(8,Math.min(innerWidth-280,r.left))+'px';help.style.top=Math.max(8,Math.min(innerHeight-42,r.bottom+5))+'px';}
 function enforce(el){if(!editable(el)||composing.has(el))return;configure(el);
  if(textField(el)&&el.maxLength>=0&&el.value.length>el.maxLength){let end=el.maxLength;const code=el.value.charCodeAt(end-1);if(code>=0xd800&&code<=0xdbff)end--;const cursor=el.selectionStart;el.value=el.value.slice(0,Math.max(0,end));if(cursor!==null)el.setSelectionRange(Math.min(cursor,end),Math.min(cursor,end));notice(`最多 ${el.maxLength} 个字符，超出部分未输入`);}
  if(el instanceof HTMLInputElement&&el.type==='number'&&el.value.length>20){el.value=previous.get(el)||'';notice('数字输入最多 20 个字符，请简化数值');}
  if(el instanceof HTMLInputElement&&el.type==='number')previous.set(el,el.value);
  update();
 }
 document.querySelectorAll('input,textarea').forEach(configure);
 const observer=new MutationObserver(records=>{for(const record of records)for(const node of record.addedNodes)if(node instanceof HTMLElement){if(node.matches('input,textarea'))configure(node);node.querySelectorAll('input,textarea').forEach(configure);}if(current&&!current.isConnected){current=null;help.hidden=true;}});observer.observe(document.body,{childList:true,subtree:true});
 document.addEventListener('focusin',e=>{const el=e.target;if(!editable(el)||(!textField(el)&&el.type!=='number'))return;configure(el);current=el;const host=el.closest('dialog')||document.body;if(help.parentElement!==host)host.append(help);previous.set(el,el.value);const ids=(el.getAttribute('aria-describedby')||'').split(/\s+/).filter(Boolean);if(!ids.includes(help.id))el.setAttribute('aria-describedby',[...ids,help.id].join(' '));update();});
 document.addEventListener('focusout',e=>{if(e.target!==current)return;current.setAttribute('aria-describedby',(current.getAttribute('aria-describedby')||'').split(/\s+/).filter(id=>id!==help.id).join(' '));current=null;help.hidden=true;});
 document.addEventListener('beforeinput',e=>{const el=e.target;if(!editable(el)||e.isComposing)return;configure(el);if(el.type==='number')previous.set(el,el.value);if(textField(el)&&e.data&&el.value.length-(el.selectionEnd-el.selectionStart)+e.data.length>el.maxLength)notice(`最多 ${el.maxLength} 个字符，超出部分未输入`);},true);
 document.addEventListener('paste',e=>{const el=e.target;if(!editable(el)||!textField(el))return;configure(el);const value=e.clipboardData?.getData('text')||'';if(el.value.length-(el.selectionEnd-el.selectionStart)+value.length>el.maxLength)notice(`最多 ${el.maxLength} 个字符，超出部分未输入`);},true);
 document.addEventListener('compositionstart',e=>composing.add(e.target),true);
 document.addEventListener('compositionend',e=>{composing.delete(e.target);enforce(e.target);},true);
 document.addEventListener('input',e=>{if(!e.isComposing)enforce(e.target);},true);
 document.addEventListener('change',e=>enforce(e.target),true);
 addEventListener('resize',update);document.addEventListener('scroll',update,true);
})();
