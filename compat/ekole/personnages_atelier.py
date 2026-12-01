"""Atelier Personnages : fabrication en local des portraits du catalogue Ékole.

Aucune génération n'écrit dans le pack. Seule la publication humaine explicite
transfère un PNG validé et met à jour le catalogue d'origine.
"""
from __future__ import annotations

import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
from datetime import datetime, timezone

import fournisseurs

ID = re.compile(r'^[a-z][a-z0-9-]{0,79}$')
from prompts_personnages import (DEFAULT_STYLE, PROMPT_VERSION, ROLE_BRIEFS,
                               COMPANION_BRIEFS, POSES, build_prompt)
import prompts_editables

MAX_IMAGE_BYTES = 8 * 1024 * 1024
# Illustration Ékole approuvée (fermier). Référence de STYLE, jamais une
# identité à recopier pour les autres rôles. Incluse dans l’installation.
BUNDLED_STYLE = Path(__file__).resolve().parent / 'assets' / 'style-ekole-fermier.png'


def _pillow():
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError:
        raise ValueError('Pillow est requis : py -3 -m pip install Pillow') from None
    return Image, ImageOps, UnidentifiedImageError


def _root(root, base):
    if not isinstance(root, str) or len(root) > 1024:
        raise ValueError('Chemin du pack invalide.')
    path = Path(root.strip()) if root.strip() else base.parent / 'ekole-quebec'
    if not path.is_dir():
        raise ValueError('Dossier Ékole Québec introuvable : ' + str(path))
    if path.is_symlink():
        raise ValueError('Le dossier du pack ne peut pas être un lien symbolique.')
    return path.resolve()


def _file_under(root, relative):
    if (not isinstance(relative, str) or not relative.startswith('images/')
            or '\\' in relative or not relative.endswith('.png')):
        raise ValueError('Chemin de ressource invalide.')
    parts = relative.split('/')
    if any(not ID.fullmatch(part) for part in parts[:-1]) or not ID.fullmatch(parts[-1][:-4]):
        raise ValueError('Chemin de ressource non sécurisé.')
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink():
            raise ValueError('Lien symbolique interdit dans les ressources.')
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Ressource hors du pack.')
    return path


