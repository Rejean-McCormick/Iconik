"""Publication manuelle des images G1/G2/G3 du comparateur vers le pack Pastorale.

Aucun appel Replicate. Ne publie jamais automatiquement et ne touche pas aux
cours canoniques ni aux validations théologiques.
"""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
import hashlib
import json
import os
import re
import secrets
import shutil

import qualites_pastorale as qualites

SAFE = re.compile(r'[a-z0-9-]{1,64}\Z')
COURSE = re.compile(r'epc-(?:foi|msg)-\d{3}\Z')
GRADES = ('g1', 'g2', 'g3')
MAX_PUBLISH = 768
MAX_IMAGE_BYTES = 20 * 1024 * 1024


def _root(body):
    if not isinstance(body, dict) or body.get('profile') != 'ecole-pastorale':
        raise ValueError('Publication réservée au profil École Pastorale.')
    folder = body.get('root', '')
    if not isinstance(folder, str) or len(folder) > 1024:
        raise ValueError('Chemin du pack Pastorale invalide.')
    root = (Path(folder.strip()) if folder.strip() else Path(__file__).resolve().parent.parent / 'ecole-pastorale').resolve()
    config = root / 'pack.json'
    if not config.is_file() or config.is_symlink():
        raise ValueError('Pack Pastorale introuvable : pack.json absent.')
    pack = json.loads(config.read_text(encoding='utf-8-sig'))
    if pack.get('id') != 'ecole-pastorale' or pack.get('format') != 'ekole.content-pack/0.1':
        raise ValueError('Le dossier choisi ne correspond pas à École Pastorale.')
    courses = {r.get('id') for r in pack.get('cours', [])}
    return root, courses



def publication_index(body):
    root, _ = _root(body)
    path = root / 'publications' / 'visuels-themes' / 'atelier-publications.json'
    if not path.exists():
        return {}
    if path.is_symlink() or path.stat().st_size > 1_500_000:
        raise ValueError('Inventaire des publications Pastorale invalide.')
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('format') != 'ekole.pastorale.visuels-publies/1' or not isinstance(data.get('images'), dict):
        raise ValueError('Format de suivi des publications non reconnu.')
    return data['images']


def _selection(body):
    root, courses = _root(body)
    grade = body.get('grade', 'g1')
    if grade not in GRADES:
        raise ValueError('La publication de cours accepte les images des grades 1, 2 ou 3 (pas la vidéo).')
    keys = body.get('keys')
    if (not isinstance(keys, list) or not 1 <= len(keys) <= MAX_PUBLISH or
            not all(isinstance(k, str) for k in keys) or len(set(keys)) != len(keys)):
        raise ValueError('Sélectionne entre 1 et 768 prompts sans doublon.')
    state, _, jobs = qualites.load_pack(body)
    index = {job.key: job for job in jobs}
    if any(k not in index for k in keys):
        raise ValueError('Sélection contenant un prompt pastoral inconnu.')
    selected = [index[k] for k in keys]
    for job in selected:
        if (not COURSE.fullmatch(job.course) or job.course.upper() not in courses or
                not SAFE.fullmatch(job.theme) or job.slot not in ('concept', 'situation')):
            raise ValueError('Identifiant d’illustration incorrect : '+job.key)
    return root, state, grade, selected


def _targets(root, job):
    image = root / 'publications' / 'visuels-themes' / job.theme / job.course.upper() / (job.slot + '.webp')
    manifest = root / 'kristals' / job.course.upper() / 'experience' / 'RESSOURCES_VISUELLES.json'
    return image, manifest


def _safe_target(path, root):
    if not path.resolve().is_relative_to(root):
        raise ValueError('Chemin de publication hors du pack Pastorale.')
    node = path
    while node != root:
        if node.is_symlink():
            raise ValueError('Publication refusée : lien symbolique dans le dossier cible.')
        node = node.parent


def _source(state, grade, job):
    path = qualites.image_path(state, grade, job)
    if (path is None or not path.is_file() or path.is_symlink() or
            not path.resolve().is_relative_to(state.resolve()) or
            not 30 <= path.stat().st_size <= MAX_IMAGE_BYTES):
        raise ValueError('Résultat '+grade.upper()+' absent ou invalide : '+job.key)
    return path


def plan(body):
    root, state, grade, selected = _selection(body)
    ready, missing, existing = [], [], []
    for job in selected:
        try:
            source = _source(state, grade, job)
        except ValueError:
            missing.append(job.key)
            continue
        target, manifest = _targets(root, job)
        _safe_target(target, root); _safe_target(manifest, root)
        if target.is_file():
            existing.append(job.key)
        else:
            ready.append(job.key)
    return {'grade': grade, 'selected': len(selected), 'ready': len(ready),
            'missing': len(missing), 'missing_keys': missing[:20],
            'existing': len(existing), 'existing_keys': existing[:20],
            'cost_usd': 0, 'requires_replace': bool(existing),
            'note': 'Publication locale gratuite, sans Replicate. La publication approuve les visuels, pas les cours.'}


