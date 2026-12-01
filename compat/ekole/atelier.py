"""Site local de préparation et de génération de visuels."""
import base64
import hashlib
from collections import Counter
from contextlib import closing, nullcontext
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
from threading import Event, Lock, Thread
from urllib.parse import unquote, urlsplit
import webbrowser

import catalogues
from comfy import ComfyGenerator
import generation as gen
import revision
import moteurs_images
import fournisseurs
from atelier_visite_bridge import Bridge as VisiteStudioBridge
import variantes
import personnages_atelier as avatars
import personnages_libres as libres
import prompts_editables
import qualites_pastorale as qualites
import modeles_design_pastorale
import pastorale_video
import pastorale_publication as pastorale_publier
from collections_images import state_for

BASE = Path(__file__).resolve().parent
DATA = BASE / 'donnees'
WEB = BASE / 'web'
BUDGET = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'Ekole' / 'GenerationImages'
SESSION = secrets.token_urlsafe(32)
RUN_LOCK = Lock()
STOP_REQUESTED = Event()
ALL_THEMES = '.tous-les-themes'
ENGINES = moteurs_images.catalogue()
PALETTES = gen.read_json(BASE / 'palettes.json')
RUN = {'active': False, 'message': '', 'gallery': '', 'mode': 'images'}
VISITE_BRIDGE = VisiteStudioBridge()


def link(path):
    return '/f/' + path.relative_to(DATA).as_posix()


def select_jobs(body, jobs):
    if body.get('allThemes') is True:
        return ALL_THEMES, '', jobs
    theme = body['theme']
    discipline = body.get('branch', '')
    selected = [j for j in jobs if j.theme == theme and (not discipline or j.discipline == discipline)]
    if not selected:
        raise ValueError('Cette branche ne contient aucun visuel.')
    return theme, discipline, selected


def load_jobs(body):
    palette = None if body.get('allThemes') is True else body.get('palette')
    state, themes, _, _, jobs = catalogues.load(body['profile'], body.get('root', ''), palette)
    return state, themes, jobs


def branch(body):
    state, _, jobs = load_jobs(body)
    return state, *select_jobs(body, jobs)


def empty_counts():
    return {'total': 0, 'done': 0, 'pending': 0}


def image_stats(state, themes, jobs):
    stats = {**empty_counts(), 'themes': {}, 'engines': {name: empty_counts() for name in ENGINES}}
    for job in jobs:
        theme = stats['themes'].get(job.theme)
        if theme is None:
            theme = {**empty_counts(), 'name': themes[job.theme]['name'], 'branches': {}}
            stats['themes'][job.theme] = theme
        branch_counts = theme['branches'].get(job.discipline)
        if branch_counts is None:
            branch_counts = theme['branches'][job.discipline] = empty_counts()
        any_done = False
        for name in ENGINES:
            has_image = gen.output_path(state_for(state, name), job).is_file()
            any_done |= has_image
            counts = stats['engines'][name]
            counts['total'] += 1
            counts['done' if has_image else 'pending'] += 1
        status = 'done' if any_done else 'pending'
        for counts in (stats, theme, branch_counts):
            counts['total'] += 1
            counts[status] += 1
    return stats


def catalogue_stats(body):
    return image_stats(*load_jobs(body))


def info(body):
    state, themes, styles, art, jobs = catalogues.load(body['profile'], body.get('root', ''))
    counts = Counter((j.theme, j.discipline) for j in jobs)
    text_only = catalogues.profiles()[body['profile']]['adapter'] == 'kristals-quebec'
    universes = gen.read_json(BASE / 'univers-visuels-quebec.json') if text_only else {}
    references = {}
    for tid, theme in themes.items():
        colors = catalogues.theme_palette(styles[tid])
        if text_only:
            prompt = catalogues.quebec_direction(theme, styles[tid], universes) + '\n\n' + art
        else:
            reference_style = {**styles[tid], 'palette': ', '.join(colors)}
            reference_style['scene'] = catalogues.without_color_instructions(reference_style['scene'])
            prompt = gen.reference_prompt(catalogues.neutral_theme(theme), reference_style,
                                          catalogues.without_color_instructions(art))
            gen.atomic_write(state / 'references' / f'{tid}.txt', prompt.encode('utf-8'))
        references[tid] = {'prompt': prompt, 'colors': colors, 'branches': {
            discipline: count for (theme_id, discipline), count in counts.items() if theme_id == tid
        }, 'name': theme['name'],
            'ready': any((state / 'references' / (tid + ext)).is_file()
                         for ext in ('.png', '.jpg', '.jpeg', '.webp'))}
    return {'themes': references, 'total': len(jobs), 'textOnly': text_only,
            'palettes': PALETTES, 'stats': image_stats(state, themes, jobs)}


