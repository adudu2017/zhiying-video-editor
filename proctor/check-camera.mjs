import assert from 'node:assert/strict';
import {createCameraSource} from './static/camera-source.js';

// A preview may be hidden or black; analysis must never read it.
let drawn=null,closed=0,removed=0,plays=0;
const track={readyState:'live',muted:false};const stream={getVideoTracks:()=>[track]};
const bitmap={width:1280,height:720,close(){closed++;}};
const canvas={getContext:()=>({drawImage(source){drawn=source;}}),toBlob:fn=>fn(new Blob(['jpeg']))};
const doc={createElement(name){assert.equal(name,'canvas');return canvas;},querySelector(){throw Error('must not read UI preview');}};
const capture=createCameraSource(stream,{doc,ImageCaptureClass:class{constructor(t){assert.equal(t,track);}async grabFrame(){return bitmap;}}});
assert.equal((await capture.jpeg()).size,4);assert.equal(drawn,bitmap);assert.equal(closed,1);assert.equal(canvas.width,640);assert.equal(canvas.height,360);
capture.dispose();await assert.rejects(capture.jpeg(),/尚未就绪/);
const video={videoWidth:640,videoHeight:480,readyState:2,paused:true,setAttribute(){},async play(){plays++;this.paused=false;},pause(){},remove(){removed++;}};
const fallbackDoc={body:{append(v){assert.equal(v,video);}},createElement(name){return name==='video'?video:canvas;}};
const fallback=createCameraSource(stream,{doc:fallbackDoc,ImageCaptureClass:null});
await fallback.jpeg();assert.equal(drawn,video);assert.ok(plays>=1);assert.equal(video.className,'analysis-camera-source');fallback.dispose();assert.equal(video.srcObject,null);assert.equal(removed,1);
console.log('PASS track-direct frame capture, independence from hidden preview, bitmap cleanup and dedicated-video fallback.');