def read_catalogue(root, base):
    pack_root = _root(root, base)
    pack_json = pack_root / 'pack.json'
    cat_path = pack_root / 'personnages' / 'catalogue.json'
    if pack_json.is_symlink() or cat_path.is_symlink() or not pack_json.is_file() or not cat_path.is_file():
        raise ValueError('pack.json ou personnages/catalogue.json introuvable.')
    if cat_path.stat().st_size > 4_000_000:
        raise ValueError('Catalogue de personnages trop volumineux.')
    pack = json.loads(pack_json.read_text(encoding='utf-8-sig'))
    if pack.get('personnages') != 'personnages/catalogue.json':
        raise ValueError('Le pack ne pointe pas vers le catalogue Ékole attendu.')
    cat = json.loads(cat_path.read_text(encoding='utf-8-sig'))
    if cat.get('format') not in ('ekole.personnages/1', 'ekole.personnages/2', 'ekole.personnages/3', 'ekole.personnages/4'):
        raise ValueError('Format de catalogue de personnages inconnu.')
    if not isinstance(cat.get('assets'), list) or not isinstance(cat.get('compagnons'), list):
        raise ValueError('Catalogue incomplet.')
    if cat['format'] == 'ekole.personnages/4':
        from catalogue_diversite import validate_counts
        validate_counts(cat)
        if cat.get('presentations') != ['garcon','fille'] or cat.get('poses') != list(POSES):
            raise ValueError('Catalogue /4 : présentations ou poses incorrectes.')
        people = {c['id']: c for c in cat['compagnons']}
        for c in cat['compagnons']:
            expected = c['role_id'] + ('-fille' if c['presentation']=='fille' else '')
            expected += '' if c['origine']=='original' else '-'+c['origine']
            if c['id'] != expected or c.get('poses') != list(POSES):
                raise ValueError('Identité de compagnon /4 incohérente.')
        for a in cat['assets']:
            cid = a.get('personnage') if a['type']=='compagnon' else a['id'][5:]
            if cid not in people or a.get('origine')!=people[cid]['origine'] or a.get('presentation')!=people[cid]['presentation']:
                raise ValueError('Ressource /4 sans propriétaire valide.')
            if a['type']=='role':
                if a['id']!='role-'+cid or a.get('pose')!='neutre' or a['fichier']!=f'images/roles/{cid}.png':
                    raise ValueError('Portrait /4 incorrect.')
            elif (a.get('pose') not in list(POSES)[1:] or a['id']!=f'compagnon-{cid}-pose-{a["pose"]}' or
                  a['fichier']!=f'images/compagnons/{cid}/pose-{a["pose"]}.png'):
                raise ValueError('Pose /4 incorrecte.')
    if cat['format'] == 'ekole.personnages/3':
        from collections import Counter
        if cat.get('presentations') != ['garcon', 'fille']:
            raise ValueError('Catalogue : présentations garçon/fille manquantes.')
        poses = cat.get('poses')
        if poses != list(POSES):
            raise ValueError('Catalogue 38×2×8 : poses incohérentes.')
        companions = cat['compagnons']
        if len(companions) != len({c.get('id') for c in companions}):
            raise ValueError('Compagnons dupliqués.')
        roles = Counter(c.get('role_id') for c in companions)
        if any(n != 2 for n in roles.values()) or any(c.get('id') != (c['role_id'] if c['presentation']=='garcon' else c['role_id']+'-fille') for c in companions):
            raise ValueError('Un garçon et une fille requis par rôle.')
        expected = {f'role-{c["id"]}' for c in companions} | {
            f'compagnon-{c["id"]}-pose-{pose}' for c in companions for pose in poses[1:]}
        if {a.get('id') for a in cat['assets']} != expected or len(cat['assets']) != len(expected):
            raise ValueError('Catalogue de poses 38×2×8 incomplet.')
    if cat['format'] == 'ekole.personnages/2':
        poses = cat.get('poses')
        if poses != list(POSES):
            raise ValueError('Catalogue 38×8 : poses divergentes des prompts Atelier.')
        ids_comp = {c['id'] for c in cat['compagnons']}
        if len(ids_comp) != len(cat['compagnons']) or any(c.get('role_id') != c['id'] or c.get('poses') != poses for c in cat['compagnons']):
            raise ValueError('Compagnons-rôles dupliqués ou incohérents.')
        expected = {f'role-{rid}' for rid in ids_comp} | {
            f'compagnon-{rid}-pose-{pose}' for rid in ids_comp for pose in poses[1:]}
        if {a.get('id') for a in cat['assets']} != expected or len(cat['assets']) != len(expected):
            raise ValueError('Catalogue de poses incomplet ou incohérent.')
    ids = set()
    for item in cat['assets']:
        if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not ID.fullmatch(item['id']):
            raise ValueError('Identifiant de personnage invalide.')
        if item['id'] in ids or item.get('type') not in ('role', 'compagnon'):
            raise ValueError('Ressource dupliquée ou type inconnu.')
        ids.add(item['id'])
        _file_under(cat_path.parent, item.get('fichier'))
    return pack_root, cat_path, cat


def candidate_path(base, asset_id):
    if not ID.fullmatch(asset_id):
        raise ValueError('Identifiant de ressource invalide.')
    return base / 'donnees' / 'personnages' / 'candidats' / (asset_id + '.png')


def reference_path(base, target):
    if target != 'style' and not ID.fullmatch(target):
        raise ValueError('Référence inconnue.')
    return base / 'donnees' / 'personnages' / 'references' / (target + '.jpg')


def ensure_style_reference(base):
    """Initialise le style approuvé à partir de l'image incluse, une seule fois.

    Ne remplace JAMAIS la référence personnelle créée depuis l'interface.
    L'installation ne requiert ni transfert d'image ni appel à un service externe.
    """
    target = reference_path(base, 'style')
    if target.is_symlink():
        raise ValueError('Référence de style : lien symbolique interdit.')
    if target.exists():
        return False
    if not BUNDLED_STYLE.is_file() or BUNDLED_STYLE.is_symlink():
        return False  # Les vieux dépôts restent utilisables sans cet accessoire.
    Image, ImageOps, UnidentifiedImageError = _pillow()
    try:
        with Image.open(BUNDLED_STYLE) as original:
            if original.width * original.height > 20_000_000:
                raise ValueError('Illustration de style incluse trop grande.')
            picture = ImageOps.exif_transpose(original).convert('RGBA')
            picture.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            backing = Image.new('RGB', picture.size, (249, 247, 242))
            backing.paste(picture, mask=picture.getchannel('A'))
            stream = BytesIO()
            backing.save(stream, 'JPEG', quality=90)
    except (UnidentifiedImageError, OSError):
        raise ValueError('Illustration de style incluse endommagée.') from None
    _atomic(target, stream.getvalue())
    return True


