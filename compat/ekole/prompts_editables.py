"""Personnalisation persistante des prompts de personnages Ékole.

Une description commune s'applique aux deux présentations et à toutes les poses.
Un prompt complet par image sert d'exception prioritaire. Les images ne changent
pas tant que l'utilisateur ne demande pas explicitement une régénération.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re

from prompts_personnages import ROLE_BRIEFS

VALID_ID = re.compile(r'^[a-z][a-z0-9-]{0,79}$')
MAX_FILE_BYTES = 256 * 1024
MAX_ROLE_CHARS = 1800
MAX_IMAGE_CHARS = 10000


def _folder(base: Path) -> Path:
    return base / 'donnees' / 'personnages'


def _file(base: Path) -> Path:
    return _folder(base) / 'prompts_personnalises.json'


def _validate(content: dict) -> dict:
    if not isinstance(content, dict) or content.get('version') != 1:
        raise ValueError('Format du fichier de prompts personnalisés invalide.')
    for category, maximum in [('roles', MAX_ROLE_CHARS), ('images', MAX_IMAGE_CHARS)]:
        items = content.get(category)
        if not isinstance(items, dict) or len(items) > 1500:
            raise ValueError('Liste de prompts personnalisés invalide.')
        for key, value in items.items():
            if not isinstance(key, str) or not VALID_ID.fullmatch(key):
                raise ValueError('Identifiant de prompt personnalisé invalide.')
            if category == 'roles' and key not in ROLE_BRIEFS:
                raise ValueError('Rôle inconnu dans les prompts personnalisés : ' + key)
            if not isinstance(value, str) or not value.strip() or len(value) > maximum or '\x00' in value:
                raise ValueError('Contenu de prompt personnalisé invalide : ' + key)
    return content


def load(base: Path) -> dict:
    path = _file(base)
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError('Fichier de prompts non sécurisé (lien symbolique).')
    if not path.exists():
        return {'version': 1, 'roles': {}, 'images': {}}
    if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError('Fichier de prompts personnalisés invalide ou trop volumineux.')
    try:
        content = json.loads(path.read_text(encoding='utf-8'))
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError('Fichier de prompts personnalisés illisible.') from None
    return _validate(content)


def role_id(asset: dict) -> str | None:
    role = asset.get('role_id') or asset.get('personnage')
    return role if role in ROLE_BRIEFS else None


def effective_prompt(base: Path, asset: dict, built: str) -> str:
    saved = load(base)
    custom = saved['images'].get(asset['id'])
    if custom:
        return custom
    role = role_id(asset)
    if role and role in saved['roles']:
        before = ROLE_BRIEFS[role]
        if built.count(before) != 1:
            raise ValueError('Impossible d’insérer la description modifiée du rôle : ' + role)
        return built.replace(before, saved['roles'][role], 1)
    return built


def editor_data(base: Path, asset: dict, built: str) -> dict:
    saved = load(base)
    role = role_id(asset)
    if not role:
        raise ValueError('Ce personnage ne possède pas de fiche de rôle modifiable.')
    shared = saved['roles'].get(role, ROLE_BRIEFS[role])
    composed = built
    if role in saved['roles']:
        original = ROLE_BRIEFS[role]
        if built.count(original) != 1:
            raise ValueError('Impossible d’afficher la description modifiée de ce rôle.')
        composed = built.replace(original, shared, 1)
    full = saved['images'].get(asset['id'], composed)
    return {
        'id': asset['id'], 'role_id': role,
        'role_text': shared, 'role_default': ROLE_BRIEFS[role],
        'role_modified': role in saved['roles'],
        'image_text': full, 'image_modified': asset['id'] in saved['images'],
        'prompt_effectif': full,
    }


def edit(base: Path, asset: dict, scope: str, text: str | None, reset: bool = False) -> dict:
    if scope not in ('role', 'image'):
        raise ValueError('Portée du prompt inconnue.')
    role = role_id(asset)
    if not role:
        raise ValueError('Rôle inconnu ou non modifiable.')
    key = role if scope == 'role' else asset['id']
    category = 'roles' if scope == 'role' else 'images'
    maximum = MAX_ROLE_CHARS if scope == 'role' else MAX_IMAGE_CHARS
    if not reset:
        if not isinstance(text, str):
            raise ValueError('Texte de prompt manquant.')
        text = text.strip()
        if not text or len(text) > maximum or '\x00' in text:
            raise ValueError(f'Texte obligatoire, {maximum} caractères maximum.')
    saved = load(base)
    if reset:
        saved[category].pop(key, None)
    else:
        saved[category][key] = text
    _validate(saved)
    blob = (json.dumps(saved, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    if len(blob) > MAX_FILE_BYTES:
        raise ValueError('Le fichier de prompts personnalisés serait trop volumineux.')
    path = _file(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError('Dossier des prompts non sécurisé.')
    # Sauvegarde de la version précédente avant chaque édition, permettant un retour arrière.
    if path.is_file():
        history = path.parent / 'historique-prompts'
        if history.is_symlink():
            raise ValueError('Historique de prompts non sécurisé.')
        history.mkdir(parents=True, exist_ok=True)
        backup = history / ('prompts-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f') + '.json')
        backup.write_bytes(path.read_bytes())
    temporary = path.with_name('.prompts_personnalises.tmp')
    try:
        temporary.write_bytes(blob)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return {'saved': True, 'scope': scope, 'id': asset['id'], 'role_id': role, 'reset': reset}
