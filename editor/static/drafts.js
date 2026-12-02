const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let token='',page=1,pages=1,status='all',query='',sequence=0,timer;
const safe=fn=>async(...args)=>{try{await fn(...args);}catch(e){toast(e.message);}};
function toast(s){$('toast').textContent=s;$('toast').hidden=false;setTimeout(()=>$('toast').hidden=true,5000);}
async function api(path,{method='GET',body}={}){const r=await fetch('/api'+path,{method,headers:{'Content-Type':'application/json','X-Editor-Token':token},body:body===undefined?undefined:JSON.stringify(body)});if(!r.ok){const d=await r.json();throw Error(typeof d.detail==='string'?d.detail:'操作失败，请重试');}return r.json();}
function dialog(title,html){$('dialog-title').textContent=title;$('dialog-body').innerHTML=html;if(!$('dialog').open)$('dialog').showModal();}
$('close-dialog').onclick=()=>$('dialog').close();
$('output-search').oninput=()=>{clearTimeout(timer);timer=setTimeout(safe(async()=>{query=$('output-search').value.trim();page=1;await load();}),250);};
$('refresh-outputs').onclick=safe(load);$('prev-page').onclick=safe(async()=>{page=Math.max(1,page-1);await load();});$('next-page').onclick=safe(async()=>{page=Math.min(pages,page+1);await load();});
function pagination(total){$('output-count').textContent=`共 ${total} 条`;$('page-label').textContent=`${page} / ${pages}`;$('prev-page').disabled=page<=1;$('next-page').disabled=page>=pages;}
async function load(){
 const seq=++sequence;const all=await api('/projects');if(seq!==sequence)return;
 const rows=all.filter(r=>r.project.name.toLowerCase().includes(query.toLowerCase()));pages=Math.max(1,Math.ceil(rows.length/24));page=Math.min(page,pages);pagination(rows.length);
 $('published').innerHTML=rows.slice((page-1)*24,page*24).map(r=>{const p=r.project,duration=p.clips.reduce((s,c)=>s+(c.end-c.start)/c.speed,0);return `<article class="panel output-card"><a class="output-cover" href="/?project=${r.id}" aria-label="编辑 ${esc(p.name)}"><img src="/api/projects/${r.id}/cover" alt="${esc(p.name)}封面" loading="lazy"><span class="format-tag">${p.clips.length} 个片段 · ${duration.toFixed(1)} 秒</span></a><div class="output-meta"><div class="output-title"><h2>${esc(p.name)}</h2><span class="pill">草稿</span></div><p class="note">更新于 ${new Date(r.updated*1000).toLocaleString()}</p><p class="note">${p.aspect} · ${p.resolution}p · ${p.subtitles.length} 条字幕</p><div class="output-actions"><a class="button primary" data-edit="${r.id}" href="/?project=${r.id}">继续编辑</a><button data-delete="${r.id}" class="danger-text">删除草稿</button></div></div></article>`;}).join('')||'<div class="empty-small">暂无匹配的草稿<p><a class="button" href="/">去创建作品</a></p></div>';
 $('published').querySelectorAll('img').forEach(img=>img.onerror=()=>{img.onerror=null;img.src='/static/draft-cover.svg';});
 $('published').querySelectorAll('[data-delete]').forEach(b=>b.onclick=()=>{const r=rows.find(r=>r.id===b.dataset.delete);dialog('删除草稿',`<p>删除“${esc(r.project.name)}”？此操作无法撤销，原始素材和已导出成品会保留。</p><div class="dialog-actions"><button id="delete-cancel">取消</button><button id="delete-confirm" class="primary">删除草稿</button></div>`);$('delete-cancel').onclick=()=>$('dialog').close();$('delete-confirm').onclick=safe(async()=>{const btn=$('delete-confirm');btn.disabled=true;try{await api('/projects/'+r.id+'?revision='+r.revision,{method:'DELETE'});if(localStorage.getItem('zhiying-mvp-last')===r.id)localStorage.removeItem('zhiying-mvp-last');$('dialog').close();await load();toast('草稿已删除');}finally{btn.disabled=false;}});});
}
async function init(){token=(await api('/config')).token;await load();}init().catch(e=>toast(e.message));
