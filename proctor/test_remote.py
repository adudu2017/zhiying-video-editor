"""Real loopback WebRTC transport + scoped WebSocket signaling integration."""
import asyncio
import json
import socket
import subprocess
import sys
import time
from pathlib import Path
import httpx
import numpy as np
import pytest
import websockets
from aiortc import RTCPeerConnection, RTCConfiguration, RTCSessionDescription, VideoStreamTrack, AudioStreamTrack
from av import VideoFrame

@pytest.fixture(scope='module')
def live_server():
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    origin=f'http://127.0.0.1:{port}'
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','proctor.remote_server:app','--host','127.0.0.1','--port',str(port),'--no-access-log','--no-proxy-headers'],cwd=Path(__file__).parent.parent,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    client=httpx.Client(base_url=origin,trust_env=False,timeout=10)
    try:
        for _ in range(80):
            try:
                if client.get('/healthz').status_code==200:break
            except httpx.ConnectError:pass
            time.sleep(.1)
        else:raise RuntimeError('remote server failed to start')
        client.headers['x-admin-token']=client.get('/api/admin/bootstrap').json()['token']
        yield client,origin
    finally:client.close();proc.terminate();proc.wait(timeout=10)

class ColorVideo(VideoStreamTrack):
    def __init__(self,rgb):super().__init__();self.rgb=rgb;self.count=0
    async def recv(self):
        pts,time_base=await self.next_timestamp();self.count+=1
        pixels=np.zeros((240,320,3),np.uint8);pixels[:]=self.rgb
        pixels[20:45,20+self.count%100:60+self.count%100]=255
        frame=VideoFrame.from_ndarray(pixels,format='rgb24');frame.pts=pts;frame.time_base=time_base;return frame

async def join(origin,room,role,token=None):
    ws=await websockets.connect(origin.replace('http','ws')+'/signal/'+room['id'],origin=origin,proxy=None)
    await ws.send(json.dumps({'role':role,'token':token or room['capabilities'][role]}));return ws

def create(client):return client.post('/api/admin/rooms',json={'name':'自动验证房间','mode':'simulation','minutes':5}).json()

def test_real_two_video_audio_transport_and_disconnect(live_server):
    client,origin=live_server;room=create(client)
    async def run():
        a=RTCPeerConnection(RTCConfiguration(iceServers=[]));b=RTCPeerConnection(RTCConfiguration(iceServers=[]));received=[];tasks=[];cw=vw=None
        async def read(track):
            frames=[]
            for _ in range(5):
                frame=await asyncio.wait_for(track.recv(),10)
                frames.append(frame)
            return track.kind,frames
        @b.on('track')
        def incoming(track):received.append(track);tasks.append(asyncio.create_task(read(track)))
        try:
            cw=await join(origin,room,'candidate');assert json.loads(await cw.recv())['type']=='welcome'
            vw=await join(origin,room,'viewer');assert json.loads(await vw.recv())['type']=='welcome'
            epoch=json.loads(await cw.recv())['epoch'];assert json.loads(await vw.recv())['type']=='ready'
            trans=[('camera',a.addTransceiver(ColorVideo([210,30,30]),direction='sendonly')),('screen',a.addTransceiver(ColorVideo([30,50,210]),direction='sendonly')),('microphone',a.addTransceiver(AudioStreamTrack(),direction='sendonly'))]
            await a.setLocalDescription(await a.createOffer())
            await cw.send(json.dumps({'type':'offer','epoch':epoch,'sdp':a.localDescription.sdp,'sources':{t.mid:name for name,t in trans}}))
            offer=json.loads(await vw.recv());assert set(offer['sources'].values())=={'camera','screen','microphone'}
            await b.setRemoteDescription(RTCSessionDescription(sdp=offer['sdp'],type='offer'))
            for t in b.getTransceivers():t.direction='recvonly'
            await b.setLocalDescription(await b.createAnswer())
            await vw.send(json.dumps({'type':'answer','epoch':epoch,'sdp':b.localDescription.sdp}))
            answer=json.loads(await cw.recv());await a.setRemoteDescription(RTCSessionDescription(sdp=answer['sdp'],type='answer'))
            results=await asyncio.wait_for(asyncio.gather(*tasks),15)
            assert sorted(k for k,_ in results)==['audio','video','video']
            colors=[frames[-1].to_ndarray(format='rgb24')[150,150].tolist() for kind,frames in results if kind=='video']
            assert any(c[0]>180 and c[2]<70 for c in colors)
            assert any(c[2]>180 and c[0]<70 for c in colors)
            assert all(len(frames)==5 for _,frames in results)
            assert a.connectionState==b.connectionState=='connected'
            await cw.send(json.dumps({'type':'track-state','epoch':epoch,'source':'screen','live':False}));assert json.loads(await vw.recv())['live'] is False
            await cw.close();assert json.loads(await vw.recv())['type']=='peer-left'
            return {'video_tracks':2,'audio_tracks':1,'decoded_frames_per_track':5,'red_camera_and_blue_screen_verified':True,'screen_stop_and_peer_leave':True}
        finally:
            for task in tasks:
                if not task.done():task.cancel()
            await a.close();await b.close()
            if cw:await cw.close()
            if vw:await vw.close()
    report=asyncio.run(run())
    report_path=Path('data/proctor/remote-transport-test.json');report_path.parent.mkdir(parents=True,exist_ok=True);report_path.write_text(json.dumps(report,indent=2),encoding='utf8')

def test_role_cross_room_and_duplicate_connections(live_server):
    client,origin=live_server;room=create(client);other=create(client)
    async def run():
        for target,role,token in [(room,'viewer',room['capabilities']['candidate']),(other,'viewer',room['capabilities']['viewer'])]:
            ws=await join(origin,target,role,token)
            with pytest.raises(websockets.exceptions.ConnectionClosed):await ws.recv()
            assert ws.close_code==4403
        cw=await join(origin,room,'candidate');await cw.recv()
        duplicate=await join(origin,room,'candidate');assert json.loads(await duplicate.recv())['type']=='error'
        vw=await join(origin,room,'viewer');await vw.recv();ready=json.loads(await vw.recv());await cw.recv()
        await vw.send(json.dumps({'type':'offer','epoch':ready['epoch'],'sdp':'invalid'}));assert json.loads(await vw.recv())['type']=='error'
        await cw.close();await vw.close();await duplicate.close()
    asyncio.run(run())

def test_admin_origin_and_revocation(live_server):
    client,origin=live_server;room=create(client)
    assert client.post('/api/admin/rooms',json={},headers={'x-admin-token':'wrong'}).status_code==403
    assert client.post('/api/admin/rooms',json={},headers={'origin':'https://evil.example'}).status_code==403
    assert client.get('/api/rooms/'+room['id'],headers={'x-room-token':'wrong'}).status_code==403
    async def run():
        with pytest.raises(websockets.exceptions.InvalidStatus):
            await websockets.connect(origin.replace('http','ws')+'/signal/'+room['id'],origin='https://evil.example',proxy=None)
        ws=await join(origin,room,'viewer');await ws.recv()
        response=await asyncio.to_thread(client.post,'/api/admin/rooms/'+room['id']+'/close')
        assert response.status_code==200
        assert json.loads(await ws.recv())['type']=='closed'
        invalid=await join(origin,room,'viewer')
        with pytest.raises(websockets.exceptions.ConnectionClosed):await invalid.recv()
        assert invalid.close_code==4403
        await ws.close();await invalid.close()
    asyncio.run(run())
