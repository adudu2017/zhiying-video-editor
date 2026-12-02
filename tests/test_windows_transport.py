import asyncio
import sys
from types import SimpleNamespace
import pytest
from companion.windows_transport import install

pytestmark=pytest.mark.skipif(sys.platform!='win32',reason='Windows companion I/O')

def test_original_proactor_reset_interrupts_cleanup():
    from asyncio.proactor_events import _ProactorBasePipeTransport
    errors=[];closed=[]
    def reset(_):raise ConnectionResetError(10054,'peer reset')
    t=SimpleNamespace(_called_connection_lost=False,_sock=SimpleNamespace(fileno=lambda:7,shutdown=reset,close=lambda:closed.append(True)),
        _server=None,_protocol=SimpleNamespace(connection_lost=lambda error:None))
    loop=asyncio.ProactorEventLoop();loop.set_exception_handler(lambda _,context:errors.append(context['exception']))
    try:
        loop.call_soon(_ProactorBasePipeTransport._call_connection_lost,t,None)
        loop.run_until_complete(asyncio.sleep(.01))
        assert isinstance(errors[0],ConnectionResetError) and not closed
    finally:loop.close()

def test_local_policy_uses_selector_and_preserves_real_exceptions():
    previous=asyncio.get_event_loop_policy()
    try:
        assert install()
        loop=asyncio.new_event_loop();errors=[]
        assert isinstance(loop,asyncio.SelectorEventLoop)
        loop.set_exception_handler(lambda _,context:errors.append(context['exception']))
        def error():raise ValueError('business failure')
        try:
            loop.call_soon(error)
            assert loop.run_until_complete(asyncio.sleep(.01,result='alive'))=='alive'
            assert len(errors)==1 and isinstance(errors[0],ValueError)
        finally:loop.close()
    finally:asyncio.set_event_loop_policy(previous)