def save_reference(body):
    state, theme, _, _ = branch(body)
    try:
        from PIL import Image
    except ImportError:
        raise ValueError('Installe Pillow avec py -3 -m pip install Pillow.') from None
    data = base64.b64decode(body['image'], validate=True)
    with Image.open(BytesIO(data)) as image:
        if image.width * image.height > 20_000_000:
            raise ValueError('Référence trop grande. Maximum de 20 mégapixels.')
        image.thumbnail((512, 512), Image.Resampling.LANCZOS)
        buf = BytesIO()
        image.convert('RGB').save(buf, format='JPEG', quality=92)
    folder = state / 'references'
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Un lot est déjà en cours.')
        gen.atomic_write(folder / f'{theme}.jpg', buf.getvalue())
        for ext in ('.png', '.jpeg', '.webp'):
            (folder / (theme + ext)).unlink(missing_ok=True)
    return {'saved': True}


def generation_candidates(state, jobs, comparison=False, refresh=False):
    pending = []
    missing = set()
    for job in jobs:
        path = gen.output_path(state, job)
        if not path.is_file():
            missing.add(job.key)
        elif comparison or (refresh and not revision.approval_path(state, job).is_file()):
            try:
                signature = path.with_suffix('.prompt-sha256').read_text(encoding='ascii')
            except (FileNotFoundError, UnicodeError):
                signature = ''
            if signature != hashlib.sha256(job.prompt.encode()).hexdigest():
                pending.append(job)
            continue
        else:
            continue
        pending.append(job)
    return pending, missing


def write_review(state, theme, discipline, jobs, refresh=False, engine='cloudflare'):
    if engine not in ENGINES:
        raise ValueError('Moteur inconnu.')
    comparisons = {}
    for name in ENGINES:
        group = state_for(state, name)
        if any(gen.output_path(group, job).is_file() for job in jobs):
            comparisons[name] = link(gen.write_gallery(group, theme, discipline, jobs))
    group = state_for(state, engine)
    pending, missing = generation_candidates(group, jobs, refresh=refresh)
    return {
        'comparisons': comparisons,
        'plan': link(gen.write_plan(group, theme, discipline, jobs)),
        'gallery': link(gen.write_gallery(group, theme, discipline, jobs)),
        'total': len(jobs),
        'pending': len(missing),
        'refreshable': len(pending) - len(missing)
    }


def plan(body):
    return write_review(*branch(body), refresh=body.get('refresh') is True, engine=body.get('engine','cloudflare'))



def revision_express_trash(body):
    """Liste en lecture seule des générations envoyées dans la corbeille Atelier.

    Ne réintroduit aucune image supprimée dans les publications Ékole.
    """
    state, _, jobs = load_jobs(body)
    by_key = {job.key: job for job in jobs}
    entries = []
    for engine in ENGINES:
        collection = state_for(state, engine)
        trash = collection / 'corbeille' / 'revisions'
        if not trash.is_dir():
            continue
        for manifest in trash.glob('*/manifest.json'):
            try:
                if manifest.is_symlink() or manifest.parent.is_symlink():
                    continue
                token = manifest.parent.name
                if not re.fullmatch(r'[0-9a-f]{32}', token):
                    continue
                record = json.loads(manifest.read_text(encoding='utf-8'))
                job = by_key.get(record.get('job'))
                if not job or not (manifest.parent / 'image.webp').is_file():
                    continue
                entries.append({'engine': engine, 'theme': job.theme,
                                'cours': job.course, 'titre': job.title, 'slot': job.slot,
                                'key': engine + '@' + job.key,
                                'token': engine + '@' + job.key + '@' + token,
                                'date_utc': record.get('date_utc', '')})
            except (OSError, ValueError, UnicodeError, TypeError):
                continue
    entries.sort(key=lambda row: row['date_utc'], reverse=True)
    return {'trash': entries}

def review_images(body):
    if body.get('allThemes') is True:
        raise ValueError('Choisis un thème pour réviser les images.')
    state, _, _, jobs = branch(body)
    config = catalogues.profiles()[body['profile']]
    root = None
    if config['adapter'] == 'kristals-quebec':
        custom = body.get('root', '').strip()
        root = Path(custom) if custom else BASE.parent / config['source']
    action = body.get('action')
    if action:
        if action not in ('valider', 'integrer', 'ecarter', 'supprimer', 'valider_integrer', 'remplacer', 'annuler_suppression') or (action in ('integrer', 'valider_integrer', 'remplacer') and root is None):
            raise ValueError('Action indisponible pour ce profil.')
        with RUN_LOCK:
            if RUN['active']:
                raise ValueError('Attends la fin du lot en cours.')
            with gen.exclusive_run(BUDGET / 'generation.lock'):
                if action == 'annuler_suppression':
                    return variantes.undo_delete(state, load_jobs(body)[2], body.get('tokens'), ENGINES)
                return variantes.apply(state, jobs, body.get('keys'), action, root, ENGINES)
    rows = variantes.list_variants(state, jobs, root, ENGINES)
    for row in rows:
        row['url'] = link(row.pop('path'))
    return {'images': rows, 'integration': root is not None}


