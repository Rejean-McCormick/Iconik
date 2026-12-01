"""Adapters publish approved assets only. No connector mutates canonical data."""
import json, shutil, tempfile, zipfile
from pathlib import Path
from .core import sha, write_json, now

class GenericConnector:
    def filename(self, task):return task['id']+'.webp'
    def manifest(self,project,items):return {'format':'iconik.assets/1.0','project':project['id'],'connector':project['connector'],'authority':'derived_non_authoritative','created':now(),'entries':items}
class KonstellationConnector(GenericConnector):
    # Flat slug.webp files for the proposed --symbols sidecar reader.
    pass
class EncykConnector(GenericConnector):
    # Generic manifest, pending the actual Encyk import contract.
    pass
CONNECTORS={'generic':GenericConnector(),'konstellation':KonstellationConnector(),'encyk':EncykConnector()}

def export_project(store,p):
    project=store.project(p); connector=CONNECTORS[project['connector']]
    folder=store.folder(p)/'exports'; folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        target=Path(tmp); entries=[]
        for t in store.inventory(p):
            h=t['approved']
            if not h:continue
            source=store.image(p,t['id'],h); data=source.read_bytes()
            if sha(data)!=h:raise ValueError('Image modified: '+t['id'])
            name=connector.filename(t); (target/name).write_bytes(data)
            entries.append({'id':t['id'],'label':t['label'],'source_ref':t['source_ref'],'surface_digest':t['surface_digest'],'path':name,'sha256':h,'bytes':len(data),'review_status':'approved'})
        if not entries:raise ValueError('No approved images.')
        write_json(target/'manifest.json',connector.manifest(project,entries))
        out=folder/'approved.zip'
        temp=target/'archive.zip'
        with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
            for f in target.iterdir():
                if f!=temp:z.write(f,f.name)
        temp.replace(out)
    return out
