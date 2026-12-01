"""Apply exact-snapshot patch only, never deploy. Back up original source files."""
import argparse,hashlib,json,shutil
from pathlib import Path
from datetime import datetime
p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--apply',action='store_true');a=p.parse_args();root=a.root.resolve()
patch=json.loads(Path(__file__).with_name('patch.json').read_text(encoding='utf-8'))
for rel,x in patch.items():
 f=root/rel
 if not f.is_file() or f.is_symlink() or hashlib.sha256(f.read_bytes()).hexdigest()!=x['sha256']:raise SystemExit('Version mismatch: '+rel+' — no files modified.')
print('Exact version confirmed for',len(patch),'files.')
if a.apply:
 backup=root/('iconik-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S'));backup.mkdir()
 for rel in patch:
  b=backup/rel;b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/rel,b)
 try:
  for rel,x in patch.items():(root/rel).write_bytes(x['content'].encode('utf-8'))
 except Exception:
  for rel in patch:shutil.copy2(backup/rel,root/rel)
  raise
 print('Patch installed. Backup:',backup)
else:print('Check only. Add --apply to install.')
