"""Exact-snapshot patch, check-only by default. Never deploy."""
import argparse, hashlib, json, shutil
from pathlib import Path
from datetime import datetime
p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--apply',action='store_true');a=p.parse_args();root=a.root.resolve()
patch=json.loads(Path(__file__).with_name('patch.json').read_text(encoding='utf-8'))
if not root.is_dir():raise SystemExit('Repository not found.')
for rel,x in patch.items():
 f=root/rel
 if any(q.is_symlink() for q in [f,*f.parents] if q!=root and root in q.parents):raise SystemExit('Symbolic link rejected: '+rel)
 if x['sha256'] is None:
  if f.exists():raise SystemExit('New file already exists: '+rel+' — no files modified.')
 elif not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest()!=x['sha256']:raise SystemExit('Version mismatch: '+rel+' — no files modified.')
print('Exact version confirmed for',len(patch),'files (existing and new).')
if a.apply:
 backup=root/('iconik-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'));backup.mkdir()
 for rel,x in patch.items():
  if x['sha256'] is not None:
   b=backup/rel;b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/rel,b)
 (backup/'created-files.json').write_text(json.dumps([rel for rel,x in patch.items() if x['sha256'] is None]),encoding='utf-8')
 try:
  for rel,x in patch.items():
   f=root/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(x['content'].encode('utf-8'))
 except Exception:
  for rel,x in patch.items():
   if x['sha256'] is None:(root/rel).unlink(missing_ok=True)
   else:shutil.copy2(backup/rel,root/rel)
  raise
 print('Patch installed. Backup:',backup)
else:print('Check only. Add --apply to install.')