def _targets(cat):
    if cat['format'] in ('ekole.personnages/2','ekole.personnages/3','ekole.personnages/4'):
        # Les variantes d'origine n'ont pas de maître Pro indépendant.
        companions = (c for c in cat['compagnons']
                      if cat['format'] != 'ekole.personnages/4' or c.get('origine','original') == 'original')
        return ['style', *sorted('role-' + c['id'] for c in companions)]
    return ['style', *sorted({
        ('compagnon-' + a['personnage']) if a['type'] == 'compagnon' else a['id']
        for a in cat['assets']
    })]


def _master_officiel(asset):
    """Un seul portrait maître par rôle et genre, toutes origines confondues."""
    return 'role-' + asset['role_id'] + ('-fille' if asset.get('presentation') == 'fille' else '')


def _derived_neutral_path(base, asset):
    cid = asset.get('personnage') or asset['id'][5:]
    return candidate_path(base, 'role-' + cid)


def _prerequisite_ready(base, asset, cat):
    """Le neutre dérivé doit exister avant les poses de sa variante."""
    if cat['format'] == 'ekole.personnages/4' and asset.get('origine','original') != 'original':
        official = reference_path(base, _master_officiel(asset)).is_file()
        if asset['type'] == 'role':
            return official
        return official and (_derived_neutral_path(base, asset).is_file()
                             or reference_path(base, _target_for(asset, cat)).is_file())
    return reference_path(base, _target_for(asset, cat)).is_file()


def _phase(asset, cat):
    if asset['type'] == 'compagnon':
        return 'pose'
    if cat['format'] == 'ekole.personnages/4' and asset.get('origine','original') != 'original':
        return 'variante'
    return 'maitre'


def precondition_error(base, asset, cat):
    if _phase(asset, cat) == 'maitre':
        return None
    if _prerequisite_ready(base, asset, cat):
        return None
    if cat['format'] == 'ekole.personnages/4' and asset.get('origine','original') != 'original':
        if not reference_path(base, _master_officiel(asset)).is_file():
            return 'Maître officiel du rôle et du genre absent : ' + _master_officiel(asset)
        return 'Portrait neutre dérivé à générer avant ses poses : ' + asset['id']
    return 'Pose interdite sans portrait maître approuvé : ' + asset['id']


def inventory(root, base):
    _, _, cat = read_catalogue(root, base)
    style_installed = ensure_style_reference(base)
    rows = []
    for a in cat['assets']:
        file = candidate_path(base, a['id'])
        phase = _phase(a, cat)
        ready = _prerequisite_ready(base, a, cat)
        rows.append({
            'id': a['id'], 'type': a['type'], 'personnage': a.get('personnage'),
            'role_id': a.get('role_id'), 'annee': a.get('annee'),
            'pose': a.get('pose'), 'presentation': a.get('presentation'),
            'origine': a.get('origine','original'), 'alt': a.get('alt', a['id']),
            'role_nom': next((c['nom'].split(' (')[0] for c in cat['compagnons']
                              if c.get('id') == a.get('role_id')), a.get('role_id','')),
            'statut': a.get('statut'), 'candidate': file.is_file(),
            'preview': '/api/personnages/apercu/' + a['id'] if file.is_file() else None,
            # Les images modèles approuvées sont conservées séparément des candidats.
            # Les montrer même si l'ancien PNG candidat n'est plus présent.
            'master_preview': ('/api/personnages/modele/' + a['id']) if
                (phase == 'maitre' and reference_path(base, _target_for(a, cat)).is_file()) else None,
            'reference': _master_officiel(a) if cat['format']=='ekole.personnages/4' else _target_for(a, cat),
            'phase': phase,
            'master_ready': ready,
            'template_ready': bool(cat['format']=='ekole.personnages/4' and a['type']=='role' and a.get('origine','original')!='original' and
                 reference_path(base,'role-'+a['role_id']+('-fille' if a.get('presentation')=='fille' else '')).is_file()),
        })
    return {
        'assets': rows,
        'roles': sorted([{'id':c['role_id'],'nom':c['nom'].split(' (')[0]} for c in cat['compagnons']
                         if c.get('role_id') and c['id']==c['role_id']], key=lambda x:x['nom']),
        'counts': {
            'total': len(rows), 'candidats': sum(r['candidate'] for r in rows),
            'publies': sum(r['statut'] == 'pret' for r in rows),
            'maitres': sum(r['phase'] == 'maitre' for r in rows),
            'variantes': sum(r['phase'] == 'variante' for r in rows),
            'variantes_creees': sum(r['phase'] == 'variante' and r['candidate'] for r in rows),
            'poses': sum(r['phase'] == 'pose' for r in rows),
            'maitres_approuves': sum(r['phase'] == 'maitre' and r['master_ready'] for r in rows)
        },
        'targets': [{'id': target, 'present': reference_path(base, target).is_file()}
                    for target in _targets(cat)],
        'style': DEFAULT_STYLE,
        'style_installed': style_installed,
    }


