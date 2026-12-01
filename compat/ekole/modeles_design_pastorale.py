"""Modèles de design supplémentaires pour les vignettes École Pastorale.

Recraft V4.1 et Nano Banana Pro, sans upscale coûteux et sans référence visuelle.
Sorties téléchargées sous 16 Mo depuis des hôtes validés par fournisseurs.py.
"""
from __future__ import annotations

import re
from time import monotonic, sleep

import fournisseurs

MODELS = {
    'recraft-v4.1': 'recraft-ai/recraft-v4.1',
    'nano-banana-pro': 'google/nano-banana-pro',
}


def input_for(model: str, prompt: str) -> dict:
    if model not in MODELS:
        raise ValueError('Modèle de design inconnu.')
    if not isinstance(prompt, str) or not 1 <= len(prompt) <= 9500:
        raise ValueError('Prompt pastoral absent ou trop long.')
    if model == 'recraft-v4.1':
        return {
            'prompt': prompt + '\nCreative direction: memorable editorial illustration, distinctive shapes, '
                      'clear silhouette at 96px, harmonious color hierarchy, dynamic but uncluttered '
                      'composition. One single scene, no panels, no added text.',
            'aspect_ratio': '4:3',
        }
    return {
        'prompt': prompt + '\nVisual design priorities: expressive storytelling, intentional character '
                  'placement, beautiful art direction, simple background, instantly readable as a '
                  'small educational thumbnail. Keep one scene; no captions, letters or collage.',
        'aspect_ratio': '4:3',
        'resolution': '1K',  # Le coût vient du design, pas d'une sortie 4K.
        'output_format': 'jpg',
    }


def generate(model: str, token: str, prompt: str, *, progress=None, pause=sleep) -> bytes:
    if not isinstance(token, str) or not token.strip() or '\n' in token or len(token) > 512:
        raise ValueError('Jeton Replicate invalide.')
    inputs = input_for(model, prompt)
    endpoint = f'https://api.replicate.com/v1/models/{MODELS[model]}/predictions'
    response = fournisseurs.request(endpoint, token, provider='replicate', payload={'input': inputs})
    ident = response.get('id') if isinstance(response, dict) else None
    if not isinstance(ident, str) or not re.fullmatch(r'[a-z0-9]{12,50}', ident):
        raise ValueError('Replicate : identifiant de prédiction absent.')
    if progress:
        progress(f'{MODELS[model]} : prédiction {ident} créée.')
    deadline = monotonic() + 1200
    while monotonic() < deadline:
        if not isinstance(response, dict):
            raise ValueError('Replicate : réponse inattendue.')
        state = response.get('status')
        if state in ('failed', 'canceled', 'aborted'):
            raise ValueError(f'Replicate {ident} : {state} · {str(response.get("error") or "erreur")[:150]}')
        output = response.get('output')
        if output:
            url = output[0] if isinstance(output, list) and output else output
            if not isinstance(url, str):
                raise ValueError('Replicate : sortie image invalide.')
            for attempt in range(3):
                try:
                    if progress:
                        progress(f'{ident} : téléchargement de l’image, tentative {attempt+1}/3.')
                    return fournisseurs.download(url, 'replicate')
                except ValueError:
                    if attempt == 2:
                        raise ValueError(f'Replicate {ident} : image générée, téléchargement impossible.') from None
                    pause(attempt+1)
        if state == 'succeeded':
            raise ValueError(f'Replicate {ident} : réussite sans adresse d’image.')
        pause(2)
        response = fournisseurs.request(
            f'https://api.replicate.com/v1/predictions/{ident}', token, provider='replicate')
    raise ValueError(f'Replicate {ident} : délai dépassé sans sortie; vérifie la prédiction avant de relancer.')
