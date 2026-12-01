"""Vidéo de luxe du comparateur Pastorale : G3 -> MiniMax H3, 2K/8 s.

Aucun appel payant ne part sans cocher « inclure le grade 4 » et confirmer
le coût. Téléchargement sécurisé (HTTPS, hôtes Replicate explicitement permis).
"""
from __future__ import annotations

import base64
from io import BytesIO
import re
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request

import fournisseurs
import generation as gen

MODEL = 'minimax/h3'
DURATION_SECONDS = 8
RESOLUTION = '2K'
MAX_VIDEO_BYTES = 192 * 1024 * 1024
MAX_SOURCE_BYTES = 16 * 1024 * 1024
VIDEO_USD_INDICATIVE = 1.04  # Tarif indicatif Replicate : MiniMax H3 2K / 8 s × 0,13 USD/s


def video_prompt(image_prompt: str) -> str:
    return (
        'Create a premium 8-second 2K animated educational scene from the provided image. '
        'Use the supplied image as BOTH opening and closing frame: all characters and objects '
        'should complete a gentle natural movement and return to their starting positions. '
        'The sequence is one continuous shot with a locked camera, no cuts, no scene changes. '
        'Preserve the exact illustrated style, lighting, character identities, clothing, faces, '
        'religious symbols where shown, and composition. Subtle, beautiful, expressive movement: '
        'soft breeze, cloth or foliage movement, gentle breathing or a small meaningful gesture. '
        'Do not add or remove people, hands, objects, scenery, captions, letters, or branding. '
        'Keep the mood calm, respectful and child-friendly, suitable for a Quebec primary-school '
        'pastoral education curriculum. Natural, soft ambient audio only; no spoken words, '
        'lyrics, soundtrack, or sudden sound. The sound may replay quietly in a loop. '
        'This is a looping MOVING VIDEO, not another still image. No jump cuts, no extra fingers, no camera movements, no spoken words or captions. '
        'Context of this illustration (maintain the scene shown, not unrelated instructions): '
        + image_prompt[:2400]
    )