def generation_worker(state, theme, discipline, jobs, limit, account, token, reference,
                      image_module, local_generator, comparison, engine, catalogue_jobs, catalogue_themes,
                      refresh=False):
    output = state_for(state, engine)
    candidates = jobs
    message = 'Lot terminé.'

    def count_saved(job):
        with RUN_LOCK:
            RUN['message'] = 'Image sauvegardée : ' + job.key

    try:
        with gen.exclusive_run(BUDGET / 'generation.lock'), gen.keep_awake(theme == ALL_THEMES):
            ledger = nullcontext(None) if local_generator else closing(gen.open_ledger(BUDGET / 'budget.sqlite3'))
            with ledger as db:
                # Le journal d'appels reste actif, mais ne bloque plus aucun nouveau lot.
                pending, missing = generation_candidates(output, candidates, False, refresh)
                selected = pending[:limit or len(pending)]
                if selected and ENGINES[engine]['mode'] == 'preset':
                    local_generator.check_assets()
                remote = None if local_generator else (lambda prompt, ref: fournisseurs.generate_cloud(engine, account, token, prompt, ref))
                completed = gen.generate(db, output, selected, account, token, reference, image_module,
                             progress=lambda msg: RUN.update(message=msg),
                             local_generator=local_generator, remote_generator=remote,
                             stop_requested=STOP_REQUESTED.is_set, on_saved=count_saved)
                if not completed:
                    message = 'Lot arrêté. Les images terminées sont disponibles dans la galerie.'
                elif not pending:
                    message = 'Toutes les images de cette branche sont déjà présentes.'
    except (OSError, ValueError) as error:
        message = str(error)
    except Exception as error:
        message = 'La génération a été interrompue (' + type(error).__name__ + ').'
    finally:
        try:
            RUN.update(write_review(state, theme, discipline, jobs, refresh, engine))
        finally:
            stats = image_stats(state, catalogue_themes, catalogue_jobs)
            with RUN_LOCK:
                RUN.update(active=False, message=message, stats=stats)


def start(body):
    state, catalogue_themes, catalogue_jobs = load_jobs(body)
    theme, discipline, jobs = select_jobs(body, catalogue_jobs)
    limit = body['limit']
    comparison = body.get('comparison', False)
    refresh = body.get('refresh') is True and not comparison
    engine = body.get('engine', 'cloudflare')
    if engine not in ENGINES:
        raise ValueError('Moteur de génération inconnu.')
    account = token = ''
    local_generator = None
    if type(limit) is not int or limit < 0:
        raise ValueError('Limite du lot invalide.')
    if comparison and limit > 24:
        raise ValueError('Mode essai limité à 24 images. Pour la nuit, décoche Mode essai et mets 0.')
    mode = ENGINES[engine]['mode']
    if theme == ALL_THEMES and comparison:
        raise ValueError('Pour générer tous les thèmes, décoche Mode essai.')
    if mode == 'preset':
        local_generator = ComfyGenerator(moteurs_images.load_workflow(ENGINES[engine]),
                                         require_lora=ENGINES[engine].get('require_lora', True))
    elif mode == 'upload':
        local_generator = ComfyGenerator(body.get('workflow'))
    else:
        account, token = body.get('account', '').strip(), body.get('token', '').strip()
        if mode == 'cloudflare' and not re.fullmatch(r'[a-fA-F0-9]{32}', account):
            raise ValueError('L’identifiant Cloudflare doit avoir 32 caractères hexadécimaux.')
        if not token or len(token) > 512 or '\n' in token or '\r' in token:
            raise ValueError('Jeton API invalide.')
    try:
        from PIL import Image
    except ImportError:
        raise ValueError('Installe Pillow avec py -3 -m pip install Pillow.') from None
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Un lot est déjà en cours.')
        text_only = catalogues.profiles()[body['profile']]['adapter'] == 'kristals-quebec'
        reference = None if local_generator or text_only or theme == ALL_THEMES or body.get('withoutReference') else gen.prepare_reference(state, theme, Image)
        STOP_REQUESTED.clear()
        RUN.update(active=True, message='Préparation du lot…', mode='images', gallery='', plan='', comparisons={},
                   stats=image_stats(state, catalogue_themes, catalogue_jobs))
        Thread(target=generation_worker,
               args=(state, theme, discipline, jobs, limit, account, token, reference, Image,
                     local_generator, comparison, engine, catalogue_jobs, catalogue_themes, refresh),
               daemon=True).start()
    return {'started': True}



