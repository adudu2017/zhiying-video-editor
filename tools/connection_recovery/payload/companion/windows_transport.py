"""Use socket-based Windows I/O for the single-user loopback companion.

CPython 3.12 Proactor can close the listening socket on transient AcceptEx errors.
Scope: this process only. Native FFmpeg uses subprocess.Popen in worker threads,
not asyncio subprocess/pipes. Do not apply this policy to a multi-user portal.
See https://docs.python.org/3.12/library/asyncio-platforms.html#windows
"""
import asyncio
import sys


def install():
    if sys.platform != 'win32':return False
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    return True
