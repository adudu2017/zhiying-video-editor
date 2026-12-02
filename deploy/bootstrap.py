"""Create a server-local configuration without printing any credentials."""
import hashlib
import os
from pathlib import Path
import secrets

root = Path(__file__).resolve().parent.parent
target = root / '.env'
if target.exists():
    raise SystemExit('.env already exists; preserved unchanged')
password = secrets.token_urlsafe(24)
salt = secrets.token_hex(16)
digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 600000).hex()
encoded = 'pbkdf2$600000$'+salt+'$'+digest
text = (root / '.env.example').read_text(encoding='utf-8')
text = text.replace('ADMIN_PASSWORD_HASH=', "ADMIN_PASSWORD_HASH='"+encoded+"'")
with target.open('x', encoding='utf-8') as f:
    os.chmod(target, 0o600)
    f.write(text)
secret = root / '.admin-password.txt'
with secret.open('x', encoding='utf-8') as f:
    os.chmod(secret, 0o600)
    f.write(password+'\n')
print('Created .env and .admin-password.txt with owner-only permissions. Credentials were not printed.')