# Comparateur École Pastorale : six grades distincts pour un prompt identique.
def pastoral_qualities_list(body):
    return qualites.listing(body)


def pastoral_qualities_plan(body):
    return qualites.plan(body)


def pastoral_qualities_record(body):
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Attends la fin du lot en cours.')
        with gen.exclusive_run(BUDGET / 'generation.lock'):
            return qualites.record(body)


def pastoral_publication_plan(body):
    return pastorale_publier.plan(body)


def pastoral_publication_apply(body):
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Attends la fin du lot de génération avant de publier.')
        with gen.exclusive_run(BUDGET / 'generation.lock'):
            return pastorale_publier.publish(body)


def pastoral_qualities_worker(state, missing, token):
    """La génération est séquentielle. 3 échecs consécutifs arrêtent le lot."""
    completed = 0
    failed = []
    consecutive = 0
    stopped = False
    try:
        from PIL import Image
        with gen.exclusive_run(BUDGET / 'generation.lock'), closing(gen.open_ledger(BUDGET / 'budget.sqlite3')) as db:
            for i, (grade, job) in enumerate(missing, 1):
                if STOP_REQUESTED.is_set():
                    stopped = True
                    break
                # Pas de plafond cumulatif : toutes les tentatives restent historisées.
                model = qualites.GRADES[grade]['model']
                RUN['message'] = f'Comparaison pastorale {i}/{len(missing)} · {job.key} · {grade}'
                try:
                    if grade == 'g6':
                        # La scène animée utilise le grade 3 comme image de départ.
                        source = qualites.image_path(state, 'g3', job)
                        if source is None:
                            raise ValueError('Grade 3 absent. Génère d’abord l’image fixe Pro.')
                        # Historiser aussi la tentative de génération vidéo.
                        with db:
                            attempt = db.execute(
                                'INSERT INTO attempts (job, prompt_sha, status) VALUES (?, ?, ?)',
                                (job.key + ':g4-video', hashlib.sha256(job.prompt.encode('utf-8')).hexdigest(),
                                 'reserve')).lastrowid
                        pastorale_video.generate(state, job, source, token,
                            progress=lambda msg: RUN.update(message=f'g4 · {msg}'))
                        with db:
                            db.execute("UPDATE attempts SET status = 'sauve' WHERE id = ?", (attempt,))
                    else:
                        gen.generate(
                            db, qualites.grade_output_state(state, grade, job), [job], '', token, None, Image,
                            progress=lambda msg: RUN.update(message=f'{grade} · {msg}'),
                            remote_generator=lambda prompt, ref, chosen=model: (
                                modeles_design_pastorale.generate(chosen, token, prompt)
                                if chosen in ('recraft-v4.1', 'nano-banana-pro')
                                else fournisseurs.generate_cloud(chosen, '', token, prompt, ref)),
                            stop_requested=STOP_REQUESTED.is_set,
                        )
                    completed += 1
                    consecutive = 0
                except Exception as error:
                    consecutive += 1
                    detail = f'{grade} · {job.key}: {type(error).__name__}: {str(error)[:160]}'
                    failed.append(detail)
                    RUN['message'] = f'Échec {len(failed)} · {detail}'
                    if consecutive >= 3:
                        stopped = True
                        break
    except Exception as error:
        failed.append(f'Erreur du lot: {type(error).__name__}: {str(error)[:180]}')
        stopped = True
    finally:
        summary = (f'Comparaison terminée : {completed} résultat(s) enregistré(s), '
                   f'{len(failed)} échec(s).' +
                   (' Arrêt après 3 erreurs consécutives ou interruption.' if stopped else '') +
                   (' Détails : ' + ' | '.join(failed[:4]) if failed else ''))
        with RUN_LOCK:
            RUN.update(active=False, message=summary, mode='pastorale-qualites',
                       qualites={'done': completed, 'failed': len(failed), 'stopped': stopped})


def pastoral_qualities_start(body):
    state, _, _, missing = qualites.jobs_to_generate(body)
    token = body.get('token', '')
    if not isinstance(token, str) or not token.strip() or len(token) > 512 or '\n' in token or '\r' in token:
        raise ValueError('Jeton Replicate invalide.')
    if not missing:
        return {'started': False, 'message': 'Tous les essais demandés sont déjà présents.'}
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Un lot est déjà en cours.')
        STOP_REQUESTED.clear()
        RUN.update(active=True, message='Démarrage des grades sélectionnés…', mode='pastorale-qualites',
                   gallery='', plan='', comparisons={}, qualites=None)
        Thread(target=pastoral_qualities_worker, args=(state, missing, token.strip()), daemon=True).start()
    return {'started': True, 'images': len(missing),
            'estimated_usd': round(sum(qualites.GRADES[g]['unit_usd'] for g, _ in missing), 5)}



