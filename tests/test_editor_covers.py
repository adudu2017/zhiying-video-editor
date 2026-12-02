import io
from PIL import Image, ImageStat
from test_editor import client
from editor.media import run, cover_image
from editor.store import data_dir


def black_intro(tmp_path):
    video=tmp_path/'intro.mp4'
    run(['-f','lavfi','-i','color=black:s=320x180:r=10:d=3','-f','lavfi','-i','color=red:s=320x180:r=10:d=3','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-c:v','libx264','-pix_fmt','yuv420p',str(video)],tmp_path,timeout=30)
    return video


def test_skips_black_intro_and_reuses_cache(tmp_path):
    video=black_intro(tmp_path);target=tmp_path/'cover.jpg'
    image=Image.open(cover_image(video,target));assert image.getpixel((240,135))[0]>200
    before=target.stat().st_mtime_ns
    assert cover_image(video,target)==target and target.stat().st_mtime_ns==before


def test_existing_asset_cover_cache_is_replaced(client,tmp_path):
    video=black_intro(tmp_path)
    a=client.post('/api/assets?name=intro.mp4',content=video.read_bytes()).json()
    Image.new('RGB',(480,270),'black').save(data_dir()/'covers'/f"asset-v2-{a['id']}.jpg")
    response=client.get('/api/assets/'+a['id']+'/cover')
    assert response.status_code==200
    assert Image.open(io.BytesIO(response.content)).getpixel((240,135))[0]>200


def test_black_only_has_visible_placeholder_and_trim_bounds(tmp_path):
    video=black_intro(tmp_path)
    image=Image.open(cover_image(video,tmp_path/'black.jpg',start=0,end=2))
    assert ImageStat.Stat(image.convert('L')).stddev[0]>10
    r,g,b=image.getpixel((20,20));assert abs(r-g)<20 and abs(g-b)<20  # neutral placeholder, not red content outside the trim
    red=Image.open(cover_image(video,tmp_path/'trim.jpg',start=3.5,end=5))
    assert red.getpixel((240,135))[0]>200


def test_project_trim_and_finished_output_covers(client,tmp_path):
    from editor.domain import Project,Clip
    from test_editor_media_mvp import complete
    video=black_intro(tmp_path)
    a=client.post('/api/assets?name=intro.mp4',content=video.read_bytes()).json()
    project=Project(clips=[Clip(asset=a['id'],start=0,end=2)],watermark='')
    saved=client.post('/api/projects',json=project.model_dump()).json()
    cover=Image.open(io.BytesIO(client.get(f"/api/projects/{saved['id']}/cover").content))
    r,g,b=cover.getpixel((20,20));assert abs(r-g)<20
    project.clips[0].end=6
    jid,_=complete(client,'export',project)
    Image.new('RGB',(480,270),'black').save(data_dir()/'covers'/f'output-v2-{jid}.jpg')
    response=client.get(f'/api/outputs/{jid}/cover');assert response.status_code==200
    assert Image.open(io.BytesIO(response.content)).getpixel((240,135))[0]>200
