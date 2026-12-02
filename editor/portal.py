"""Static web/distribution portal. Intentionally imports no editor compute modules."""
import json
import os
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .companion_version import VERSION
try:
    from .companion_version import MINIMUM_COMPANION_VERSION
except ImportError:  # Distribution-only patch supports older compatible portals.
    MINIMUM_COMPANION_VERSION='1.1.0'
from . import portal_transfers

ROOT=Path(__file__).resolve().parent
@asynccontextmanager
async def lifespan(app):
    portal_transfers.initialize()
    yield

app=FastAPI(title='知映网页门户',docs_url=None,redoc_url=None,lifespan=lifespan)
app.include_router(portal_transfers.router)


def downloads():return Path(os.getenv('EDITOR_DOWNLOADS',str(ROOT.parent/'output/local-companion/downloads'))).resolve()


@app.middleware('http')
async def headers(request,call_next):
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: http://127.0.0.1:17877; media-src 'self' blob: http://127.0.0.1:17877; connect-src 'self' http://127.0.0.1:17877; frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
    if request.url.path.startswith('/api/') or request.url.path in ('/','/tasks','/library','/drafts'):response.headers['Cache-Control']='no-store'
    return response


@app.get('/healthz')
def health():return {'status':'ok','mode':'web-portal','compute':False,'version':VERSION}


@app.get('/api/runtime')
def runtime():return {'mode':'companion','base':'http://127.0.0.1:17877','protocol':1,'minimum_version':MINIMUM_COMPANION_VERSION,'latest_version':VERSION}


@app.get('/api/installer')
def installer():
    from .installer_download import offline_info
    return offline_info(downloads())


@app.get('/downloads/{filename}')
def download(filename:str,request:Request):
    if filename=='zhiying-install.zip':
        from .installer_download import offline_download
        return offline_download(downloads())
    if Path(filename).name!=filename or filename not in ('zhiying-companion-setup.exe','manifest.json','INSTALL.txt'):
        raise HTTPException(404)
    path=downloads()/filename
    if not path.is_file():raise HTTPException(404,'安装包尚未准备好')
    return FileResponse(path,filename=filename)


@app.get('/')
@app.get('/drafts')
@app.get('/library')
@app.get('/tasks')
def index():return FileResponse(ROOT/'web-dist/index.html')


app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
app.mount('/editor-assets',StaticFiles(directory=ROOT/'web-dist/editor-assets',check_dir=False),name='editor-assets')
