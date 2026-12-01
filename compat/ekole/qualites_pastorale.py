"""Comparateur pastoral : quatre essais indépendants par prompt, sans modifier le pack.

Les colonnes représentent des essais (pas des classements automatiques). Le choix de
qualité appartient à l'éditeur. Les essais sont enregistrés dans donnees/ecole-pastorale.
"""
from __future__ import annotations

from contextlib import closing
from io import BytesIO
import hashlib
import json
from pathlib import Path

import catalogues
import generation as gen
from collections_images import state_for

# Grades 1 à 3 : images fixes. Grade 4 : courte animation MP4 tirée du grade 3.
GRADES = {
    'g1': {'name': 'Grade 1 · Klein 4B', 'model': 'replicate-klein-4b', 'unit_usd': 0.001},
    'g2': {'name': 'Grade 2 · Klein 9B', 'model': 'replicate-klein-9b', 'unit_usd': 0.015},
    'g3': {'name': 'Grade 3 · FLUX.2 Pro', 'model': 'replicate-pro', 'unit_usd': 0.030},
    'g4': {'name': 'Grade 4 · Recraft V4.1 · design', 'model': 'recraft-v4.1', 'unit_usd': 0.040},
    'g5': {'name': 'Grade 5 · Nano Banana Pro · prestige', 'model': 'nano-banana-pro', 'unit_usd': 0.150},
    'g6': {'name': 'Grade 6 · MiniMax H3 · vidéo 2K / 8 s', 'model': 'minimax/h3', 'unit_usd': 1.04, 'kind': 'video'},
}
PROFILE = 'ecole-pastorale'
MAX_ROWS = 12  # Pagination de la galerie uniquement.
MAX_SELECTED_PROMPTS = 768  # Catalogue complet
MAX_GENERATIONS = 768
MAX_LUXE_VIDEOS_PER_BATCH = 5  # Environ 5,20 USD maximum de vidéos par lot.
LUXE_RATING_KEY = 'g4_minimax_h3_2k'  # Ne reprend ni les notes g4 Pro/Wan ni les notes Veo.


def load_pack(body):
    if not isinstance(body, dict) or body.get('profile') != PROFILE:
        raise ValueError('Comparateur réservé au profil École Pastorale.')
    root = body.get('root', '')
    if not isinstance(root, str) or len(root) > 1024:
        raise ValueError('Chemin pastoral invalide.')
    state, themes, jobs = None, None, None
    state, themes, _, _, jobs = catalogues.load(PROFILE, root)
    return state, themes, jobs


def prompt_version(job):
    return hashlib.sha256(job.prompt.encode('utf-8')).hexdigest()[:16]


def _grade_state(state: Path, grade: str, job=None):
    folder = state / 'qualites' / grade
    return folder / 'versions' / prompt_version(job) if job is not None else folder


def grade_output_state(state: Path, grade: str, job):
    """Nouvelles images séparées des anciens fichiers grade 4 Pro/Wan."""
    base = _grade_state(state, grade, job)
    if grade == 'g4':
        return base / 'recraft-v4-1'
    if grade == 'g5':
        return base / 'nano-banana-pro'
    return base


def evaluation_key(grade):
    return {'g4': 'g4_recraft_v41', 'g5': 'g5_nano_banana_pro',
            'g6': LUXE_RATING_KEY}.get(grade, grade)

def image_path(state: Path, grade: str, job):
    """Retrouve les essais fixes ou vidéo sans confondre d'anciennes productions."""
    if grade == 'g6':
        path = video_path(state, job)
        return path if path.is_file() and not path.is_symlink() else None
    if grade not in GRADES:
        raise ValueError('Grade inconnu.')
    path = gen.output_path(grade_output_state(state, grade, job), job)
    if path.is_file() and not path.is_symlink():
        return path
    if grade in ('g1', 'g2', 'g3'):
        former = gen.output_path(state_for(state, GRADES[grade]['model']), job)
        marker = former.with_suffix('.prompt-sha256')
        if (former.is_file() and not former.is_symlink() and
                marker.is_file() and not marker.is_symlink() and
                marker.read_text(encoding='ascii').strip() == hashlib.sha256(job.prompt.encode('utf-8')).hexdigest()):
            return former
    return None

def video_path(state: Path, job):
    """Utilise exactement la même arborescence versionnée que les images fixes."""
    # Nouveau dossier distinct : ne réutilise jamais le grade 4 Wan Fast de V2.
    return gen.output_path(_grade_state(state, 'g4', job) / 'minimax-h3-2k-8s', job).with_suffix('.mp4')


def evaluations_path(state: Path):
    return state / 'qualites' / 'evaluations.json'


def read_evaluations(state: Path):
    path = evaluations_path(state)
    if not path.exists():
        return {}
    if path.is_symlink() or path.stat().st_size > 500_000:
        raise ValueError('Fichier d’évaluations invalide.')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('format') != 'ekole.pastorale.qualites/1' or not isinstance(data.get('scenes'), dict):
        raise ValueError('Format des évaluations pastorales inconnu.')
    return data['scenes']


def _file_url(state: Path, image: Path, grade: str, job):
    # L'URL est reconstruite depuis un chemin de stockage contrôlé par l'application.
    if not image.resolve().is_relative_to(state.resolve()):
        raise ValueError('Image hors du dossier de comparaison.')
    return '/f/' + image.relative_to(state.parent).as_posix()