def _encode_webp(source):
    from PIL import Image, ImageOps
    with Image.open(source) as original:
        original.load()
        if original.width * original.height > 50_000_000 or min(original.size) < 120 or max(original.size) > 8192:
            raise ValueError('Image trop petite ou trop grande pour le lecteur Ékole.')
        img = ImageOps.exif_transpose(original).convert('RGB')
        output = BytesIO()
        img.save(output, 'WEBP', quality=88, method=4)
    raw = output.getvalue()
    if not 30 <= len(raw) <= 12 * 1024 * 1024:
        raise ValueError('Image convertie trop volumineuse pour le lecteur Ékole.')
    return raw


def _manifest_bytes(path, job):
    if path.is_file():
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict) or not isinstance(data.get('visuels'), list):
            raise ValueError('Manifest visuel Pastorale existant non reconnu : '+str(path))
    else:
        data = {'format': 'ekole.ressources-visuelles/1', 'cours_id': job.course.upper(), 'visuels': []}
    entries = [x for x in data['visuels'] if isinstance(x, dict) and x.get('slot') != job.slot]
    entries.append({'slot': job.slot, 'placement': 'decouvrir' if job.slot == 'concept' else 'explorer',
                    'texte_alternatif': job.alt or ('Illustration '+job.slot+' de '+job.course),
                    'prompt_conceptuel': '', 'statut': 'illustration_approuvee_editorialement'})
    data['visuels'] = sorted(entries, key=lambda e: e['slot'])
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def _atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp-' + secrets.token_hex(6))
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def publish(body):
    root, state, grade, selected = _selection(body)
    replace = body.get('replace') is True
    # Vérification totale AVANT la première écriture pour éviter une publication partielle.
    prepared = {}
    records = []
    for job in selected:
        source = _source(state, grade, job)
        target, manifest = _targets(root, job)
        for path in (target, manifest): _safe_target(path, root)
        raw = _encode_webp(source)
        if target.is_file() and not replace:
            if target.read_bytes() != raw:
                raise ValueError('Image déjà publiée et différente : '+job.key+'. Coche « Autoriser le remplacement » pour la remplacer.')
        prepared[target] = raw
        prepared[manifest] = _manifest_bytes(manifest, job) if manifest not in prepared else _merge_manifest(prepared[manifest], job)
        records.append({'key': job.key, 'grade': grade, 'course': job.course.upper(), 'theme': job.theme,
                        'slot': job.slot, 'prompt_sha256': hashlib.sha256(job.prompt.encode('utf-8')).hexdigest(),
                        'sha256': hashlib.sha256(raw).hexdigest()})
    index_file = root / 'publications' / 'visuels-themes' / 'atelier-publications.json'
    _safe_target(index_file, root)
    old_index = json.loads(index_file.read_text(encoding='utf-8')) if index_file.is_file() else {
        'format': 'ekole.pastorale.visuels-publies/1', 'images': {}}
    if (not isinstance(old_index, dict) or old_index.get('format') != 'ekole.pastorale.visuels-publies/1' or
            not isinstance(old_index.get('images'), dict)):
        raise ValueError('Inventaire des publications inconnu; aucune écriture.')
    now = datetime.now(timezone.utc).isoformat()
    for record in records:
        old_index['images'][record['key']] = {**record, 'date_publication': now,
                                               'approbation': 'publication_editoriale_manuelle'}
    prepared[index_file] = (json.dumps(old_index, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
    backup = root.parent / ('_sauvegardes_pastorale_publication_' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True, exist_ok=False)
    changed = []
    try:
        # Sauvegarde de toutes les cibles existantes avant chaque écriture.
        for i, (target, content) in enumerate(prepared.items()):
            if target.is_file():
                saved = backup / f'{i:04d}.bak'
                shutil.copy2(target, saved)
            else:
                saved = None
            changed.append((target, saved))
            _atomic(target, content)
    except Exception:
        for target, saved in reversed(changed):
            if saved is None:
                target.unlink(missing_ok=True)
            else:
                shutil.copy2(saved, target)
        raise
    return {'published': len(records), 'grade': grade, 'backup': str(backup),
            'cost_usd': 0, 'message': f'{len(records)} image(s) approuvée(s) et publiées dans École Pastorale.'}


def _merge_manifest(raw, job):
    data = json.loads(raw.decode('utf-8'))
    entries = [x for x in data['visuels'] if x.get('slot') != job.slot]
    entries.append({'slot': job.slot, 'placement': 'decouvrir' if job.slot == 'concept' else 'explorer',
                    'texte_alternatif': job.alt or ('Illustration '+job.slot+' de '+job.course),
                    'prompt_conceptuel': '', 'statut': 'illustration_approuvee_editorialement'})
    data['visuels'] = sorted(entries, key=lambda e: e['slot'])
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
