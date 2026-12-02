// Scrubbing changes only the preview position, never the edit or save history.
export function bindPlayhead({head,ruler,scroller,getDuration,getZoom,getTime,pause,seek,canStart=()=>true}){
 let drag=null,scrollFrame=0;
 const position=x=>(x-ruler.getBoundingClientRect().left)/getZoom();
 const clamp=t=>Math.max(0,Math.min(getDuration(),t));
 function locate(){if(drag)seek(clamp(position(drag.x)-drag.grab));}
 function scroll(){
  if(!drag)return;
  const rect=scroller.getBoundingClientRect(),before=scroller.scrollLeft;
  if(rect.width){if(drag.x>rect.right-24)scroller.scrollLeft+=12;else if(drag.x<rect.left+100)scroller.scrollLeft-=12;}
  if(before!==scroller.scrollLeft)locate();
  scrollFrame=requestAnimationFrame(scroll);
 }
 function move(e){if(!drag||e.pointerId!==drag.pointer)return;e.preventDefault();drag.x=e.clientX;locate();}
 function stop(restoreOriginal=false){
  if(!drag)return;const original=drag.time,pointer=drag.pointer;drag=null;cancelAnimationFrame(scrollFrame);
  try{if(head.hasPointerCapture?.(pointer))head.releasePointerCapture(pointer);}catch{}
  window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',up);window.removeEventListener('pointercancel',cancel);window.removeEventListener('blur',cancel);document.removeEventListener('keydown',key,true);
  head.classList.remove('scrubbing');document.body.classList.remove('is-scrubbing');
  if(restoreOriginal)seek(original);
 }
 function up(e){if(!drag||e.pointerId!==drag.pointer)return;move(e);stop();}
 function cancel(){stop(true);}
 function key(e){if(e.key==='Escape'){e.preventDefault();e.stopPropagation();cancel();}}
 function start(e){
  if(e.button!==0||drag||!getDuration()||!canStart())return;
  e.preventDefault();e.stopPropagation();pause();
  const time=getTime();drag={pointer:e.pointerId,x:e.clientX,time,grab:e.currentTarget===head?position(e.clientX)-time:0};
  try{head.setPointerCapture?.(e.pointerId);}catch{}
  head.classList.add('scrubbing');document.body.classList.add('is-scrubbing');
  window.addEventListener('pointermove',move,{passive:false});window.addEventListener('pointerup',up);window.addEventListener('pointercancel',cancel);window.addEventListener('blur',cancel);document.addEventListener('keydown',key,true);
  head.focus({preventScroll:true});locate();scrollFrame=requestAnimationFrame(scroll);
 }
 head.onpointerdown=start;head.onlostpointercapture=cancel;ruler.onpointerdown=start;
 head.onkeydown=e=>{
  if(drag||!getDuration()||!canStart())return;
  const step=e.shiftKey?1:.04;
  const t=({ArrowLeft:()=>getTime()-step,ArrowRight:()=>getTime()+step,Home:()=>0,End:()=>getDuration()})[e.key];
  if(t){e.preventDefault();e.stopPropagation();pause();seek(clamp(t()));}
 };
 return {cancel,isDragging:()=>!!drag,destroy:()=>{stop();head.onpointerdown=null;head.onlostpointercapture=null;head.onkeydown=null;ruler.onpointerdown=null;}};
}
