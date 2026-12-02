import vm from 'node:vm';
import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const code=await readFile(new URL('./static/audio-worklet.js',import.meta.url),'utf8');
for(const rate of [16000,44100,48000]){
 let Processor;const emitted=[];
 const context={sampleRate:rate,AudioWorkletProcessor:class{constructor(){this.port={postMessage:b=>emitted.push(new Int16Array(b))};}},registerProcessor:(_,p)=>Processor=p};
 vm.runInNewContext(code,context);const p=new Processor();
 for(let offset=0;offset<rate*2;offset+=128){const size=Math.min(128,rate*2-offset);p.process([[new Float32Array(size).fill(.25)]]);}
 assert.equal(emitted.length,2,`sampleRate ${rate}`);assert.equal(emitted[0].length,16000);assert.equal(emitted[0][500],8192);
}
console.log('PASS audio worklet 16k/44.1k/48k input -> exact one-second mono PCM16 frames.');
