"""Mode libre Ékole : 38 rôles × 8 poses, sans portrait maître ni référence image.

Le catalogue /4 et ses 3 040 anciennes ressources restent intacts. Ce module
possède son propre plan aléatoire persistant et publie dans un espace distinct.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from collections import Counter
import hashlib
import json
import random
import re
import secrets
import shutil

import personnages_atelier as avatars
import prompts_editables
from prompts_personnages import ROLE_BRIEFS, POSES

VERSION = 'ekole.libres/1'
ORIGINES = ('original', 'asiatique', 'noir', 'autochtone', 'arabe')
GENRES = ('garcon', 'fille')
SINGLE = (
    'IMPÉRATIF : une seule image avec EXACTEMENT UN personnage entier, '
    'de la tête aux chaussures; UNE SEULE pose de ce personnage. '
    'Ne dessine aucun autre personnage, aucune petite silhouette, aucune planche, '
    'aucune feuille de modèles, aucune juxtaposition, aucune vignette, aucun doublon. '
    'Deux bras, deux mains, deux jambes anatomiquement cohérents; '
    'les accessoires de métier ne sont pas d’autres personnages. '
    'Fond uni beige très pâle pour détourage local; pas de texte, logo, cadre ni décor.'
)
STYLE = (
    'Illustration 2D de livre jeunesse québécois, style Ékole Québec : '
    'contours brun ardoise fins, couleurs douces, formes arrondies, '
    'ombrage discret, dessin chaleureux, bienveillant, lisible en 64 pixels. '
    'Une seule scène, pas de dessin 3D, pas de photoréalisme.'
)
APPEARANCES = {
    'original': 'Peau beige à beige rosé, cheveux châtains ou blonds, traits individuels naturels.',
    'asiatique': 'Pour cet individu fictif : cheveux noirs lisses, teint beige doré, yeux bruns en amande dessinés naturellement, sans exagération.',
    'noir': 'Pour cet individu fictif : peau brune foncée, cheveux noirs crépus ou bouclés serrés, traits naturels et individuels.',
    'autochtone': 'Pour cet individu fictif : peau brune cuivrée, cheveux foncés lisses ou ondulés, yeux bruns, traits naturels; aucun symbole cérémoniel.',
    'arabe': 'Pour cet individu fictif : peau beige dorée à brune moyenne, ton chaud sans reflet verdâtre, cheveux brun foncé ondulés, yeux bruns; aucun costume religieux imposé.',
}


# Contraintes ajoutées par l’overlay cumulatif, même en cas de prompt personnalisé.
CONTRAINTES_ROLE_ENFANT_ET_CASQUE = {
    'danseur': (
        'PRIORITÉ DE SUJET : représenter un ENFANT du primaire de 6 à 10 ans. '
        'Visage et proportions clairement enfantines; aucune silhouette adolescente ou adulte, '
        'aucun maquillage ni tenue de danse glamour.'
    ),
    'mineur': (
        'PRIORITÉ D’ACCESSOIRE : un casque de mine de taille appropriée bien ENFONCÉ sur la tête. '
        'Toute coiffure, même bouclée ou crépue, doit rentrer sous le casque. '
        'Aucun cheveu qui dépasse plus haut que le casque, aucun casque flottant, '
        'aucun cheveu qui traverse la coque.'
    ),
}

def plan_path(base: Path) -> Path:
    return base / 'donnees' / 'personnages' / 'libres' / 'plan.json'


def _roles(cat: dict) -> list[tuple[str, str]]:
    ids = {c['role_id'] for c in cat['compagnons'] if c.get('role_id') in ROLE_BRIEFS}
    return sorted(((role, next((c['nom'].split(' (')[0] for c in cat['compagnons']
                               if c.get('role_id') == role), role)) for role in ids))


def _plan_for_roles(roles, seed: str) -> dict:
    output = {}
    for idx, (role, _) in enumerate(roles):
        rng = random.Random(int(hashlib.sha256((seed + ':' + role).encode()).hexdigest(), 16))
        origins = list(ORIGINES)
        # Chacune des cinq variantes est visible dans chaque métier; trois bonus
        # répartis sans favoriser toujours la même apparence.
        extra = list(ORIGINES)
        rng.shuffle(extra)
        origins += [extra[(idx + j) % len(extra)] for j in range(3)]
        rng.shuffle(origins)
        genders = ['garcon'] * 4 + ['fille'] * 4
        rng.shuffle(genders)
        for pose, genre, origine in zip(POSES, genders, origins):
            output[f'libre-{role}-{pose}'] = {'presentation': genre, 'origine': origine}
    return output


def load_plan(base: Path, cat: dict) -> dict:
    path = plan_path(base)
    roles = _roles(cat)
    desired = {f'libre-{role}-{pose}' for role, _ in roles for pose in POSES}
    if path.exists():
        if path.is_symlink() or path.stat().st_size > 120_000:
            raise ValueError('Plan de variantes libres non sécurisé ou trop volumineux.')
        data = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(data, dict) or data.get('format') != VERSION or
            set(data.get('choix', {})) != desired or
            any(not isinstance(v,dict) or v.get('origine') not in ORIGINES or
                v.get('presentation') not in GENRES for v in data['choix'].values())):
            raise ValueError('Plan des variantes libres incohérent; aucune image modifiée.')
        return data
    # Le plan est généré UNE FOIS et reste stable entre les relances.
    data = {'format': VERSION, 'seed': secrets.token_hex(12), 'choix': {}}
    data['choix'] = _plan_for_roles(roles, data['seed'])
    if set(data['choix']) != desired:
        raise ValueError('Plan libre incomplet.')
    if path.parent.is_symlink():
        raise ValueError('Dossier des variantes libres non sécurisé.')
    avatars._atomic(path, (json.dumps(data, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    return data


def reroll(base: Path, cat: dict) -> dict:
    """Réattribue uniquement les poses pas encore produites ni publiées."""
    current = load_plan(base, cat)
    old = current['choix']
    new_seed = secrets.token_hex(12)
    updated = _plan_for_roles(_roles(cat), new_seed)
    published = {a['id'] for a in cat.get('illustrations_libres', []) if a.get('statut') == 'pret'}
    locked = 0
    for asset_id in updated:
        if avatars.candidate_path(base,asset_id).exists() or asset_id in published:
            updated[asset_id] = old[asset_id]
            locked += 1
    current = {'format': VERSION, 'seed': new_seed, 'choix': updated}
    avatars._atomic(plan_path(base), (json.dumps(current, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    return {'changed': len(updated)-locked, 'locked': locked}


def assets(base: Path, cat: dict) -> list[dict]:
    plan = load_plan(base, cat)['choix']
    published = {a['id']:a for a in cat.get('illustrations_libres', [])}
    rows = []
    for role, nom in _roles(cat):
        for pose in POSES:
            key = f'libre-{role}-{pose}'
            choice = plan[key]
            file = avatars.candidate_path(base, key)
            record = published.get(key, {})
            rows.append({
                'id': key, 'libre': True, 'type': 'compagnon', 'phase': 'libre',
                'role_id': role, 'role_nom': nom, 'pose': pose, 'presentation': choice['presentation'],
                'origine': choice['origine'], 'personnage': role,
                'alt': f'{nom} · {pose} · {"fille" if choice["presentation"] == "fille" else "garçon"} · {choice["origine"]}',
                'statut': record.get('statut','a_generer'), 'candidate': file.is_file(),
                'preview': f'/api/personnages/apercu/{key}' if file.is_file() else None,
                'master_preview': None, 'master_ready': True, 'template_ready': True,
                'reference': None,
            })
    return rows


def inventory(base: Path, cat: dict) -> dict:
    rows = assets(base, cat)
    return {'mode':'libre', 'assets': rows, 'roles':[{'id':r,'nom':n} for r,n in _roles(cat)],
            'counts': {'total':len(rows),'candidats':sum(a['candidate'] for a in rows),
                       'publies':sum(a['statut']=='pret' for a in rows),
                       'maitres':0,'maitres_approuves':0,'variantes':0,
                       'variantes_creees':0,'poses':len(rows)},
            'targets':[], 'style':STYLE, 'style_installed':False}


def _built_prompt(asset: dict, style: str) -> str:
    genre = 'garçon' if asset['presentation'] == 'garcon' else 'fille'
    pose = asset['pose']
    built = ('Crée maintenant UNE illustration originale, indépendante des autres. '
             f'Personnage fictif : {genre}, métier : {asset["role_nom"]}. '
             f'Description du métier : {ROLE_BRIEFS[asset["role_id"]]} '
             f'Action de cette image seulement ({pose}) : {POSES[pose]}. '
             f'Apparence de CE personnage : {APPEARANCES[asset["origine"]]} '
             f'{STYLE} {style.strip() if style else ""} {SINGLE}')
    return built


def prompt(base: Path, asset: dict, style: str) -> str:
    built = _built_prompt(asset, style)
    # Un prompt de rôle personnalisé s'applique aussi au mode libre.
    # L'éditeur d'image peut remplacer la description, mais pas la règle de sujet unique.
    effective = prompts_editables.effective_prompt(base, asset, built)
    extra = CONTRAINTES_ROLE_ENFANT_ET_CASQUE.get(asset.get('role_id'))
    return effective + ('\n' + extra if extra else '') + '\nPRIORITÉ ABSOLUE : ' + SINGLE


def editor_data(base: Path, asset: dict, style: str):
    data=prompts_editables.editor_data(base, asset, _built_prompt(asset,style))
    extra = CONTRAINTES_ROLE_ENFANT_ET_CASQUE.get(asset.get('role_id'))
    data['prompt_effectif'] = data['prompt_effectif'] + ('\n' + extra if extra else '') + '\nPRIORITÉ ABSOLUE : ' + SINGLE
    return data


def generate_one(base, asset, style, token, engine='auto-4b', background='local', progress=None):
    # Même pipeline sécurisé que l'Atelier : téléchargement R2, WebP brut avant Rembg,
    # PNG transparent 512, sauvegarde du prompt et statut d'avancement.
    p = prompt(base, asset, style)
    actual = {'auto-4b':'replicate-klein-4b','auto-9b':'replicate-klein-9b'}.get(engine,engine)
    if actual not in ('replicate-klein-4b','replicate-klein-9b','replicate-pro'):
        raise ValueError('Moteur Replicate invalide.')
    def report(message):
        if progress: progress(message)
    avatars.ensure_background_method(background)
    report('Génération libre : aucune référence de maître, un seul sujet')
    # Aucune image source transmise : ni fermier ni ancien portrait maître.
    raw, url = avatars.fournisseurs.replicate_image(actual, token, p, None,
                                                    aspect_ratio='1:1', return_url=True, progress=report)
    avatars._atomic(avatars.raw_path_for(base,asset['id']), raw)
    report('Image brute enregistrée. Détourage ' + background)
    image = avatars.normalize_png(avatars.remove_background(raw,token,background,image_url=url))
    avatars._atomic(avatars.candidate_path(base,asset['id']),image)
    meta = {'id':asset['id'],'mode':VERSION,'presentation':asset['presentation'],'origine':asset['origine'],
            'pose':asset['pose'],'model':actual,'reference':None,'references':[],
            'produced_at':datetime.now(timezone.utc).isoformat(),
            'prompt_sha256':hashlib.sha256(p.encode()).hexdigest(),'background_method':background}
    folder = avatars.candidate_path(base,asset['id']).parent
    avatars._atomic(folder / (asset['id']+'.prompt.txt'),p.encode())
    avatars._atomic(folder / (asset['id']+'.json'),(json.dumps(meta,ensure_ascii=False,indent=2)+'\n').encode())
    return image


def publish(pack_root, cat_path: Path, cat: dict, base: Path, selected: list[str]):
    entries = {a['id']:a for a in assets(base,cat)}
    if (not isinstance(selected,list) or not selected or len(selected)>1000 or
        len(set(selected))!=len(selected) or any(key not in entries for key in selected)):
        raise ValueError('Sélection de publication libre incorrecte.')
    existing = {a['id']:a for a in cat.get('illustrations_libres',[])}
    prepared = []
    for key in selected:
        row = entries[key]
        f = avatars.candidate_path(base,key)
        if not f.is_file() or f.is_symlink() or f.stat().st_size>avatars.MAX_IMAGE_BYTES:
            raise ValueError('Candidat libre absent : '+key)
        data = f.read_bytes()
        # Ne publie pas de PNG corrompu, même si les aperçus semblent présents.
        normalised = avatars.normalize_png(data)
        if data != normalised: data = normalised
        target = f'images/illustrations-libres/{row["role_id"]}/{row["pose"]}.png'
        prepared.append((row,data,avatars._file_under(cat_path.parent,target),target))
    backup = base / 'donnees' / 'personnages' / 'sauvegardes-publication' / ('libres-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True,exist_ok=False)
    shutil.copy2(cat_path,backup/'catalogue.json')
    old_files = []
    for row,data,path,target in prepared:
        prior = (backup / row['role_id'] / (row['pose']+'.png')) if path.is_file() else None
        if prior:
            prior.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,prior)
        old_files.append((path,prior))
    try:
        for row,data,path,target in prepared:
            avatars._atomic(path,data)
            existing[row['id']] = {'id':row['id'],'role_id':row['role_id'],'pose':row['pose'],
                                   'presentation':row['presentation'],'origine':row['origine'],
                                   'type':'libre','statut':'pret','fichier':target,
                                   'alt':row['alt'],'sha256':'sha256:'+hashlib.sha256(data).hexdigest()}
        # Collection distincte, compatible avec l'ancien catalogue /4.
        cat['illustrations_libres'] = list(sorted(existing.values(),key=lambda a:a['id']))
        avatars._atomic(cat_path,(json.dumps(cat,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    except Exception:
        for path,prior in old_files:
            if prior: shutil.copy2(prior,path)
            else: path.unlink(missing_ok=True)
        shutil.copy2(backup/'catalogue.json',cat_path)
        raise
    return {'published':len(prepared),'backup':str(backup)}
