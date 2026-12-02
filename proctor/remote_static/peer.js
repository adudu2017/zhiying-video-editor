export class PeerLink {
 constructor({role,send,onTrack=()=>{},onState=()=>{},iceServers=[],Peer=RTCPeerConnection}){this.role=role;this.send=send;this.onTrack=onTrack;this.onState=onState;this.iceServers=iceServers;this.Peer=Peer;this.pc=null;this.epoch=0;this.pending=[];this.sources={};}
 reset(epoch){this.close();this.epoch=epoch;const pc=this.pc=new this.Peer({iceServers:this.iceServers});pc.onicecandidate=e=>{if(e.candidate)this.send({type:'ice',epoch,candidate:e.candidate.toJSON()});};pc.onconnectionstatechange=()=>this.onState(pc.connectionState);pc.ontrack=e=>this.onTrack(this.sources[e.transceiver.mid],e.track);return pc;}
 async publish(epoch,streams){const pc=this.reset(epoch);const mappings=[];for(const [name,stream] of Object.entries(streams)){const track=stream.getTracks()[0];mappings.push([name,pc.addTransceiver(track,{direction:'sendonly',streams:[stream]})]);}await pc.setLocalDescription(await pc.createOffer());if(this.pc!==pc)return;this.send({type:'offer',epoch,sdp:pc.localDescription.sdp,sources:Object.fromEntries(mappings.map(([name,t])=>[t.mid,name]))});}
 async receive(message){if(message.epoch!==this.epoch||!this.pc)return;const pc=this.pc;if(message.type==='ice'){if(!pc.remoteDescription){this.pending.push(message.candidate);return;}await pc.addIceCandidate(message.candidate);return;}
  if(message.type==='offer'&&this.role==='viewer'){this.sources=message.sources;await pc.setRemoteDescription({type:'offer',sdp:message.sdp});for(const t of pc.getTransceivers())t.direction='recvonly';await pc.setLocalDescription(await pc.createAnswer());this.send({type:'answer',epoch:this.epoch,sdp:pc.localDescription.sdp});}
  if(message.type==='answer'&&this.role==='candidate')await pc.setRemoteDescription({type:'answer',sdp:message.sdp});
  if(pc.remoteDescription){for(const candidate of this.pending)await pc.addIceCandidate(candidate);this.pending=[];}
 }
 close(){if(this.pc){this.pc.ontrack=this.pc.onconnectionstatechange=this.pc.onicecandidate=null;this.pc.close();}this.pc=null;this.pending=[];this.sources={};}
}
