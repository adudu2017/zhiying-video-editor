import os
from pathlib import Path
from .core import data_dir


def cos_client():
    from qcloud_cos import CosConfig, CosS3Client
    if not all(os.getenv(k) for k in ('COS_BUCKET', 'TENCENTCLOUD_SECRET_ID', 'TENCENTCLOUD_SECRET_KEY')):
        raise RuntimeError('COS 尚未配置，请设置存储桶和服务端访问凭据')
    return CosS3Client(CosConfig(
        Region=os.getenv('COS_REGION', 'ap-shanghai'),
        SecretId=os.environ['TENCENTCLOUD_SECRET_ID'], SecretKey=os.environ['TENCENTCLOUD_SECRET_KEY'],
        Token=os.getenv('TENCENTCLOUD_TOKEN') or None, Scheme='https'))


def local_path(key):
    root = (data_dir() / 'objects').resolve()
    path = (root / key).resolve()
    if root not in path.parents:
        raise ValueError('非法对象路径')
    return path


def put_file(key, source):
    if os.getenv('STORAGE_BACKEND', 'cos') == 'local':
        import shutil
        target = local_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    else:
        cos_client().upload_file(Bucket=os.environ['COS_BUCKET'], Key=key,
                                 LocalFilePath=str(source), PartSize=8, MAXThread=2)


def signed_url(key, seconds=900):
    return cos_client().get_presigned_url(Bucket=os.environ['COS_BUCKET'], Key=key,
                                         Method='GET', Expired=seconds)


def read_stream(key, start, end, backend=None):
    if (backend or os.getenv('STORAGE_BACKEND', 'cos')) == 'local':
        with local_path(key).open('rb') as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                block = f.read(min(262144, remaining))
                if not block:
                    break
                remaining -= len(block)
                yield block
    else:
        response = cos_client().get_object(Bucket=os.environ['COS_BUCKET'], Key=key,
                                          Range=f'bytes={start}-{end}')
        raw = response['Body'].get_raw_stream()
        try:
            while True:
                block = raw.read(262144)
                if not block:
                    break
                yield block
        finally:
            raw.close()
