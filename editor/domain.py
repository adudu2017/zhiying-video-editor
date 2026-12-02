import math
import uuid
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

    @model_validator(mode='after')
    def browser_text_limits(self):
        # HTML maxlength and JavaScript string.length count UTF-16 code units.
        for name,field in type(self).model_fields.items():
            value=getattr(self,name)
            if not isinstance(value,str):continue
            maximum=next((m.max_length for m in field.metadata if getattr(m,'max_length',None) is not None),None)
            if maximum is not None and len(value.encode('utf-16-le','surrogatepass'))//2>maximum:
                raise ValueError(f'{name} 最多 {maximum} 个字符')
        return self


class Rect(Model):
    x: float = Field(default=.05, ge=0, le=1)
    y: float = Field(default=.05, ge=0, le=1)
    w: float = Field(default=.3, ge=.02, le=1)
    h: float = Field(default=.2, ge=.02, le=1)

    @model_validator(mode='after')
    def contained(self):
        if self.x+self.w>1.00001 or self.y+self.h>1.00001:
            raise ValueError('区域不能超出画面')
        return self


class Keyframe(Model):
    time: float = Field(ge=0)
    zoom: float = Field(default=1,ge=1,le=4)
    x: float = Field(default=.5,ge=0,le=1)
    y: float = Field(default=.5,ge=0,le=1)


class Redaction(Model):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    rect: Rect | None = None
    mute: bool = False
    label: str = Field(default='敏感内容',max_length=80)

    @model_validator(mode='after')
    def interval(self):
        if self.end<=self.start or (self.rect is None and not self.mute):
            raise ValueError('脱敏区域或时间无效')
        return self


class Clip(Model):
    id: str = Field(default_factory=lambda:uuid.uuid4().hex,pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    asset: str = Field(pattern=r'^[a-f0-9]{24}$')
    start: float = Field(default=0, ge=0)
    end: float = Field(gt=0)
    speed: float = Field(default=1, ge=.25, le=4)
    volume: float = Field(default=1, ge=0, le=2)
    rotation: Literal[0,90,180,270] = 0
    fit: Literal['contain','cover'] = 'contain'
    fade: float = Field(default=0, ge=0, le=2)
    brightness: float = Field(default=0, ge=-.5, le=.5)
    contrast: float = Field(default=1, ge=.5, le=2)
    saturation: float = Field(default=1, ge=0, le=2)
    denoise: bool = False
    mute: bool = False
    blur: Rect | None = None
    keyframes: list[Keyframe] = Field(default_factory=list,max_length=100)
    redactions: list[Redaction] = Field(default_factory=list,max_length=2000)
    locked: bool = False

    @model_validator(mode='after')
    def interval(self):
        if self.end-self.start<.1:
            raise ValueError('片段至少保留 0.1 秒')
        if len({k.time for k in self.keyframes})!=len(self.keyframes):
            raise ValueError('同一时刻只能有一个关键帧')
        return self

    @property
    def duration(self):
        return (self.end-self.start)/self.speed


class Subtitle(Model):
    id: str | None = Field(default=None,pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(min_length=1, max_length=1000)

    @model_validator(mode='after')
    def interval(self):
        if self.end<=self.start:
            raise ValueError('字幕结束时间必须大于开始时间')
        return self


class CaptionAnchor(Subtitle):
    id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    clip_id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    group_id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,64}$')


class Overlay(Model):
    asset: str = Field(pattern=r'^[a-f0-9]{24}$')
    start: float = Field(default=0, ge=0)
    source_start: float = Field(default=0, ge=0)
    duration: float = Field(gt=0)
    x: float = Field(default=.68, ge=0, le=.95)
    y: float = Field(default=.05, ge=0, le=.95)
    width: float = Field(default=.28, ge=.05, le=1)


class Music(Model):
    asset: str = Field(pattern=r'^[a-f0-9]{24}$')
    volume: float = Field(default=.2, ge=0, le=1)
    start: float = Field(default=0, ge=0)
    loop: bool = True
    fade: float = Field(default=1, ge=0, le=5)


class AudioTrack(Model):
    id: str = Field(default_factory=lambda:uuid.uuid4().hex,pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    asset: str = Field(pattern=r'^[a-f0-9]{24}$')
    role: Literal['voice','music','effect'] = 'music'
    start: float = Field(default=0,ge=0,le=21600)
    source_start: float = Field(default=0,ge=0)
    source_end: float = Field(gt=0)
    duration: float = Field(gt=0,le=21600)
    volume: float = Field(default=.3,ge=0,le=1)
    mute: bool = False
    loop: bool = False
    fade_in: float = Field(default=0,ge=0,le=5)
    fade_out: float = Field(default=0,ge=0,le=5)

    @model_validator(mode='after')
    def interval(self):
        if self.source_end-self.source_start<.1 or self.duration<.1:raise ValueError('音轨至少保留 0.1 秒')
        if not self.loop and self.duration>self.source_end-self.source_start+.01:raise ValueError('非循环音轨不能超过所选源音频长度')
        return self


class Project(Model):
    name: str = Field(default='未命名培训视频', min_length=1, max_length=100)
    clips: list[Clip] = Field(default_factory=list, max_length=200)
    subtitles: list[Subtitle] = Field(default_factory=list, max_length=5000)
    caption_memory: list[CaptionAnchor] | None = Field(default=None,max_length=20000)
    overlays: list[Overlay] = Field(default_factory=list, max_length=8)
    music: Music | None = None
    audio_tracks: list[AudioTrack] = Field(default_factory=list,max_length=16)
    aspect: Literal['16:9','9:16','1:1'] = '16:9'
    resolution: Literal[480,720,1080] = 720
    title: str = Field(default='', max_length=200)
    title_duration: float = Field(default=4, ge=.1, le=60)
    watermark: str = Field(default='知映 · 企业培训', max_length=100)
    subtitle_size: int = Field(default=30, ge=16, le=64)
    subtitle_color: Literal['white','yellow'] = 'white'
    burn_subtitles: bool = True
    normalize_audio: bool = False

    @model_validator(mode='after')
    def unique_clips(self):
        if len({c.id for c in self.clips})!=len(self.clips):
            raise ValueError('片段标识重复')
        if len({c.id for c in self.audio_tracks})!=len(self.audio_tracks):raise ValueError('音轨标识重复')
        return self

    @property
    def duration(self):
        return sum(c.duration for c in self.clips)

    def asset_ids(self):
        return {c.asset for c in self.clips} | {o.asset for o in self.overlays} | {t.asset for t in self.audio_tracks} | ({self.music.asset} if self.music else set())


def map_transcript(clips, transcripts):
    """Map source timestamps to edited output, respecting trims, speed and repeats."""
    result=[]; offset=0
    for clip in clips:
        for row in transcripts.get(clip.asset,[]):
            start=max(clip.start,float(row['start'])); end=min(clip.end,float(row['end']))
            if end>start:
                result.append({'start':round(offset+(start-clip.start)/clip.speed,3),
                               'end':round(offset+(end-clip.start)/clip.speed,3),'text':row['text']})
        offset+=clip.duration
    return sorted(result,key=lambda x:x['start'])


def cut_subtitles(rows, start, end):
    """Ripple-delete output time, clipping/splitting captions without negative ranges."""
    result=[]
    for row in rows:
        for a,b,shift in ((row.start,min(row.end,start),0),(max(row.start,end),row.end,end-start)):
            if b>a:
                result.append(Subtitle(start=a-shift,end=b-shift,text=row.text))
    return result
