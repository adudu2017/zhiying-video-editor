"""Per-user Windows supervisor: bounded crash recovery, clean exits stay stopped."""
import ctypes
import logging
import subprocess
import time
from pathlib import Path

NAME='Local\\ZhiyingCompanionSupervisor17877'
STOP='Local\\ZhiyingCompanionStop17877'
logger=logging.getLogger(__name__)


def kernel():
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p];k.CreateMutexW.restype=ctypes.c_void_p
    k.OpenMutexW.argtypes=[ctypes.c_ulong,ctypes.c_int,ctypes.c_wchar_p];k.OpenMutexW.restype=ctypes.c_void_p
    k.CreateEventW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_wchar_p];k.CreateEventW.restype=ctypes.c_void_p
    for name in ('CloseHandle','SetEvent','ResetEvent'):
        getattr(k,name).argtypes=[ctypes.c_void_p]
    k.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_ulong]
    return k


class StopSignal:
    def __init__(self):
        self.k=kernel();self.handle=self.k.CreateEventW(None,True,False,STOP)
        if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
    def reset(self):self.k.ResetEvent(self.handle)
    def set(self):self.k.SetEvent(self.handle)
    def wait(self,seconds=0):return self.k.WaitForSingleObject(self.handle,int(seconds*1000))==0
    def close(self):self.k.CloseHandle(self.handle)


def running():
    k=kernel();handle=k.OpenMutexW(0x00100000,False,NAME)
    if not handle:return False
    k.CloseHandle(handle);return True


def stop_guard(timeout=15):
    signal=StopSignal()
    try:
        signal.set();deadline=time.monotonic()+timeout
        while running() and time.monotonic()<deadline:time.sleep(.1)
        return not running()
    finally:signal.close()


def supervise(command,environment,working_directory,logfile):
    k=kernel();mutex=k.CreateMutexW(None,True,NAME);exists=ctypes.get_last_error()==183
    if not mutex:raise ctypes.WinError(ctypes.get_last_error())
    if exists:k.CloseHandle(mutex);return
    signal=StopSignal()
    try:
        signal.reset()
        logger.warning('Compute supervisor started; maximum crash recoveries: 5')
        # Initial attempt + at most five recovery attempts. Stop on any clean exit.
        for attempt in range(6):
            if signal.wait():return
            started=time.monotonic()
            with Path(logfile).open('ab') as log:
                child=subprocess.Popen(command,cwd=working_directory,env=environment,
                    stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                code=child.wait()
            if code==0 or signal.wait():return
            logger.error('Compute process exited unexpectedly: pid=%s code=%s uptime=%.1fs attempt=%s/6',
                         child.pid,code,time.monotonic()-started,attempt+1)
            if attempt==5:
                logger.error('Automatic recovery limit reached; inspect companion.log before restarting')
                return
            if signal.wait(min(16,2**attempt)):return
    finally:
        signal.close();k.CloseHandle(mutex)