def _avatar_mode(body):
    mode = body.get('mode','libre')
    if mode not in ('libre','maitres'):
        raise ValueError('Mode de personnages inconnu.')
    return mode


def _free_asset(body):
    _, _, cat = avatars.read_catalogue(body.get('root',''), BASE)
    asset = next((a for a in libres.assets(BASE,cat) if a['id']==body.get('id')), None)
    if not asset: raise ValueError('Illustration libre inconnue.')
    return asset


def avatars_inventory(body):
    if _avatar_mode(body) == 'libre':
        _, _, cat = avatars.read_catalogue(body.get('root',''),BASE)
        return libres.inventory(BASE,cat)
    return avatars.inventory(body.get('root', ''), BASE)


def avatars_reroll(body):
    if _avatar_mode(body)!='libre': raise ValueError('Répartition disponible seulement en mode libre.')
    with RUN_LOCK:
        if RUN['active']: raise ValueError('Un lot est en cours.')
        _,_,cat=avatars.read_catalogue(body.get('root',''), BASE)
        return libres.reroll(BASE,cat)


def avatars_preview_prompt(body):
    with RUN_LOCK:
        if _avatar_mode(body)=='libre':
            a=_free_asset(body)
            return {'id':a['id'],'prompt':libres.prompt(BASE,a,body.get('style','')),
                    'version':libres.VERSION,'references':[],'master_required':False}
        return avatars.preview_prompt(body.get('root', ''), BASE,
                                      body.get('id'), body.get('style', ''))


def avatars_editable_prompt(body):
    with RUN_LOCK:
        if _avatar_mode(body)=='libre':
            a=_free_asset(body)
            return libres.editor_data(BASE,a,body.get('style',''))
        return avatars.editable_prompt(body.get('root', ''), BASE,
                                       body.get('id'), body.get('style', ''))


def avatars_save_prompt(body):
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Termine le lot avant de modifier un prompt.')
        with gen.exclusive_run(BUDGET / 'generation.lock'):
            if _avatar_mode(body)=='libre':
                return prompts_editables.edit(BASE,_free_asset(body), body.get('scope'),
                                              body.get('text'), body.get('reset') is True)
            return avatars.save_prompt_edit(body.get('root', ''), BASE,
                                            body.get('id'), body.get('scope'),
                                            body.get('text'), body.get('reset') is True)


def avatars_master(body):
    if _avatar_mode(body)=='libre':
        raise ValueError('Aucun portrait maître requis en mode libre.')
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Termine le lot avant d’approuver un portrait maître.')
        with gen.exclusive_run(BUDGET / 'generation.lock'):
            return avatars.approve_master(body.get('root', ''), BASE, body.get('id'))


def avatars_reference(body):
    if _avatar_mode(body)=='libre':
        raise ValueError('Aucune image de référence en mode libre.')
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Termine le lot avant de modifier ses références.')
        return avatars.save_reference(body.get('root', ''), BASE,
                                      body.get('target'), body.get('image'))


def avatars_worker(root, jobs, cat, style, token, engine, background='local', recut=False):
    message = 'Lot terminé. Vérifie les PNG candidats avant publication.'
    done = 0
    errors = []
    current_job = ''

    def report(stage):
        with RUN_LOCK:
            RUN['message'] = f'{done + 1}/{len(jobs)} · {current_job} · {stage}'
            RUN['avatars_stage'] = stage

    try:
        with gen.exclusive_run(BUDGET / 'generation.lock'):
            for job in jobs:
                if STOP_REQUESTED.is_set():
                    message = f'Lot arrêté à la demande. {done}/{len(jobs)} image(s) terminée(s).'
                    break
                current_job = job['id']
                report('Démarrage')
                try:
                    if recut:
                        avatars.redetourer(BASE, job, token, background)
                    elif job.get('libre'):
                        libres.generate_one(BASE,job,style,token,engine,background,progress=report)
                    else:
                        avatars.generate_one(BASE, job, cat, style, token, engine, background, progress=report)
                    done += 1
                    with RUN_LOCK:
                        RUN['message'] = f'{done}/{len(jobs)} · {current_job} · PNG candidat enregistré.'
                except Exception as error:
                    # Détail visible (sans jeton) et surtout arrêt du lot pour éviter
                    # 304 générations payantes si un téléchargement échoue.
                    detail = type(error).__name__ + ' : ' + str(error)
                    detail = (detail.replace(token, '[jeton masqué]') if token else detail)[:360]
                    errors.append(current_job + ' : ' + detail)
                    message = (f'ARRÊT SÉCURISÉ après une erreur sur {current_job}. '
                               f'{done}/{len(jobs)} image(s) terminée(s). '
                               'Aucun autre appel payant lancé. ' + detail)
                    break
    except Exception as error:
        detail = type(error).__name__ + ' : ' + str(error)
        detail = (detail.replace(token, '[jeton masqué]') if token else detail)[:360]
        errors.append((current_job or 'lot') + ' : ' + detail)
        message = 'ARRÊT SÉCURISÉ : ' + detail
    finally:
        with RUN_LOCK:
            RUN.update(active=False, message=message, mode='personnages',
                       avatars_done=done, avatars_count=len(jobs),
                       avatars_failed=len(errors), avatars_errors=errors[:5],
                       avatars_stage='terminé')


