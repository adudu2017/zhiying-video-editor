import json
import logging
import os
import threading
import time
from .core import db, save_segments,video_row
from .storage import signed_url
from .ai import summarize, embeddings, AIError

log = logging.getLogger(__name__)


def asr_client():
    from tencentcloud.common import credential
    from tencentcloud.asr.v20190614 import asr_client as sdk
    cred = credential.Credential(os.environ['TENCENTCLOUD_SECRET_ID'], os.environ['TENCENTCLOUD_SECRET_KEY'], os.getenv('TENCENTCLOUD_TOKEN') or None)
    return sdk.AsrClient(cred, os.getenv('COS_REGION', 'ap-shanghai'))


def stage(job_id, text):
    with db() as c:
        c.execute('UPDATE jobs SET stage=?,updated=? WHERE id=?', (text, time.time(), job_id))


def step(job):
    video_id = job['video_id']
    if not video_row(video_id):raise AIError('视频不存在或已到期，停止分析')
    if job['kind'] == 'transcribe':
        from tencentcloud.asr.v20190614 import models
        if not job['remote_id']:
            stage(job['id'], '提交腾讯云语音识别')
            with db() as c:
                video = c.execute('SELECT * FROM videos WHERE id=?', (video_id,)).fetchone()
            req = models.CreateRecTaskRequest()
            req.from_json_string(json.dumps({'EngineModelType': os.getenv('ASR_ENGINE', '16k_zh'),
                'ChannelNum': 1, 'ResTextFormat': 3, 'SourceType': 0,
                'Url': signed_url(video['object_key'], 14400), 'SpeakerDiarization': 0}))
            response = asr_client().CreateRecTask(req)
            with db() as c:
                c.execute("UPDATE jobs SET remote_id=?,stage='语音识别处理中',updated=? WHERE id=?", (response.Data.TaskId, time.time(), job['id']))
            return False
        req = models.DescribeTaskStatusRequest()
        req.TaskId = job['remote_id']
        response = asr_client().DescribeTaskStatus(req)
        result = response.Data
        if result.Status in (0, 1):
            if time.time() - job['created'] > 4 * 3600:
                raise AIError('语音识别超过等待时限，请在腾讯云控制台检查任务')
            return False
        if result.Status != 2:
            raise AIError('腾讯云语音识别失败，请检查格式、音轨、权限和服务额度')
        rows = [{'start_ms': int(r.StartMs), 'end_ms': int(r.EndMs), 'text': r.FinalSentence}
                for r in (result.ResultDetail or []) if r.FinalSentence and r.EndMs > r.StartMs >= 0]
        if not rows:
            raise AIError('没有识别到带时间戳的语音，可手动导入字幕')
        save_segments(video_id, rows)
    elif job['kind'] == 'summarize':
        stage(job['id'], '提炼摘要与章节')
        with db() as c:
            rows = [dict(r) for r in c.execute('SELECT * FROM segments WHERE video_id=? ORDER BY start_ms', (video_id,))]
            version = c.execute('SELECT transcript_version FROM videos WHERE id=?', (video_id,)).fetchone()[0]
        if not rows:
            raise AIError('请先生成或导入字幕')
        summary, chapters = summarize(rows)
        with db() as c:
            c.execute('UPDATE videos SET summary=?,chapters=? WHERE id=? AND transcript_version=?',
                      (summary, json.dumps(chapters, ensure_ascii=False), video_id, version))
    elif job['kind'] == 'index':
        stage(job['id'], '建立语义索引')
        with db() as c:
            rows = [dict(r) for r in c.execute('SELECT id,text FROM segments WHERE video_id=? ORDER BY start_ms', (video_id,))]
        if not rows:
            raise AIError('请先生成或导入字幕')
        for start in range(0, len(rows), 16):
            batch = rows[start:start+16]
            vectors = embeddings([r['text'] for r in batch])
            if vectors is None:
                raise AIError('尚未配置语义向量服务')
            with db() as c:
                for r, v in zip(batch, vectors):
                    c.execute('UPDATE segments SET embedding=?,embedding_model=? WHERE id=?',
                              (json.dumps(v), os.environ['EMBEDDING_MODEL'], r['id']))
    return True


def loop(stop):
    # Exactly one application process owns this worker in the supplied deployment.
    with db() as c:
        c.execute("UPDATE jobs SET status='queued',stage='重启后恢复任务' WHERE status='running'")
    while not stop.is_set():
        with db() as c:
            row = c.execute("SELECT * FROM jobs WHERE status IN ('queued','running') AND updated<=? ORDER BY updated LIMIT 1", (time.time()-8,)).fetchone()
            if row:
                c.execute("UPDATE jobs SET status='running',updated=? WHERE id=?", (time.time(), row['id']))
        if not row:
            stop.wait(2)
            continue
        job = dict(row)
        try:
            done = step(job)
            with db() as c:
                c.execute('UPDATE jobs SET status=?,stage=CASE WHEN ? THEN ? ELSE stage END,updated=? WHERE id=?',
                          ('done' if done else 'running', done, '处理完成', time.time(), job['id']))
        except Exception as exc:
            # Do not log exception strings: cloud SDK errors may contain signed URLs.
            log.warning('Job %s failed (%s)', job['id'], type(exc).__name__)
            message = str(exc) if isinstance(exc, AIError) else '处理失败，请检查云服务配置和额度；修改配置后可重新提交'
            with db() as c:
                c.execute("UPDATE jobs SET status='failed',stage='处理失败',error=?,updated=? WHERE id=?", (message, time.time(), job['id']))


def start_worker():
    stop = threading.Event()
    thread = threading.Thread(target=loop, args=(stop,), daemon=True)
    thread.start()
    return stop, thread
