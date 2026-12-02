import { existsSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const checkScript = fileURLToPath(new URL('./runtime_check.py', import.meta.url));
function validate(python) {
  execFileSync(python, [checkScript], { encoding: 'utf8', windowsHide: true, stdio: 'pipe' });
  return python;
}

export function editorPython() {
  if (process.env.EDITOR_PYTHON) return validate(process.env.EDITOR_PYTHON);
  const local = path.resolve('.tools/poetry/Scripts/poetry.exe');
  const poetry = existsSync(local) ? local : 'poetry';
  try {
    const python = execFileSync(poetry, ['env', 'info', '--executable'], { encoding: 'utf8', windowsHide: true, stdio: 'pipe' }).trim();
    if (existsSync(python)) return validate(python);
  } catch { /* Explain setup below instead of using an unrelated Python. */ }
  for (const folder of ['.venv312', '.venv']) {
    const python = path.resolve(folder, process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
    if (!existsSync(python)) continue;
    try {
      validate(python);
      console.warn(`Using existing ${folder} environment; no packages were changed.`);
      return python;
    } catch { /* Try the next project environment. */ }
  }
  throw Error('No usable editor environment. Run poetry env use 3.12 and poetry install --with dev, or set EDITOR_PYTHON; see POETRY.md.');
}

export function editorFfmpeg() {
  return execFileSync(editorPython(), ['-c', 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())'], { encoding: 'utf8', windowsHide: true }).trim();
}
