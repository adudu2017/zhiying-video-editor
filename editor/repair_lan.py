"""Back up and repair the known pre-LAN editor middleware, using only stdlib."""
import ast
from datetime import datetime
from pathlib import Path
import re
import shutil


HOST_CHECK = '''    host=request.url.hostname
    allowed={'127.0.0.1','localhost','::1','testserver'}
    allowed.update(h.strip().lower() for h in os.getenv('EDITOR_ALLOWED_HOSTS','').split(',') if h.strip() and h.strip()!='*')
    local=(request.scope.get('server') or (None,))[0]
    try:
        address=ipaddress.ip_address(local)
        if not address.is_unspecified:allowed.add(str(address))
    except ValueError:
        pass
    if host not in allowed:
        return JSONResponse({'detail':'访问地址未获允许，请使用服务器 IP 或配置 EDITOR_ALLOWED_HOSTS'},403)
'''


def repair(source):
    pattern = r"(async def protect\(request,call_next\):\n)(.*?)(    origin=request.headers.get\('origin'\))"
    matches = list(re.finditer(pattern, source, re.S))
    if len(matches) != 1:
        raise ValueError('Unsupported server.py layout; no files changed. Use the complete updated source package.')
    block = matches[0].group(2)
    if '本地剪辑服务仅接受本机访问' not in block and 'EDITOR_ALLOWED_HOSTS' not in block:
        raise ValueError('Custom access policy found; refusing to overwrite it.')
    source = re.sub(pattern, lambda m: m.group(1) + HOST_CHECK + m.group(3), source, count=1, flags=re.S)
    if not re.search(r'^import ipaddress\s*$', source, re.M):
        # Insert after the module docstring (and any future imports).
        tree = ast.parse(source)
        line = 0
        for node in tree.body:
            if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)) or (isinstance(node, ast.ImportFrom) and node.module == '__future__'):
                line = node.end_lineno
            else:
                break
        lines = source.splitlines(keepends=True)
        lines.insert(line, 'import ipaddress\n')
        source = ''.join(lines)
    pattern = r"def health\(\): return \{[^\n]+\}"
    replacement = "def health(): return {'status':'ok','mode':'local-editor','version':'mvp-media-2','network_policy':'lan-v2'}"
    source, count = re.subn(pattern, replacement, source, count=1)
    if count != 1:
        raise ValueError('Unsupported health endpoint; no files changed.')
    ast.parse(source)
    return source


def main():
    target = Path(__file__).resolve().with_name('server.py')
    original = target.read_text(encoding='utf-8-sig')
    updated = repair(original)
    if updated == original:
        print('LAN policy already up to date. Restart the backend to load it.')
        return
    backup = target.with_name('server.py.lan-backup-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    shutil.copy2(target, backup)
    temporary = target.with_name('server.py.lan-patch.tmp')
    temporary.write_text(updated, encoding='utf-8')
    temporary.replace(target)
    print(f'Updated: {target}\nBackup: {backup}')
    print('Restart the backend and verify /healthz contains network_policy: lan-v2.')


if __name__ == '__main__':
    main()
