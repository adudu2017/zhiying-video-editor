// Downsample microphone input to mono 16k PCM16, emit one second at a time.
class PCM16 extends AudioWorkletProcessor {
  constructor(){super();this.buffer=new Int16Array(16000);this.index=0;this.phase=0;this.sum=0;this.count=0;}
  process(inputs){
    const input=inputs[0]?.[0];if(!input)return true;
    for(const x of input){this.sum+=x;this.count++;this.phase+=16000;
      if(this.phase>=sampleRate){this.phase-=sampleRate;const v=Math.max(-1,Math.min(1,this.sum/this.count));this.buffer[this.index++]=Math.round(v*(v<0?32768:32767));this.sum=0;this.count=0;
        if(this.index===16000){this.port.postMessage(this.buffer.buffer,[this.buffer.buffer]);this.buffer=new Int16Array(16000);this.index=0;}
      }
    }return true;
  }
}
registerProcessor('pcm16',PCM16);
