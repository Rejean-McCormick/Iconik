"""Pont *optionnel* Atelier-Images -> Visite Studio (localhost, jeton secret).

N'écrit jamais dans les collections existantes de l'Atelier. L'API classique
et son exigence Origin + X-Atelier-Session restent inchangées.
"""
from __future__ import annotations
from io import BytesIO
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
from threading import Lock, Thread
from datetime import datetime

KEY_RE = re.compile(r'^[a-z0-9][a-z0-9-]{1,60}$')
TOKEN_HEADER = 'X-Visite-Studio-Token'


def studio_home():
    custom = os.environ.get('VISITE_STUDIO_HOME', '').strip()
    if custom:
        return Path(custom).expanduser().resolve()
    if os.name == 'nt':
        return Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local'))) / 'VisiteStudio'
    return Path.home()/'.local'/'share'/'VisiteStudio'


class Bridge:
    def __init__(self, root=None):
        self.root = Path(root) if root is not None else studio_home()
        self.root.mkdir(parents=True, exist_ok=True)
        self.token_path = self.root/'.atelier-bridge-token'
        self.endpoint_path = self.root/'atelier-bridge.json'
        self.images = self.root/'images_ia'
        self.lock = Lock()
        self.job = {'state':'idle'}
        self._token = None
        self._instance = secrets.token_hex(12)

    def token(self):
        if self._token:
            return self._token
        try:
            with self.token_path.open('x', encoding='ascii') as out:
                os.chmod(self.token_path, 0o600)
                out.write(secrets.token_hex(32)+'\n')
        except FileExistsError:
            pass
        secret = self.token_path.read_text(encoding='ascii').strip()
        if not re.fullmatch('[a-f0-9]{64}', secret):
            raise ValueError('Jeton Visite Studio invalide ; corriger ce fichier local avant le démarrage.')
        self._token = secret
        return secret

    def authorized(self, headers, client, port):
        if client != '127.0.0.1':
            return False
        if headers.get('Host') != f'127.0.0.1:{port}':
            return False
        if headers.get('Origin'):
            return False
        return secrets.compare_digest(headers.get(TOKEN_HEADER,''),self.token())

    def publish(self, port):
        self.token()
        doc={'format':'visite-studio-atelier-bridge/1', 'url':f'http://127.0.0.1:{port}', 'instance':self._instance}
        self.endpoint_path.write_text(json.dumps(doc,ensure_ascii=False),encoding='utf-8')

    def unpublish(self):
        try:
            if json.loads(self.endpoint_path.read_text(encoding='utf-8')).get('instance')==self._instance:
                self.endpoint_path.unlink(missing_ok=True)
        except (OSError,ValueError):
            pass

    def status(self, engines):
        with self.lock:
            state=dict(self.job)
        return {'format':'visite-studio-atelier-bridge/1', 'online':True,
                'engines':[{'id':key, 'name':e['name'],'mode':e['mode']} for key,e in engines.items()],
                'job':state}

    def start(self, body, *, engines, generator, generation, suppliers, lock_file, run_lock, active_check):
        if not isinstance(body,dict):raise ValueError('Requête de génération invalide.')
        tour = body.get('tour_id','');image_id=body.get('image_id','')
        if not isinstance(tour,str) or not KEY_RE.fullmatch(tour) or not isinstance(image_id,str) or not KEY_RE.fullmatch(image_id):
            raise ValueError('Identifiant de visite ou image invalide.')
        prompt = body.get('prompt','')
        if not isinstance(prompt,str) or not 30<=len(prompt)<=3200 or '\x00' in prompt:
            raise ValueError('Prompt invalide (30 à 3 200 caractères).')
        engine=body.get('engine','')
        if engine not in engines:raise ValueError('Moteur Atelier-Images inconnu.')
        if not body.get('approved') is True:
            raise ValueError('La génération et ses coûts éventuels exigent une confirmation explicite.')
        mode=engines[engine]['mode']
        if mode=='upload':raise ValueError('Sélectionner un moteur cloud ou un profil ComfyUI enregistré, sans workflow téléversé.')
        account=body.get('account','')
        token=body.get('token','')
        if not isinstance(account,str) or not isinstance(token,str) or len(token)>512 or '\r' in token or '\n' in token:
            raise ValueError('Identifiants moteur invalides.')
        if mode=='cloudflare' and not re.fullmatch('[a-fA-F0-9]{32}',account):
            raise ValueError('Compte Cloudflare : 32 caractères hexadécimaux requis.')
        if mode in ('replicate','bfl') and not token.strip():
            raise ValueError('Jeton du fournisseur requis.')
        if mode=='cloudflare' and not token.strip():
            raise ValueError('Jeton Cloudflare requis.')
        if mode=='preset':account=token=''
        if active_check():raise ValueError('Un lot Atelier-Images est déjà en cours.')
        with self.lock:
            if self.job.get('state')=='running':raise ValueError('Une image Visite Studio est déjà en génération.')
            job_id=secrets.token_hex(12)
            self.job={'id':job_id,'state':'running','tour_id':tour,'image_id':image_id,'engine':engine}
        def work():
            try:
                from PIL import Image
                with generation.exclusive_run(lock_file):
                    if mode=='preset':
                        local=generator(engines[engine]);local.check_assets();raw=local(prompt)
                    else:
                        raw=suppliers.generate_cloud(engine,account,token,prompt,None)
                    if not isinstance(raw,(bytes,bytearray)) or len(raw)>16*1024*1024:
                        raise ValueError('Réponse image vide ou trop volumineuse.')
                    with Image.open(BytesIO(raw)) as im:
                        if im.width<256 or im.height<256 or im.width*im.height>20_000_000:
                            raise ValueError('Dimensions image non acceptées.')
                        out=BytesIO();im.convert('RGB').save(out,'WEBP',quality=90)
                prompt_hash=hashlib.sha256(prompt.encode('utf-8')).hexdigest()
                stem=f'{image_id}-{prompt_hash[:12]}'
                folder=self.images/tour;folder.mkdir(parents=True,exist_ok=True)
                target=folder/(stem+'.webp')
                temp=folder/(stem+'.tmp-'+secrets.token_hex(6))
                try:
                    temp.write_bytes(out.getvalue());os.replace(temp,target)
                finally:temp.unlink(missing_ok=True)
                sha=hashlib.sha256(out.getvalue()).hexdigest()
                # métadonnées éditoriales; aucun jeton enregistré.
                meta={'source':'illustration-ia','image_id':image_id,'tour_id':tour,'engine':engine,
                      'prompt':prompt,'prompt_sha256':prompt_hash,'sha256':sha,
                      'generated_at':datetime.now().isoformat()}
                mpath=folder/(stem+'.json');mtmp=folder/(stem+'.json.tmp-'+secrets.token_hex(6))
                try:mtmp.write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(mtmp,mpath)
                finally:mtmp.unlink(missing_ok=True)
                state={'id':job_id,'state':'done','tour_id':tour,'image_id':image_id,
                       'image_file':f'{tour}/{target.name}', 'sha256':sha, 'prompt_sha256':prompt_hash,'engine':engine}
            except Exception as exc:
                state={'id':job_id,'state':'error','tour_id':tour,'image_id':image_id,
                       'error':f'{type(exc).__name__}: {str(exc)[:300]}'}
            with self.lock:
                if self.job.get('id')==job_id:self.job=state
        Thread(target=work,daemon=True).start()
        return {'accepted':True,'job_id':job_id}
