import ctypes
import sys
import pytest
from companion import process_guard as guard

pytestmark=pytest.mark.skipif(sys.platform!='win32',reason='Windows process supervisor')

@pytest.mark.parametrize('exit_code,expected',[(1,6),(0,1)])
def test_restarts_are_bounded_and_clean_exit_stops(tmp_path,monkeypatch,exit_code,expected):
    starts=[];delays=[];closed=[]
    class Kernel:
        def CreateMutexW(self,*_):ctypes.set_last_error(0);return 123
        def CloseHandle(self,h):closed.append(h)
    class Signal:
        def reset(self):pass
        def wait(self,seconds=0):
            if seconds:delays.append(seconds)
            return False
        def close(self):closed.append('signal')
    class Process:
        pid=42
        def __init__(self,*args,**kwargs):starts.append(args)
        def wait(self):return exit_code
    monkeypatch.setattr(guard,'kernel',Kernel)
    monkeypatch.setattr(guard,'StopSignal',Signal)
    monkeypatch.setattr(guard.subprocess,'Popen',Process)
    guard.supervise(['test-worker'],{},tmp_path,tmp_path/'guard.log')
    assert len(starts)==expected
    assert delays==([1,2,4,8,16] if exit_code else [])
    assert closed==['signal',123]
