// Analysis reads the camera track, never the visible preview element. A hidden
// preview can stop painting while MediaRecorder continues receiving valid video.
export function createCameraSource(stream,{doc=document,ImageCaptureClass=globalThis.ImageCapture}={}){
 const track=stream.getVideoTracks()[0];
 if(!track)throw Error('摄像头没有视频轨道');
 const capture=ImageCaptureClass?new ImageCaptureClass(track):null;
 let video=null,disposed=false;
 if(!capture){
  video=doc.createElement('video');video.muted=true;video.autoplay=true;video.playsInline=true;video.className='analysis-camera-source';video.setAttribute('aria-hidden','true');video.srcObject=stream;doc.body.append(video);
  video.play().catch(()=>{});
 }
 return {
  method:capture?'摄像头轨道直接取帧':'独立采集视频取帧',
  async jpeg(){
   if(disposed||track.readyState!=='live'||track.muted)throw Error('摄像头轨道尚未就绪');
   let frame=null,timer=null,expired=false;
   try{
    if(capture){
     const pending=capture.grabFrame().then(b=>{if(expired){b.close();throw Error('取帧超时');}return b;});
     frame=await Promise.race([pending,new Promise((_,reject)=>{timer=setTimeout(()=>{expired=true;reject(Error('摄像头取帧超时，请检查设备'));},4000);})]);
    }else{
     if(video.paused)await video.play();
     if(video.readyState<2||!video.videoWidth)throw Error('正在等待摄像头有效视频帧');
     frame=video;
    }
    const width=frame.width||frame.videoWidth,height=frame.height||frame.videoHeight;
    if(!width||!height)throw Error('摄像头返回无效画面尺寸');
    const canvas=doc.createElement('canvas');canvas.width=640;canvas.height=Math.round(height*640/width);canvas.getContext('2d').drawImage(frame,0,0,canvas.width,canvas.height);
    const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',.8));
    if(!blob)throw Error('摄像头画面编码失败');
    return blob;
   }finally{if(timer)clearTimeout(timer);if(capture&&frame)frame.close();}
  },
  dispose(){disposed=true;if(video){video.pause();video.srcObject=null;video.remove();video=null;}}
 };
}
