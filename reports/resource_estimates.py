"""Offline exam-analysis planning worksheet; NOT a system benchmark."""
import math
UTILIZATION=.60
RETENTION_DAYS=7
EXAM_HOURS=3
ANALYSIS_HOURS=12
RECORDING_MBPS=2
DECODE_CPU_MS=30 # Unmeasured video decode and audio resampling budget.
BASE=40+.27+10+DECODE_CPU_MS
VISION=BASE+40+5*20+2*80+.1*40+2*30
ASR_CPU_SECONDS_PER_ACTIVE_SECOND=.4
SPEECH_DUTY=.2
CONTENT_RULE_CPU_MS_PER_SECOND=2
CONTENT=VISION+1000*ASR_CPU_SECONDS_PER_ACTIVE_SECOND*SPEECH_DUTY+CONTENT_RULE_CPU_MS_PER_SECOND
CONTINUOUS=VISION+1000*ASR_CPU_SECONDS_PER_ACTIVE_SECOND+CONTENT_RULE_CPU_MS_PER_SECOND

def core_hours(n,ms,exam_hours=EXAM_HOURS):
    return n*exam_hours*ms/1000

def cores(n,ms,analysis_hours=ANALYSIS_HOURS):
    return math.ceil(core_hours(n,ms)/analysis_hours/UTILIZATION)

def recording_gb(n):
    return n*RECORDING_MBPS*EXAM_HOURS*3600/8/1000

def ingress_mbps(n,upload_hours=1):
    return n*RECORDING_MBPS*EXAM_HOURS/upload_hours

def snapshot():
    return {
      'version':'1.3',
      'classification':'planning assumptions, NOT verified capacity or hardware specifications',
      'architecture':'record locally; upload after exam; queue and analyze with bounded workers',
      'cpu_utilization_target':UTILIZATION,
      'exam_hours':EXAM_HOURS,
      'analysis_hours_after_upload':ANALYSIS_HOURS,
      'retention':{'days':RETENTION_DAYS,'starts_at':'exam ended_at','capacity_margin':.30},
      'decode_cpu_ms_per_media_second_unmeasured':DECODE_CPU_MS,
      'per_candidate_cpu_ms_per_media_second':{'A_basic':BASE,'B_visual':VISION,'C_asr_rules_20pct_speech':CONTENT,'C_100pct_speech':CONTINUOUS},
      'scale':[{
        'daily_candidates':n,
        'recorded_candidate_hours':n*EXAM_HOURS,
        'cpu_core_hours':{k:round(core_hours(n,v),3) for k,v in [('A',BASE),('B',VISION),('C',CONTENT)]},
        'cpu_core_equivalents_12h':{k:cores(n,v) for k,v in [('A',BASE),('B',VISION),('C',CONTENT),('C_continuous',CONTINUOUS)]},
        'cpu_core_equivalents_C_by_analysis_hours':{str(t):cores(n,CONTENT,t) for t in (6,12,24)},
        'upload_GB':recording_gb(n),
        'upload_1h_mbps_with_30pct_margin':ingress_mbps(n)*1.3,
        'upload_2h_mbps_with_30pct_margin':ingress_mbps(n,2)*1.3,
        'recording_7days_TB_with_30pct_margin':recording_gb(n)*RETENTION_DAYS*1.3/1000,
      } for n in (100,500,1000)]}

if __name__=='__main__':
    from pathlib import Path
    import json
    dest=Path(__file__).resolve().parent.parent/'data/proctor/full-resource-estimate.json'
    dest.write_text(json.dumps(snapshot(),indent=2),encoding='utf8')
    print(json.dumps(snapshot(),indent=2))