def listing(body):
    state, themes, jobs = load_pack(body)
    choices = read_evaluations(state)
    rows = []
    for job in jobs:
        grades = {}
        for grade in GRADES:
            image = image_path(state, grade, job)
            grades[grade] = {'present': image is not None,
                             'url': _file_url(state, image, grade, job) if image else None,
                             'kind': 'video' if grade == 'g6' else 'image',
                             'source_ready': image_path(state, 'g3', job) is not None if grade == 'g6' else True}
        ev = choices.get(job.key + '@' + prompt_version(job), {})
        prior = ev.get('notes', {})
        available = {g for g in grades if grades[g]['present']}
        shown_notes = {g: prior[evaluation_key(g)] for g in available if evaluation_key(g) in prior}
        old_best = ev.get('best')
        saved_best = next((g for g in available if evaluation_key(g) == old_best), None)
        rows.append({'key': job.key, 'theme': job.theme, 'theme_name': themes[job.theme]['name'],
                     'branch': job.discipline, 'course': job.course, 'title': job.title,
                     'slot': job.slot, 'prompt': job.prompt, 'grades': grades,
                     'notes': shown_notes, 'best': saved_best})
    return {'grades': GRADES, 'rows': rows, 'total': len(rows),
            'help': 'Six grades dont deux modèles de design et une vidéo. Les grades affichés se choisissent séparément de ceux à générer.'}

def _requested_grades(body):
    """Sélection de génération, indépendante de la visibilité des colonnes."""
    requested = body.get('grades')
    if requested is None:
        # Compatibilité des anciens clients : rien de premium sauf vidéo explicite.
        requested = ['g1', 'g2', 'g3'] + (['g6'] if body.get('include_video') is True else [])
    if (not isinstance(requested, list) or not requested or len(requested) > len(GRADES) or
            len(set(str(g) for g in requested)) != len(requested) or
            any(not isinstance(g, str) or g not in GRADES for g in requested)):
        raise ValueError('Sélectionne au moins un grade valide, sans doublons.')
    return [g for g in GRADES if g in requested]


def _selected(body, state, jobs):
    keys = body.get('keys')
    if (not isinstance(keys, list) or not keys or len(keys) > MAX_SELECTED_PROMPTS or
            any(not isinstance(k, str) for k in keys) or len(set(keys)) != len(keys)):
        raise ValueError('Sélectionne de 1 à 768 prompts distincts.')
    indexed = {job.key: job for job in jobs}
    if any(k not in indexed for k in keys):
        raise ValueError('Prompt pastoral inconnu.')
    selected = [indexed[k] for k in keys]
    requested = _requested_grades(body)
    missing = [(g, job) for job in selected for g in requested if image_path(state, g, job) is None]
    if len(missing) > MAX_GENERATIONS:
        raise ValueError('Maximum 768 résultats manquants par lot. Réduis les grades ou les prompts.')
    video_count = sum(g == 'g6' for g, _ in missing)
    if video_count > MAX_LUXE_VIDEOS_PER_BATCH:
        raise ValueError('Maximum 5 vidéos LUXE par lot. Sélectionne moins de scènes.')
    if 'g6' in requested:
        planned_g3 = {job.key for g, job in missing if g == 'g3'}
        lacking = [job.key for g, job in missing if g == 'g6' and
                   image_path(state, 'g3', job) is None and job.key not in planned_g3]
        if lacking:
            raise ValueError('Grade 6 vidéo : le grade 3 doit déjà exister ou être généré dans ce lot.')
    return selected, requested, missing

def plan(body):
    state, _, jobs = load_pack(body)
    selected, requested, missing = _selected(body, state, jobs)
    video_count = sum(g == 'g6' for g, _ in missing)
    by_grade = {g: sum(x == g for x, _ in missing) for g in requested}
    return {'prompts': len(selected), 'grades': requested, 'missing_by_grade': by_grade,
            'existing': len(selected) * len(requested) - len(missing),
            'missing': len(missing), 'video_count': video_count,
            'image_count': len(missing) - video_count,
            'cost_usd': round(sum(GRADES[g]['unit_usd'] for g, _ in missing), 5),
            'note': 'Prix indicatifs Replicate : Klein 4B 0,001, Klein 9B 0,015, Pro 0,03, Recraft 0,04, Nano Banana Pro 1K 0,15, MiniMax H3 1,04 USD. Taxes et reprises exclues.'}

def record(body):
    state, _, jobs = load_pack(body)
    key = body.get('key')
    indexed = {job.key: job for job in jobs}
    if not isinstance(key, str) or key not in indexed:
        raise ValueError('Prompt pastoral inconnu.')
    grade, best, note = body.get('grade'), body.get('best'), body.get('note')
    if grade not in GRADES or note is not None and (type(note) is not int or note not in (1,2,3,4)):
        raise ValueError('Note invalide : de 1 à 4.')
    if best is not None and best not in GRADES:
        raise ValueError('Grade gagnant inconnu.')
    if note is not None and image_path(state, grade, indexed[key]) is None:
        raise ValueError('Impossible de noter une image absente.')
    if best is not None and image_path(state, best, indexed[key]) is None:
        raise ValueError('Impossible de choisir une image absente.')
    data = read_evaluations(state)
    record_key = key + '@' + prompt_version(indexed[key])
    previous = data.get(record_key, {'notes':{}, 'best':None})
    scores = dict(previous.get('notes',{}))
    target = evaluation_key(grade)
    if note is None:
        scores.pop(target, None)
    else:
        scores[target] = note
    data[record_key] = {'notes': scores, 'best': evaluation_key(best) if best is not None else None}
    payload = {'format': 'ekole.pastorale.qualites/1', 'scenes': data}
    gen.atomic_write(evaluations_path(state), (json.dumps(payload,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    return {'saved': True, 'notes': {g: scores[evaluation_key(g)] for g in GRADES if evaluation_key(g) in scores}, 'best': best}

def jobs_to_generate(body):
    state, themes, jobs = load_pack(body)
    _, _, missing = _selected(body, state, jobs)
    return state, themes, jobs, missing