def avatars_start(body):
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Un autre lot est déjà en cours.')
        _, _, cat = avatars.read_catalogue(body.get('root', ''), BASE)
        selected = body.get('ids')
        if not isinstance(selected, list) or not selected or len(selected) > 1000:
            raise ValueError('Choisis entre 1 et 1000 ressources pour ce lot.')
        if len(set(selected)) != len(selected):
            raise ValueError('Sélection dupliquée.')
        mode = _avatar_mode(body)
        assets = {a['id']: a for a in (libres.assets(BASE, cat) if mode=='libre' else cat['assets'])}
        if any(not isinstance(key, str) or key not in assets for key in selected):
            raise ValueError('Sélection de personnages inconnus.')
        engine = body.get('engine', 'auto-4b')
        if engine not in avatars.AVATAR_ENGINES:
            raise ValueError('Choisis un moteur Replicate FLUX.2.')
        token = body.get('token')
        if not isinstance(token, str) or not 8 <= len(token) <= 512 or any(c in token for c in '\n\r'):
            raise ValueError('Jeton API Replicate invalide.')
        style = body.get('style', '')
        if not isinstance(style, str) or len(style) > 2500:
            raise ValueError('Direction artistique invalide.')
        overwrite = body.get('overwrite') is True
        jobs = [assets[key] for key in selected if overwrite or not avatars.candidate_path(BASE, key).is_file()]
        if not jobs:
            raise ValueError('Tous les personnages sélectionnés ont déjà un candidat. Coche « Régénérer » pour les refaire.')
        if mode=='maitres' and cat['format'] in ('ekole.personnages/2','ekole.personnages/3','ekole.personnages/4'):
            prerequis = [avatars.precondition_error(BASE, a, cat) for a in jobs]
            erreurs = [message for message in prerequis if message]
            if erreurs:
                raise ValueError(f'{len(erreurs)} image(s) bloquée(s). {erreurs[0]}. '
                                 'Produis d’abord les 76 maîtres, puis les neutres dérivés, puis les poses.')
        background = body.get('background', 'local')
        avatars.ensure_background_method(background)  # Préparer le moteur AVANT tout coût Replicate.
        STOP_REQUESTED.clear()
        RUN.update(active=True, message='Préparation des personnages…', mode='personnages',
                   stats=None, gallery='', plan='', avatars_done=0, avatars_errors=[],
                   avatars_count=len(jobs), avatars_failed=0, avatars_stage='préparation')
        Thread(target=avatars_worker, args=(body.get('root', ''), jobs, cat, style, token, engine, background), daemon=True).start()
    return {'started': True, 'count': len(jobs)}



def avatars_recut(body):
    """Relance le détourage depuis les WebP déjà sauvegardés, sans générer de nouveau portrait."""
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Un autre lot est déjà en cours.')
        _, _, cat = avatars.read_catalogue(body.get('root', ''), BASE)
        selected = body.get('ids')
        if (not isinstance(selected, list) or not selected or len(selected) > 1000 or
                len(set(selected)) != len(selected)):
            raise ValueError('Sélection de redétourage invalide.')
        assets = {a['id']: a for a in (libres.assets(BASE,cat) if _avatar_mode(body)=='libre' else cat['assets'])}
        if any(not isinstance(key, str) or key not in assets for key in selected):
            raise ValueError('Sélection de personnages inconnus.')
        jobs = [assets[key] for key in selected]
        for job in jobs:
            f = avatars.raw_path_for(BASE, job['id'])
            if not f.is_file() or f.is_symlink():
                raise ValueError('Image brute absente : ' + job['id'])
        background = body.get('background', 'local')
        token = body.get('token', '')
        if background == 'bria' and (not isinstance(token, str) or not 8 <= len(token) <= 512):
            raise ValueError('Jeton API Replicate requis pour Bria payant.')
        if not isinstance(token, str):
            raise ValueError('Jeton invalide.')
        avatars.ensure_background_method(background)
        STOP_REQUESTED.clear()
        RUN.update(active=True, message='Redétourage des images brutes…', mode='personnages',
                   stats=None, gallery='', plan='', avatars_done=0, avatars_errors=[])
        Thread(target=avatars_worker, args=(body.get('root', ''), jobs, cat, '', token,
                                            'auto-4b', background, True), daemon=True).start()
    return {'started': True, 'count': len(jobs), 'generation_cost': 0}


