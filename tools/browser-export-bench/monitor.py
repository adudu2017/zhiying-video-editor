"""Sample only the launched job's process tree; RSS is not JS heap or GPU VRAM."""
import sys, time, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent/'pydeps'))
import psutil
root_pid, dest = int(sys.argv[1]), Path(sys.argv[2])
stop = dest.with_suffix('.stop')
start = time.monotonic()
rows = []
cpu = {}
while not stop.exists():
    try:
        root = psutil.Process(root_pid)
        processes = [root, *root.children(recursive=True)]
    except psutil.Error:
        break
    rss = private = 0
    for proc in processes:
        try:
            info = proc.memory_info(); rss += info.rss; private += getattr(info, 'private', 0)
            ct = proc.cpu_times(); cpu[proc.pid] = ct.user + ct.system
        except psutil.Error:
            pass
    rows.append({'seconds': round(time.monotonic()-start, 3), 'rss': rss, 'private': private,
                 'available': psutil.virtual_memory().available, 'processes': len(processes)})
    time.sleep(.25)
summary = {'sampling_interval_ms': 250, 'definition': 'sum of process-tree RSS; shared pages may be double-counted; GPU VRAM excluded',
           'baseline_rss': rows[0]['rss'] if rows else 0,
           'peak_rss': max((r['rss'] for r in rows), default=0),
           'peak_private': max((r['private'] for r in rows), default=0),
           'cpu_seconds_observed': sum(cpu.values()), 'samples': rows}
dest.write_text(json.dumps(summary), encoding='utf-8')