def _target_for(asset, cat=None):
    if cat and cat.get('format') == 'ekole.personnages/4':
        return asset['id'] if asset['type'] == 'role' else 'role-' + asset['personnage']
    if cat and cat.get('format') == 'ekole.personnages/3':
        return 'role-' + (asset.get('personnage') or (asset['role_id'] + ('-fille' if asset.get('presentation') == 'fille' else '')))
    if cat and cat.get('format') == 'ekole.personnages/2':
        return 'role-' + (asset.get('role_id') or asset.get('personnage'))
    return 'compagnon-' + asset['personnage'] if asset['type'] == 'compagnon' else asset['id']


def save_reference(root, base, target, encoded):
    _, _, cat = read_catalogue(root, base)
    if target not in _targets(cat):
        raise ValueError('Référence étrangère au catalogue.')
    if not isinstance(encoded, str) or len(encoded) > MAX_IMAGE_BYTES * 1.5:
        raise ValueError('Référence trop volumineuse.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error):
        raise ValueError('Image de référence invalide.') from None
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError('Référence supérieure à 8 Mo.')
    Image, ImageOps, UnidentifiedImageError = _pillow()
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.width * image.height > 20_000_000:
                raise ValueError('Référence supérieure à 20 MP.')
            image = ImageOps.exif_transpose(image)
            image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            # Aplatir la transparence sur un fond neutre pour les modèles de référence.
            image = image.convert('RGBA')
            flatten = Image.new('RGB', image.size, (249, 247, 242))
            flatten.paste(image, mask=image.getchannel('A'))
            out = BytesIO()
            flatten.save(out, 'JPEG', quality=90)
    except (UnidentifiedImageError, OSError):
        raise ValueError('Le fichier ne contient pas une image décodable.') from None
    path = reference_path(base, target)
    _atomic(path, out.getvalue())
    return {'saved': True, 'target': target}


def _atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name('.' + path.name + '.tmp')
    try:
        temp.write_bytes(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _references(base, asset, cat=None):
    """Un maître Pro par genre; la variante Klein sert à stabiliser ses 7 poses."""
    if cat and cat.get('format') == 'ekole.personnages/4' and asset.get('origine','original') != 'original':
        if asset['type'] == 'role':
            # Portrait ethnique neutre: même costume et accessoires que le maître de base,
            # mais identité/traits distincts explicitement demandés par le prompt.
            target = _master_officiel(asset)
            targets = [(target, reference_path(base, target))]
        else:
            # Les sept poses utilisent le portrait neutre dérivé (généré avec Klein),
            # pas le visage du maître de base. Compatibilité avec maîtres variantes anciens.
            target = _target_for(asset, cat)
            derived = _derived_neutral_path(base, asset)
            source = derived if derived.is_file() else reference_path(base, target)
            targets = [(target, source)]
        # Un seul sujet source. Ajouter le fermier comme 2e image pouvait
        # provoquer une planche de plusieurs personnages avec Klein 4B.
        return [(name, path.read_bytes()) for name, path in targets if path.is_file()]
    identity = _target_for(asset, cat)
    # Une pose doit conserver une seule identité visuelle. Le maître a déjà
    # le style Ékole : ne pas ajouter la référence fermier comme 2e sujet.
    targets = (identity,) if cat and cat.get('format') == 'ekole.personnages/4' and asset['type'] == 'compagnon' else (identity, 'style')
    return [(target, reference_path(base, target).read_bytes())
            for target in targets if reference_path(base, target).is_file()]



def approve_master(root, base, asset_id):
    """Après revue humaine, prend un candidat neutre et l’enregistre comme référence d’identité."""
    _, _, cat = read_catalogue(root, base)
    asset = next((a for a in cat['assets'] if a['id'] == asset_id), None)
    if cat['format'] not in ('ekole.personnages/2','ekole.personnages/3','ekole.personnages/4') or not asset or _phase(asset, cat) != 'maitre':
        raise ValueError('Choisis un portrait neutre officiel : seuls les 76 portraits originaux (38 rôles × garçon/fille) sont des maîtres à approuver.')
    path = candidate_path(base, asset_id)
    if not path.is_file() or path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError('Le candidat du portrait maître est absent.')
    Image, _, _ = _pillow()
    with Image.open(path) as img:
        if img.format != 'PNG' or img.size != (512, 512) or img.mode != 'RGBA' or img.getchannel('A').getextrema()[0] >= 255:
            raise ValueError('Le candidat maître doit être un PNG transparent 512×512 vérifié.')
    saved = save_reference(root, base, asset_id, base64.b64encode(path.read_bytes()).decode('ascii'))
    saved['message'] = 'Portrait maître approuvé; génération des sept autres poses autorisée.'
    return saved

def _reference(base, asset):
    """Accès de compatibilité aux références déjà utilisées par le premier module."""
    refs = _references(base, asset)
    return (refs[0][1], refs[0][0]) if refs else (None, None)


def prompt(asset, cat, style, has_identity=False, has_style=False, has_template=False):
    return build_prompt(asset, cat, style, has_identity=has_identity, has_style=has_style,
                        has_template=has_template)


# Sur les portraits neutres dérivés, une instruction prioritaire d'édition
# d'UNE figure reste active même si un prompt complet a été personnalisé.
# Traits précis d’un personnage fictif pour chaque variante, non de tous les
# membres d’une origine. Les noms de variantes servent uniquement d’index.
_ASPECT_EDITS = {
    'asiatique': (
        'warm golden-beige complexion; straight dark-black or very dark-brown hair; '
        'naturally almond-shaped dark-brown eyes with a subtle epicanthic fold; '
        'soft individual facial proportions; clear natural eye details'
    ),
    'noir': (
        'deep richly brown skin; naturally tightly curled or coiled dark hair; '
        'dark-brown eyes and distinctive but non-exaggerated individual facial proportions'
    ),
    'autochtone': (
        'medium warm copper-brown skin tone; thick dark straight or gently wavy hair; '
        'dark-brown eyes; gentle oval face with individual, natural features; '
        'contemporary clothing, no ceremonial or sacred imagery'
    ),
    'arabe': (
        'natural warm LIGHT-TO-MEDIUM GOLDEN TAN / HONEY-BEIGE BROWN SKIN, clearly lighter than deep brown, '
        'with neutral-warm golden undertones; skin must NEVER be green, gray-green, khaki, gray, '
        'olive-green, muddy or tinted by a green garment; face, neck, arms and hands share one '
        'consistent warm human skin tone; dark-brown softly wavy hair, dark-brown eyes, '
        'naturally defined brows, individual non-exaggerated facial features; '
        'preserve job outfit and accessories, not the reference face; '
        'do not add assumed religious or traditional clothing'
    ),
}

def _single_character_guard(asset, cat, statement):
    if not (cat.get('format') == 'ekole.personnages/4'
            and asset.get('type') == 'role'
            and asset.get('origine', 'original') in _ASPECT_EDITS):
        return statement
    identity = _ASPECT_EDITS[asset['origine']]
    instruction = (
        'SINGLE-CHARACTER EDIT OF IMAGE 1 — PRIORITY VISUAL INSTRUCTIONS: '
        'Draw exactly ONE full-body, centered illustrated child, standing alone. '
        'The input image is a reference for the JOB OUTFIT, PROPS, COLORS, POSE, COMPOSITION '
        'AND ART STYLE ONLY. It is NOT a facial-identity reference. '
        'Make a genuinely NEW fictional individual, not the source child with only a slight recolor. '
        'Clearly redesign the visible complexion, hairstyle, eye shape and overall face details '
        'to create this specific visual appearance: ' + identity + '. '
        'Do not assume these traits describe everyone from an ethnic background. '
        'Preserve the SAME profession, recognisable clothing, accessories, warm 2D art style '
        'and a similar full-body scale. Keep clothing colors, NOT the original face. '
        'Never create a group, lineup, character sheet, collage, split screen, duplicate faces, '
        'background people, or extra figures. Exactly one head, two arms, two hands and two legs. '
        'No people drawn on held paper or blueprints. Plain empty backdrop. '
        'No caricature, racial exaggeration, traditional costume, or cultural symbols. '
        'One child. One character. One scene.'
    )
    return instruction + '\n\n' + statement


def prepared_prompt(base, asset, cat, style):
    """Le même prompt (avec éditions sauvegardées) pour aperçu et génération."""
    ensure_style_reference(base)
    refs = _references(base, asset, cat)
    names = [name for name, _ in refs]
    built = prompt(asset, cat, style, has_identity=_target_for(asset, cat) in names,
                   has_style='style' in names, has_template=(_phase(asset, cat) == 'variante' and asset['type'] == 'role'
                                 and _master_officiel(asset) in names))
    effective = prompts_editables.effective_prompt(base, asset, built)
    return _single_character_guard(asset, cat, effective), refs


def editable_prompt(root, base, asset_id, style):
    """Lire les deux niveaux d'édition, sans lancer de génération."""
    _, _, cat = read_catalogue(root, base)
    asset = next((a for a in cat['assets'] if a['id'] == asset_id), None)
    if asset is None:
        raise ValueError('Personnage inconnu.')
    ensure_style_reference(base)
    refs = _references(base, asset, cat)
    names = [name for name, _ in refs]
    built = prompt(asset, cat, style, has_identity=_target_for(asset, cat) in names,
                   has_style='style' in names, has_template=(_phase(asset, cat) == 'variante' and asset['type'] == 'role'
                                 and _master_officiel(asset) in names))
    result = prompts_editables.editor_data(base, asset, built)
    result['references'] = names
    result['prompt_effectif'] = _single_character_guard(asset, cat, result['prompt_effectif'])
    return result


def save_prompt_edit(root, base, asset_id, scope, text=None, reset=False):
    """Enregistrer un prompt local, sans modifier les PNG ni le catalogue Ékole."""
    _, _, cat = read_catalogue(root, base)
    asset = next((a for a in cat['assets'] if a['id'] == asset_id), None)
    if asset is None:
        raise ValueError('Personnage inconnu.')
    return prompts_editables.edit(base, asset, scope, text, reset)


def preview_prompt(root, base, asset_id, style):
    _, _, cat = read_catalogue(root, base)
    asset = next((a for a in cat['assets'] if a['id'] == asset_id), None)
    if asset is None:
        raise ValueError('Personnage inconnu.')
    statement, refs = prepared_prompt(base, asset, cat, style)
    return {'id': asset_id, 'prompt': statement, 'version': PROMPT_VERSION,
            'references': [name for name, _ in refs],
            'master_required': cat['format'] in ('ekole.personnages/2','ekole.personnages/3','ekole.personnages/4')
                               and _phase(asset, cat) != 'maitre' and not _prerequisite_ready(base, asset, cat)}


def normalize_png(cutout):
    """Exige un vrai détourage avec alpha, centre le personnage dans un PNG 512×512."""
    Image, ImageOps, UnidentifiedImageError = _pillow()
    try:
        with Image.open(BytesIO(cutout)) as source:
            if source.width * source.height > 20_000_000:
                raise ValueError('Image trop grande.')
            if 'A' not in source.getbands() and 'transparency' not in source.info:
                raise ValueError('Le modèle de détourage n’a pas renvoyé de transparence.')
            image = ImageOps.exif_transpose(source).convert('RGBA')
            alpha = image.getchannel('A')
            if alpha.getextrema()[0] >= 255:
                raise ValueError('Fond toujours opaque : image non publiable.')
            bbox = alpha.point(lambda a: 255 if a > 12 else 0).getbbox()
            if not bbox:
                raise ValueError('Détourage entièrement transparent.')
            image = image.crop(bbox)
            image.thumbnail((450, 450), Image.Resampling.LANCZOS)
            canvas = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
            canvas.alpha_composite(image, ((512 - image.width) // 2, (512 - image.height) // 2))
            out = BytesIO()
            canvas.save(out, 'PNG', optimize=True)
            return out.getvalue()
    except (UnidentifiedImageError, OSError):
        raise ValueError('Image détourée invalide.') from None


def publish(root, base, selected):
    """Publie uniquement les PNG approuvés et sauvegarde le catalogue avant changement."""
    pack_root, cat_path, cat = read_catalogue(root, base)
    if not isinstance(selected, list) or not selected or len(selected) > 1000:
        raise ValueError('Choisis au moins un personnage à publier.')
    if len(set(selected)) != len(selected):
        raise ValueError('Sélection dupliquée.')
    assets = {a['id']: a for a in cat['assets']}
    prepared = []
    for key in selected:
        if not isinstance(key, str) or key not in assets:
            raise ValueError('Personnage inconnu : ' + str(key))
        source = candidate_path(base, key)
        if not source.is_file() or source.stat().st_size > MAX_IMAGE_BYTES:
            raise ValueError('Candidat PNG absent ou trop gros : ' + key)
        # Revérifie la transparence et le format même si le fichier a été remplacé après génération.
        Image, _, _ = _pillow()
        with Image.open(source) as img:
            img.verify()  # vérification du flux, avant tout décodage de pixels
        with Image.open(source) as img:
            if img.format != 'PNG' or img.size != (512, 512) or img.mode != 'RGBA' or img.getchannel('A').getextrema()[0] >= 255:
                raise ValueError('PNG non conforme (512×512, RGBA, fond transparent) : ' + key)
        data = source.read_bytes()
        destination = _file_under(cat_path.parent, assets[key]['fichier'])
        prepared.append((key, data, destination))
    # Sauvegarde du catalogue ET des images écrasées : retour arrière possible.
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    backup_folder = cat_path.parent / 'sauvegardes' / timestamp
    backup = backup_folder / 'catalogue.json'
    backup_folder.mkdir(parents=True, exist_ok=False)
    shutil.copy2(cat_path, backup)
    originals = []
    for key, data, dest in prepared:
        if dest.exists():
            previous = backup_folder / dest.relative_to(cat_path.parent)
            previous.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dest, previous)
            originals.append((dest, previous))
        else:
            originals.append((dest, None))
    try:
        for key, data, dest in prepared:
            _atomic(dest, data)
            assets[key]['statut'] = 'pret'
            assets[key]['sha256'] = 'sha256:' + hashlib.sha256(data).hexdigest()
        # Le catalogue est le dernier fichier écrit pour empêcher une publication partielle déclarée prête.
        _atomic(cat_path, (json.dumps(cat, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    except OSError:
        # Évite de laisser des images partiellement publiées en cas de disque plein, etc.
        for dest, previous in originals:
            if previous is None:
                dest.unlink(missing_ok=True)
            else:
                shutil.copy2(previous, dest)
        shutil.copy2(backup, cat_path)
        raise
    return {'published': len(prepared), 'backup': str(backup)}


# Pro : seulement 76 portraits maîtres originaux; Klein : 304 dérivés + 2660 poses.
# Ces modes n'affectent ni les moteurs pédagogiques ni les assets déjà produits.
AUTOMATIC_ENGINES = {
    'auto-4b': ('replicate-pro', 'replicate-klein-4b'),
    'auto-9b': ('replicate-pro', 'replicate-klein-9b'),
}
AVATAR_ENGINES = frozenset(('replicate-pro', 'replicate-klein-9b', 'replicate-klein-4b', *AUTOMATIC_ENGINES))


def chosen_engine(policy, asset):
    if policy not in AVATAR_ENGINES:
        raise ValueError('Moteur Replicate inconnu pour les personnages.')
    if policy in AUTOMATIC_ENGINES:
        master_model, pose_model = AUTOMATIC_ENGINES[policy]
        return master_model if asset['type'] == 'role' and asset.get('origine','original') == 'original' else pose_model
    return policy


# Deux modes de détourage : local gratuit (Rembg) ou Bria payant sur demande.
BACKGROUND_METHODS = frozenset(('local', 'bria'))
REMBG_MODEL = 'isnet-general-use'


def ensure_background_method(method):
    if method not in BACKGROUND_METHODS:
        raise ValueError('Détourage inconnu. Choisis Local (Rembg) ou Bria (payant).')
    if method == 'local':
        local_cutout_session()  # Préparation AVANT toute requête payante Replicate.
    return method


from functools import lru_cache


@lru_cache(maxsize=1)
def local_cutout_session():
    """Charge le modèle open source une seule fois par démarrage (CPU / Windows).

    Le premier chargement peut télécharger les poids depuis la source du projet
    rembg. À faire avant d'engager un lot payant Replicate.
    """
    try:
        from rembg import new_session
    except ImportError:
        raise ValueError('Détourage local non installé. Exécute PREPARER_DETOURAGE_LOCAL.cmd dans Atelier-Images.') from None
    try:
        return new_session(REMBG_MODEL)
    except Exception as exc:
        raise ValueError('Impossible de préparer le modèle local Rembg. '
                         'Lance PREPARER_DETOURAGE_LOCAL.cmd. Détail : '
                         + str(exc)[:180]) from exc


def remove_background(raw, token, method='local', *, image_url=None):
    if method == 'bria':
        if not token:
            raise ValueError('Jeton Replicate requis pour le détourage Bria payant.')
        return fournisseurs.replicate_remove_background(token, raw, image_url=image_url)
    if method != 'local':
        raise ValueError('Mode de détourage inconnu.')
    session = local_cutout_session()
    try:
        from rembg import remove
        result = remove(raw, session=session)
        if not isinstance(result, bytes):
            raise ValueError('Le détourage local n’a pas renvoyé un fichier image.')
        return result
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError('Échec du détourage local : ' + str(exc)[:180]) from exc


def raw_path_for(base, asset_id):
    if not ID.fullmatch(asset_id):
        raise ValueError('Identifiant de ressource invalide.')
    return base / 'donnees' / 'personnages' / 'bruts' / (asset_id + '.webp')


def redetourer(base, asset, token='', method='local'):
    """Réutilise l'image brute sauvegardée, sans nouvelle génération payante."""
    ensure_background_method(method)
    raw_path = raw_path_for(base, asset['id'])
    if (not raw_path.is_file() or raw_path.is_symlink() or
            not 0 < raw_path.stat().st_size <= MAX_IMAGE_BYTES):
        raise ValueError('Image brute absente : impossible de redétourer sans régénération.')
    raw = raw_path.read_bytes()
    cutout = remove_background(raw, token, method)
    image = normalize_png(cutout)
    _atomic(candidate_path(base, asset['id']), image)
    metadata_path = base / 'donnees' / 'personnages' / 'candidats' / (asset['id'] + '.json')
    if metadata_path.is_file():
        try:
            metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
        except (ValueError, OSError):
            metadata = {'id': asset['id']}
    else:
        metadata = {'id': asset['id']}
    metadata['background_method'] = method
    metadata['redetoured_at'] = datetime.now(timezone.utc).isoformat()
    _atomic(metadata_path, (json.dumps(metadata, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    return image


def generate_one(base, asset, cat, style, token, engine='auto-4b', background='local', progress=None):
    def report(message):
        if progress is not None:
            progress(message)
    actual_engine = chosen_engine(engine, asset)
    report('Préparation du prompt et des références (' + asset['id'] + ').')
    statement, refs = prepared_prompt(base, asset, cat, style)
    error = precondition_error(base, asset, cat)
    if error:
        raise ValueError(error)
    ensure_background_method(background)
    references = [data for _, data in refs]
    reference = references if len(references) > 1 else (references[0] if references else None)
    raw, url = fournisseurs.replicate_image(actual_engine, token, statement, reference,
                                              aspect_ratio="1:1", return_url=True, progress=report)
    # La sortie brute est enregistrée AVANT le détourage. Elle reste récupérable
    # même si le modèle local de suppression de fond échoue ensuite.
    report('Enregistrement local de l’image brute (' + asset['id'] + ').')
    raw_path = raw_path_for(base, asset['id'])
    _atomic(raw_path, raw)
    report('Détourage ' + ('Rembg local' if background == 'local' else 'Bria') + ' (' + asset['id'] + ').')
    cutout = remove_background(raw, token, background, image_url=url)
    image = normalize_png(cutout)
    report('Enregistrement du PNG transparent (' + asset['id'] + ').')
    _atomic(candidate_path(base, asset['id']), image)
    meta = {'id': asset['id'], 'engine': actual_engine, 'selection_mode': engine,
            'background_method': background,
            'reference': refs[0][0] if refs else None,
            'references': [name for name, _ in refs], 'prompt_version': PROMPT_VERSION,
            'prompt_sha256': hashlib.sha256(statement.encode()).hexdigest(),
            'produced_at': datetime.now(timezone.utc).isoformat()}
    _atomic(base / 'donnees' / 'personnages' / 'candidats' / (asset['id'] + '.prompt.txt'),
            statement.encode('utf-8'))
    _atomic(base / 'donnees' / 'personnages' / 'candidats' / (asset['id'] + '.json'),
            (json.dumps(meta, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    return image
