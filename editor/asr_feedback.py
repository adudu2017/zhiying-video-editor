"""Safe, actionable ASR errors; raw dependency exceptions stay in server logs."""
import errno


ISSUES = {
    'no_audio': ('素材没有音轨', '请先试听原素材；换用含人声的视频或音频，也可导入 SRT 或手动添加字幕。'),
    'no_speech': ('没有识别到有效语音', '请试听确认有清晰人声。纯音乐、提示音、静音或过低的人声音量可能无法生成字幕；可更换素材或导入 SRT。'),
    'model_missing': ('本地语音模型尚未安装', '请联系管理员安装并检查本地语音模型，刷新页面后重试；也可先导入 SRT。'),
    'runtime_missing': ('本地语音识别依赖不可用', '请联系管理员检查 sherpa-onnx、OpenCC 及其运行依赖；Whisper 为可选依赖，修复后重试。'),
    'model_invalid': ('本地语音模型加载失败', '请联系管理员检查模型文件是否完整、配置是否匹配，修复后重新识别。'),
    'memory': ('语音识别可用内存不足', '请关闭占用内存较多的程序，或由管理员调整模型与任务并发后重试。'),
    'disk_full': ('处理磁盘空间不足', '请联系管理员清理处理目录所在磁盘，再重新识别。'),
    'permission': ('无法读写语音处理文件', '请联系管理员检查素材及处理目录的访问权限，再重试。'),
    'expired': ('素材已超过留存期限', '该素材不能继续识别。请使用仍在有效期内的素材，不要通过重试延长留存期限。'),
    'missing': ('素材文件缺失或不可用', '请检查素材是否被删除或移入回收站；恢复素材或重新导入完整文件后再识别。'),
    'decode': ('音频提取或解码失败', '请确认原文件可正常播放；可先转换为 MP4 / WAV 再导入。仍失败时请联系管理员查看任务日志。'),
    'timeout': ('媒体处理超过时限', '请尝试导入较短的源文件，或联系管理员检查处理资源；仅裁剪时间轴不会缩短源文件识别。'),
    'interrupted': ('任务执行被服务重启中断', '服务恢复后可重新识别；已校对字幕不会被自动替换。'),
    'cancelled': ('字幕识别已取消', '已有字幕保留。如仍需生成，可重新识别。'),
    'unknown': ('字幕识别未完成，具体原因需要查看任务日志', '可重试一次；若仍失败，请将任务编号提供给管理员排查，也可导入 SRT 继续编辑。'),
}


def issue(code):
    reason, action = ISSUES[code]
    return {'code': code, 'reason': reason, 'action': action}


def describe_error(error):
    text = str(error).lower()
    for code, (reason, _) in ISSUES.items():
        if reason.lower() in text:
            return issue(code)
    if isinstance(error, MemoryError) or any(s in text for s in ('out of memory', 'bad_alloc', 'cannot allocate memory')):
        return issue('memory')
    if isinstance(error, OSError) and (error.errno == errno.ENOSPC or getattr(error, 'winerror', None) == 112):
        return issue('disk_full')
    if isinstance(error, PermissionError):
        return issue('permission')
    if isinstance(error, (ImportError, ModuleNotFoundError)) or 'dll load failed' in text:
        return issue('runtime_missing')
    if any(s in text for s in ('到期', '留存期')):
        return issue('expired')
    if any(s in text for s in ('素材不存在', '文件缺失', '回收站')):
        return issue('missing')
    if '媒体处理失败' in text:
        return issue('decode')
    if '任务已取消' in text:
        return issue('cancelled')
    return issue('unknown')


def job_feedback(row):
    if row['kind'] != 'asr':
        return None
    if '到期' in (row.get('stage') or ''):
        return issue('expired')
    if row['status'] == 'cancelled':
        return issue('cancelled')
    if row['status'] == 'failed':
        return describe_error(row.get('error') or '')
    return None