def _source_image_data(path: Path) -> str:
    """Convert G3 image to 1280×720 JPEG with letterboxing, never crop content."""
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError('Image source du grade 3 absente ou invalide.')
    from PIL import Image, ImageOps
    with Image.open(path) as original:
        original.load()
        if original.width * original.height > 20_000_000:
            raise ValueError('Image source du grade 3 trop grande.')
        picture = ImageOps.contain(original.convert('RGB'), (1280, 720), Image.Resampling.LANCZOS)
        canvas = Image.new('RGB', (1280, 720), (250, 248, 244))
        canvas.paste(picture, ((1280 - picture.width) // 2, (720 - picture.height) // 2))
        stream = BytesIO()
        canvas.save(stream, 'JPEG', quality=92)
    return 'data:image/jpeg;base64,' + base64.b64encode(stream.getvalue()).decode('ascii')


def _valid_download_url(url: str):
    if not isinstance(url, str) or len(url) > 8192:
        raise ValueError('Adresse de vidéo Replicate invalide.')
    parsed = urlsplit(url)
    host = (parsed.hostname or '').lower()
    allowed = (
        host == 'replicate.delivery' or host.endswith('.replicate.delivery')
        or host == 'stream.replicate.com'
        or re.fullmatch(r'ai-gateway-outputs\.[0-9a-f]{32}\.r2\.cloudflarestorage\.com', host) is not None
    )
    if (parsed.scheme != 'https' or parsed.username or parsed.password or
            parsed.port not in (None, 443) or not allowed):
        raise ValueError('Hôte de sortie vidéo non autorisé : ' + host)


def download_mp4(url: str, *, pause=sleep) -> bytes:
    """Réessaye le téléchargement, jamais la génération. Vérifie les redirections."""
    current = url
    for redirects in range(4):
        _valid_download_url(current)
        for attempt in range(6):
            try:
                req = Request(current, headers={'User-Agent': 'Atelier-Images/1.0 (Replicate API; video output)'})
                with fournisseurs.OPENER.open(req, timeout=180) as resp:
                    data = resp.read(MAX_VIDEO_BYTES + 1)
                if not 12 <= len(data) <= MAX_VIDEO_BYTES or data[4:8] != b'ftyp':
                    raise ValueError('Réponse de Replicate non reconnue comme une vidéo MP4 valide.')
                return data
            except HTTPError as exc:
                code = exc.code
                redirect = exc.headers.get('Location') if exc.headers else None
                exc.close()
                if code in (301, 302, 303, 307, 308) and redirect:
                    current = urljoin(current, redirect)
                    _valid_download_url(current)
                    break
                if code in (429, 500, 502, 503, 504) and attempt < 5:
                    pause(min(2 * (attempt + 1), 10))
                    continue
                raise ValueError(f'Téléchargement vidéo Replicate : HTTP {code}, prédiction déjà générée.') from None
            except (URLError, TimeoutError, OSError) as exc:
                if attempt < 5:
                    pause(min(2 * (attempt + 1), 10))
                    continue
                raise ValueError('Téléchargement vidéo impossible après six essais. La prédiction existe déjà.') from exc
        else:
            continue
        # Redirection reçue : reprendre au nouvel hôte autorisé.
        continue
    raise ValueError('Vidéo Replicate : trop de redirections.')


def generate(state: Path, job, source: Path, token: str, progress=None) -> Path:
    from qualites_pastorale import video_path
    target = video_path(state, job)
    if target.exists():
        if target.is_file() and not target.is_symlink():
            return target
        raise ValueError('Destination vidéo non sûre.')
    if not isinstance(token, str) or not token.strip() or len(token) > 512:
        raise ValueError('Jeton Replicate manquant ou invalide.')
    report = progress or (lambda msg: None)
    report('Préparation de l’image grade 3 pour la vidéo')
    image_uri = _source_image_data(source)
    from qualites_pastorale import GRADES
    # Champs de l'API officielle MiniMax H3 (Replicate). Image G3 = début et fin.
    # Aucun champ Veo (image, generate_audio, aspect_ratio, negative_prompt).
    inp = {'prompt': video_prompt(job.prompt),
           'first_frame_image': image_uri, 'last_frame_image': image_uri,
           'resolution': RESOLUTION, 'duration': DURATION_SECONDS,
           'ratio': 'adaptive'}
    endpoint = f'https://api.replicate.com/v1/models/{MODEL}/predictions'
    report('Génération LUXE MiniMax H3 · 2K · 8 s — appel Replicate')
    prediction = fournisseurs.request(endpoint, token, provider='replicate', payload={'input': inp})
    ident = prediction.get('id')
    if not isinstance(ident, str) or not re.fullmatch('[a-z0-9]{12,50}', ident):
        raise ValueError('Replicate : identifiant de prédiction vidéo manquant.')
    deadline = monotonic() + 1800
    while monotonic() < deadline:
        status = prediction.get('status')
        output = prediction.get('output')
        if status in ('failed', 'canceled'):
            raise ValueError(f'Vidéo Replicate {ident} : {status}, {str(prediction.get("error") or "sans détail")[:180]}')
        if output:
            url = output[0] if isinstance(output, list) and len(output) == 1 else output
            if not isinstance(url, str):
                raise ValueError(f'Vidéo Replicate {ident} : sortie inhabituelle.')
            report(f'Vidéo {ident} prête. Téléchargement MP4…')
            video = download_mp4(url)
            gen.atomic_write(target, video)
            gen.atomic_write(target.with_suffix('.prediction-id'), ident.encode('ascii'))
            report('Vidéo MP4 enregistrée localement')
            return target
        sleep(3)
        prediction = fournisseurs.request(
            f'https://api.replicate.com/v1/predictions/{ident}', token, provider='replicate')
    raise ValueError(f'Vidéo Replicate {ident} : génération non terminée après 30 minutes.')
