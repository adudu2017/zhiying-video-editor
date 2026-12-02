"""Read-only task check for explicit recovery of a non-listening installation."""
import importlib.util,json,sqlite3,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()
spec=importlib.util.spec_from_file_location('recovery_launch',root/'companion/launch.py')
launch=importlib.util.module_from_spec(spec);spec.loader.exec_module(launch)
home=launch.home().resolve()
settings_path=home/'settings.json'
settings=json.loads(settings_path.read_text('utf-8')) if settings_path.exists() else {}
folder=Path(settings.get('editor_data',str(home/'data/editor'))).resolve()
database=folder/'editor.db'
if not database.is_file():raise RuntimeError('无法确认工作区数据库，未执行恢复')
with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True,timeout=3) as c:
    active=c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
    publishing=c.execute("SELECT COUNT(*) FROM publications WHERE status IN ('publishing','uploading','pending')").fetchone()[0]
print(json.dumps({'active_jobs':active,'publishing':publishing,'workspace':str(home)}))
