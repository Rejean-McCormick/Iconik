"""Révision locale et publication des variantes du catalogue Québec."""
import hashlib
from io import BytesIO
import secrets
import json
import os
from datetime import datetime, timezone

from generation import atomic_write, output_path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def approval_path(state, job):
    return state / 'validations' / job.theme / job.discipline / job.course / (job.slot + '.sha256')


def destination(root, job):
    return root / 'publications' / 'visuels-themes' / job.theme / job.course / (job.slot + '.webp')


def matches(path, signature):
    return path.is_file() and digest(path.read_bytes()) == signature


def list_images(state, jobs, root):
    rows = []
    for job in jobs:
        path = output_path(state, job)
        if not path.is_file():
            continue
        record = approval_path(state, job)
        status = 'nouvelle'
        if record.is_file():
            signature = record.read_text(encoding='ascii')
            if matches(path, signature):
                status = 'integree' if root and matches(destination(root, job), signature) else 'validee'
        rows.append({'key': job.key, 'titre': job.title, 'slot': job.slot, 'cours': job.course,
                     'status': status, 'path': path, 'prompt': job.prompt})
    return rows


def restore_deleted(state, job, token):
    """Restauration explicite d'une image envoyée à la corbeille locale."""
    if not isinstance(token, str) or len(token) != 32 or any(c not in '0123456789abcdef' for c in token):
        raise ValueError('Jeton de restauration invalide.')
    record_dir = state / 'corbeille' / 'revisions' / token
    meta = json.loads((record_dir / 'manifest.json').read_text(encoding='utf-8'))
    if meta.get('job') != job.key:
        raise ValueError('Restauration refusée : autre scène.')
    target = output_path(state, job)
    approved = approval_path(state, job)
    image_in_bin = record_dir / 'image.webp'
    approval_in_bin = record_dir / 'validation.sha256'
    if target.exists() or approved.exists():
        raise ValueError('Une nouvelle image ou validation existe déjà : restauration manuelle requise.')
    if not matches(image_in_bin, meta['sha256']):
        raise ValueError('Le contenu de la corbeille a changé.')
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(image_in_bin, target)
    if meta['avait_validation']:
        approved.parent.mkdir(parents=True, exist_ok=True)
        os.replace(approval_in_bin, approved)
    (record_dir / 'manifest.json').unlink(missing_ok=True)
    record_dir.rmdir()
    return True


def archive_deleted(state, job):
    """Met une candidate et sa validation à la corbeille, sans toucher à Ékole."""
    path = output_path(state, job)
    record = approval_path(state, job)
    if not path.is_file() or path.is_symlink():
        raise ValueError('Image candidate absente.')
    if not path.resolve().is_relative_to(state.resolve()):
        raise ValueError('Image hors de la galerie.')
    token = secrets.token_hex(16)
    dest = state / 'corbeille' / 'revisions' / token
    dest.mkdir(parents=True, exist_ok=False)
    image_target = dest / 'image.webp'
    approval_target = dest / 'validation.sha256'
    had_approval = record.is_file()
    signature = digest(path.read_bytes())
    moved = False
    try:
        os.replace(path, image_target)
        moved = True
        if had_approval:
            os.replace(record, approval_target)
        meta = {'job':job.key, 'sha256':signature, 'avait_validation': had_approval,
                'date_utc':datetime.now(timezone.utc).isoformat()}
        (dest / 'manifest.json').write_text(json.dumps(meta, ensure_ascii=False), encoding='utf-8')
    except BaseException:
        if moved and image_target.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            os.replace(image_target, path)
        if approval_target.exists():
            record.parent.mkdir(parents=True, exist_ok=True)
            os.replace(approval_target, record)
        for f in dest.iterdir():
            f.unlink(missing_ok=True)
        dest.rmdir()
        raise
    return token


def apply(state, jobs, keys, action, root):
    from PIL import Image

    index = {job.key: job for job in jobs}
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k in index for k in keys):
        raise ValueError('Sélection vide ou invalide.')
    done, errors, undo = 0, [], []
    for key in dict.fromkeys(keys):
        job = index[key]
        try:
            path = output_path(state, job)
            record = approval_path(state, job)
            if action == 'supprimer':
                token = archive_deleted(state, job)
                undo.append({'key': job.key, 'token': token})
                done += 1
                continue
            data = path.read_bytes()
            if action == 'ecarter':
                if record.is_file() and record.read_text(encoding='ascii') == digest(data):
                    raise ValueError('Seules les nouvelles images peuvent être écartées.')
                archive = state / 'ecartees' / path.relative_to(state / 'lots')
                archive = archive.with_name(archive.stem + '-' + secrets.token_hex(8) + archive.suffix)
                archive.parent.mkdir(parents=True, exist_ok=True)
                path.rename(archive)
                done += 1
                continue
            if len(data) > 12 * 1024 * 1024:
                raise ValueError('Image trop volumineuse.')
            with Image.open(BytesIO(data)) as image:
                if image.format != 'WEBP' or not all(120 <= dim <= 8192 for dim in image.size):
                    raise ValueError('Format ou dimensions invalides.')
                image.verify()
            signature = digest(data)
            if action == 'valider':
                atomic_write(record, signature.encode('ascii'))
            else:
                if root is None:
                    raise ValueError('Intégration indisponible pour ce profil.')
                if action not in ('integrer', 'valider_integrer', 'remplacer'):
                    raise ValueError('Action inconnue.')
                if action == 'integrer' and (not record.is_file() or record.read_text(encoding='ascii') != signature):
                    raise ValueError('Valide cette version avant de l’intégrer.')
                target = destination(root, job)
                if not target.resolve().is_relative_to(root.resolve()):
                    raise ValueError('Dossier de publication hors du catalogue.')
                if target.is_file() and not matches(target, signature):
                    if action != 'remplacer':
                        raise ValueError('Autre variante déjà publiée : utilise explicitement Remplacer.')
                    # Sauvegarde non destructive de la publication avant remplacement.
                    archive = (state / 'archives-publications' / job.theme / job.course / job.slot
                               / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')
                                  + '-' + secrets.token_hex(6) + '.webp'))
                    atomic_write(archive, target.read_bytes())
                if action in ('valider_integrer', 'remplacer'):
                    atomic_write(record, signature.encode('ascii'))
                if not matches(target, signature):
                    atomic_write(target, data)
            done += 1
        except (OSError, ValueError) as error:
            errors.append(f'{key} : {error}')
    return {'done': done, 'errors': errors, 'undo': undo}
