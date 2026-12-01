import csv, hashlib, io, json, os, re, shutil, sys, tempfile, threading
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
STYLE = ('A single compact, instantly recognizable miniature sculpture representing the concept. '
         'One main object, at most two supporting elements, forming one unified composition. '
         'Smooth matte sculpted material, restrained natural colors, soft diffuse studio light, '
         'centered and isolated on a plain white background, generous margins. '
         'No scene, no landscape, no text, no lettering, no frame, no decorative clutter.')
ID = re.compile(r'[a-z0-9][a-z0-9_-]{0,99}\Z')
ENGINES = ('replicate-klein-4b','replicate-klein-9b','replicate-pro')

def ident(s):
    if not isinstance(s,str) or not ID.fullmatch(s): raise ValueError('Invalid identifier (lowercase letters, digits, hyphens or underscores).')
    return s

def write_json(path, obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name); f.write((json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode())
    try: os.replace(tmp,path)
    finally: tmp.unlink(missing_ok=True)

def read_json(p): return json.loads(p.read_text(encoding='utf-8'))
def sha(b): return hashlib.sha256(b).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self, root=ROOT/'workspace'):
        self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True); self.lock=threading.RLock()
    def folder(self,p): return self.root/'projects'/ident(p)
    def project(self,p): return read_json(self.folder(p)/'project.json')
    def projects(self): return [read_json(p) for p in sorted((self.root/'projects').glob('*/project.json'))]
    def create(self,p,label,style=STYLE, size=512, connector='generic'):
        p=ident(p); size=int(size)
        if size not in (256,384,512,768,1024): raise ValueError('Unsupported size.')
        if connector not in ('generic','konstellation','encyk'): raise ValueError('Unknown connector.')
        if not str(label).strip() or not str(style).strip(): raise ValueError('Name and style are required.')
        with self.lock:
            if (self.folder(p)/'project.json').exists(): raise ValueError('Project already exists.')
            doc={'id':p,'label':str(label),'style':str(style),'size':size,'connector':connector}
            write_json(self.folder(p)/'project.json',doc); write_json(self.folder(p)/'tasks.json',[])
        return doc
    def tasks(self,p): return read_json(self.folder(p)/'tasks.json')
    def import_tasks(self,p,rows):
        self.project(p)
        if not isinstance(rows,list) or len(rows)>20000: raise ValueError('Invalid catalog.')
        with self.lock:
            old={r['id']:r for r in self.tasks(p)}; seen=set()
            for r in rows:
                i=ident(r['id']); label=str(r['label']).strip()
                if i in seen or not label: raise ValueError('Duplicate identifier or empty label: '+i)
                seen.add(i)
                clean={'id':i,'label':label,'context':str(r.get('context','')),'composition':str(r.get('composition','')),'source_ref':str(r.get('source_ref','')),'surface_digest':str(r.get('surface_digest',''))}
                if i in old and old[i].get('source_ref') and clean['source_ref']!=old[i]['source_ref']: raise ValueError('Source identity changed: '+i)
                old[i]=clean
            write_json(self.folder(p)/'tasks.json',list(old.values()))
        return len(rows)
    def task(self,p,i):
        ident(i)
        for r in self.tasks(p):
            if r['id']==i:return r
        raise ValueError('Unknown concept.')
    def edit(self,p,i,composition):
        with self.lock:
            rows=self.tasks(p); self.task(p,i)
            for r in rows:
                if r['id']==i:r['composition']=str(composition)
            write_json(self.folder(p)/'tasks.json',rows)
    def prompt(self,p,i):
        t=self.task(p,i); pr=self.project(p)
        return f"Concept: {t['label']}. {t['context']}\nVisual composition: {t['composition'] or t['label']}.\n{pr['style']}"
    def record(self,p,i):
        f=self.folder(p)/'records'/f'{ident(i)}.json'
        return read_json(f) if f.exists() else {'versions':[],'approved':None}
    def image(self,p,i,v):
        if not re.fullmatch(r'[a-f0-9]{64}',v): raise ValueError('Invalid digest.')
        if not any(x['sha256']==v for x in self.record(p,i)['versions']): raise ValueError('Unknown image.')
        return self.folder(p)/'images'/f'{v}.webp'
    def save(self,p,i,blob,provider='import',prompt='',cutout=False):
        self.task(p,i); pr=self.project(p)
        from PIL import Image, ImageOps
        if len(blob)>16*1024*1024: raise ValueError('Image file is too large.')
        with Image.open(io.BytesIO(blob)) as im:
            if im.width*im.height>25_000_000: raise ValueError('Image dimensions are too large.')
            im=ImageOps.exif_transpose(im).convert('RGBA')
            if cutout:
                try: from rembg import remove
                except ImportError: raise ValueError('Background removal unavailable: install rembg[cpu].')
                im=remove(im)
            im.thumbnail((pr['size'],pr['size']),Image.Resampling.LANCZOS)
            canvas=Image.new('RGBA',(pr['size'],pr['size']),(0,0,0,0)); canvas.alpha_composite(im,((pr['size']-im.width)//2,(pr['size']-im.height)//2))
            out=io.BytesIO(); canvas.save(out,format='WEBP',quality=85,method=6)
        data=out.getvalue(); h=sha(data)
        with self.lock:
            rec=self.record(p,i); f=self.folder(p)/'images'/f'{h}.webp'; f.parent.mkdir(parents=True,exist_ok=True)
            if not f.exists(): f.write_bytes(data)
            if not any(v['sha256']==h for v in rec['versions']): rec['versions'].append({'sha256':h,'provider':provider,'prompt':prompt,'created':now(),'bytes':len(data),'size':pr['size'],'cutout':bool(cutout)})
            write_json(self.folder(p)/'records'/f'{i}.json',rec)
        return h
    def approve(self,p,i,h):
        self.task(p,i)
        with self.lock:
            rec=self.record(p,i)
            if h is not None and (not any(v['sha256']==h for v in rec['versions']) or not self.image(p,i,h).is_file()):raise ValueError('Unknown version.')
            rec['approved']=h; write_json(self.folder(p)/'records'/f'{i}.json',rec)
    def inventory(self,p): return [{**t,**self.record(p,t['id'])} for t in self.tasks(p)]
    def export(self,p):
        from .connectors import export_project
        with self.lock:return export_project(self,p)

def parse_csv(s):
    reader=csv.DictReader(io.StringIO(s.lstrip('\ufeff')),delimiter=';' if ';' in s.splitlines()[0] else ',')
    if not {'id','label'}.issubset(reader.fieldnames or []):raise ValueError('The id and label columns are required.')
    return list(reader)

def bootstrap(store):
    if not (store.folder('konstellation-light')/'project.json').exists():
        store.create('konstellation-light','Konstellation · Light + Full',connector='konstellation')
        store.import_tasks('konstellation-light',read_json(ROOT/'catalogues/konstellation-light.json'))
    # Preserve the original project ID, catalogue, images, and approvals on upgrade.
    existing=store.project('konstellation-light')
    if existing.get('label') in ('Konstellation-Light', 'Konstellation · Light + complet') and existing.get('connector')=='konstellation':
        existing['label']='Konstellation · Light + Full'
        write_json(store.folder('konstellation-light')/'project.json',existing)
    if not (store.folder('encyk')/'project.json').exists():store.create('encyk','Encyk',connector='encyk')

def generate(store,p,i,engine,token,cutout=False,reference=None):
    if engine not in ENGINES: raise ValueError('Unsupported engine.')
    if not token:raise ValueError('Replicate token is required.')
    # Reuse the proven provider transport from the preserved Ékole engine.
    sys.path.insert(0,str(ROOT/'compat/ekole')) if str(ROOT/'compat/ekole') not in sys.path else None
    from fournisseurs import replicate_image
    prompt=store.prompt(p,i)
    blob=replicate_image(engine,token,prompt,reference,aspect_ratio='1:1')
    return store.save(p,i,blob,engine,prompt,cutout)