def avatars_publish(body):
    with RUN_LOCK:
        if RUN['active']:
            raise ValueError('Termine le lot avant de publier des personnages.')
        with gen.exclusive_run(BUDGET / 'generation.lock'):
            if _avatar_mode(body)=='libre':
                pack_root,cat_path,cat=avatars.read_catalogue(body.get('root',''),BASE)
                return libres.publish(pack_root,cat_path,cat,BASE,body.get('ids'))
            return avatars.publish(body.get('root', ''), BASE, body.get('ids'))


def stop_generation(_body):
    with RUN_LOCK:
        if RUN['active']:
            STOP_REQUESTED.set()
        return {'stopping': RUN['active']}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def send(self, status, mime, data):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; img-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)


    def send_video(self, path):
        """Flux MP4 local, avec requêtes Range pour les navigateurs."""
        import shutil
        size = path.stat().st_size
        if size <= 0 or size > pastorale_video.MAX_VIDEO_BYTES:
            return self.json(404, {'error': 'Vidéo absente ou trop grande.'})
        byte_range = self.headers.get('Range', '')
        start, end = 0, size - 1
        partial = False
        if byte_range:
            match = re.fullmatch(r'bytes=(\d+)-(\d*)', byte_range)
            if match is None:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.end_headers()
                return
            start = int(match[1])
            end = min(int(match[2]), size - 1) if match[2] else size - 1
            if start > end or start >= size:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.end_headers()
                return
            partial = True
        self.send_response(206 if partial else 200)
        self.send_header('Content-Type', 'video/mp4')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('Cache-Control', 'private, no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if partial:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        with path.open('rb') as fd:
            fd.seek(start)
            remaining = end - start + 1
            while remaining:
                chunk = fd.read(min(64 * 1024, remaining))
                if not chunk: break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def json(self, status, obj):
        self.send(status, 'application/json; charset=utf-8', json.dumps(obj, ensure_ascii=False).encode())

    def local(self):
        return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'

    def do_GET(self):
        if not self.local():
            return self.json(403, {'error': 'Accès local uniquement.'})
        route = urlsplit(self.path).path
        if route == '/api/visite-studio/status':
            if not VISITE_BRIDGE.authorized(self.headers, self.client_address[0], self.server.server_port):
                return self.json(403, {'error':'Pont Visite Studio non autorisé.'})
            return self.json(200, VISITE_BRIDGE.status(ENGINES))
        if route == '/':
            text = (WEB / 'index.html').read_text(encoding='utf-8').replace('SESSION_TOKEN', SESSION)
            return self.send(200, 'text/html; charset=utf-8', text.encode())
        if route == '/api/profils':
            return self.json(200, {key: {'name': config['nom'], 'adapter': config['adapter']}
                                   for key, config in catalogues.profiles().items()})
        if route == '/api/moteurs':
            return self.json(200, moteurs_images.public_catalogue(ENGINES))
        if route == '/api/etat':
            with RUN_LOCK:
                status = deepcopy(RUN)
                status['stopping'] = status['active'] and STOP_REQUESTED.is_set()
            return self.json(200, status)
        model = re.fullmatch(r'/api/personnages/modele/(role-[a-z][a-z0-9-]{0,74})', route)
        if model:
            # Les références approuvées sont des JPEG distincts des candidats PNG.
            # La route n'accepte que les identifiants de portrait maître.
            path = avatars.reference_path(BASE, model[1])
            if not path.is_file() or path.is_symlink():
                return self.json(404, {'error': 'Portrait maître approuvé absent.'})
            return self.send(200, 'image/jpeg', path.read_bytes())
        character = re.fullmatch(r'/api/personnages/apercu/([a-z][a-z0-9-]{0,79})', route)
        if character:
            path = avatars.candidate_path(BASE, character[1])
            if not path.is_file():
                return self.json(404, {'error': 'Aperçu absent.'})
            return self.send(200, 'image/png', path.read_bytes())
        if route in ('/app.js', '/style.css', '/personnages.js', '/choix_projet.js'):
            path = WEB / route[1:]
        elif route.startswith('/f/'):
            path = (DATA / unquote(route[3:])).resolve()
            if not path.is_relative_to(DATA.resolve()):
                return self.json(404, {'error': 'Fichier absent.'})
            parts = path.relative_to(DATA.resolve()).parts
            production = len(parts) >= 4 and parts[1] == 'lots'
            comparison = (len(parts) >= 6 and parts[1] == 'comparaisons'
                          and parts[2] in ENGINES and parts[3] == 'lots')
            quality = (len(parts) >= 8 and parts[1] == 'qualites'
                       and parts[2] in qualites.GRADES and parts[3] == 'versions'
                       and re.fullmatch(r'[0-9a-f]{16}', parts[4]) is not None
                       and (parts[5] == 'lots' or (len(parts) >= 9 and
                          parts[5] in ('recraft-v4-1', 'nano-banana-pro', 'minimax-h3-2k-8s')
                          and parts[6] == 'lots')))
            collection = (len(parts) >= 6 and parts[1] == 'collections'
                          and parts[2] in ENGINES and parts[3] == 'lots')
            if path.suffix.lower() not in ('.webp', '.csv', '.html', '.mp4') or not (production or comparison or collection or quality):
                return self.json(404, {'error': 'Fichier absent.'})
        else:
            return self.json(404, {'error': 'Page absente.'})
        if not path.is_file():
            return self.json(404, {'error': 'Fichier absent.'})
        if path.suffix.lower() == '.mp4':
            if not quality or parts[2] != 'g4':
                return self.json(404, {'error': 'Vidéo hors du dossier autorisé.'})
            return self.send_video(path)
        mime = mimetypes.guess_type(path)[0] or 'application/octet-stream'
        self.send(200, mime + ('; charset=utf-8' if path.suffix in ('.html', '.js', '.css', '.csv') else ''),
                  path.read_bytes())

    def do_POST(self):
        if self.path == '/api/visite-studio/generer':
            if not self.local() or not VISITE_BRIDGE.authorized(self.headers, self.client_address[0], self.server.server_port):
                return self.json(403, {'error':'Pont Visite Studio non autorisé.'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0 < size <= 16_000:
                    raise ValueError('Requête Visite Studio trop volumineuse.')
                body=json.loads(self.rfile.read(size))
                result=VISITE_BRIDGE.start(body,engines=ENGINES,
                    generator=lambda e: ComfyGenerator(moteurs_images.load_workflow(e),require_lora=e.get('require_lora',True)),
                    generation=gen,suppliers=fournisseurs,lock_file=BUDGET/'generation.lock',
                    run_lock=RUN_LOCK,active_check=lambda: RUN['active'])
                return self.json(200,result)
            except (ValueError, OSError, TypeError, KeyError) as ex:
                return self.json(400, {'error':str(ex)})
        if (not self.local()
                or self.headers.get('Origin') != f'http://127.0.0.1:{self.server.server_port}'
                or not secrets.compare_digest(self.headers.get('X-Atelier-Session', ''), SESSION)):
            return self.json(403, {'error': 'Ouvre l’interface depuis le lanceur local.'})
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 16 * 1024 * 1024:
                raise ValueError('Taille de requête invalide.')
            body = json.loads(self.rfile.read(size))
            operations = {'/api/charger': info, '/api/reference': save_reference,
                          '/api/plan': plan, '/api/generer': start,
                          '/api/revision': review_images,
                          '/api/revision-express-corbeille': revision_express_trash, '/api/arreter': stop_generation,
                          '/api/statistiques': catalogue_stats,
                          '/api/pastorale/qualites': pastoral_qualities_list,
                          '/api/pastorale/qualites/plan': pastoral_qualities_plan,
                          '/api/pastorale/qualites/generer': pastoral_qualities_start,
                          '/api/pastorale/qualites/noter': pastoral_qualities_record,
                          '/api/pastorale/publication/plan': pastoral_publication_plan,
                          '/api/pastorale/publication/publier': pastoral_publication_apply,
                          '/api/personnages/charger': avatars_inventory,
                          '/api/personnages/reference': avatars_reference,
                          '/api/personnages/maitre': avatars_master,
                          '/api/personnages/prompt': avatars_preview_prompt,
                          '/api/personnages/prompt-editeur': avatars_editable_prompt,
                          '/api/personnages/prompt-enregistrer': avatars_save_prompt,
                          '/api/personnages/generer': avatars_start,
                          '/api/personnages/redetourer': avatars_recut,
                          '/api/personnages/publier': avatars_publish,
                          '/api/personnages/redistribuer': avatars_reroll}
            operation = operations.get(self.path)
            if not operation:
                return self.json(404, {'error': 'Action inconnue.'})
            self.json(200, operation(body))
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.json(400, {'error': str(error)})


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        url = f'http://127.0.0.1:{server.server_port}/'
        VISITE_BRIDGE.publish(server.server_port)
        print('Atelier Images ·', url, flush=True)
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            VISITE_BRIDGE.unpublish()
