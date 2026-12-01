"""Fournisseurs FLUX. Prix INDICATIFS en USD à ~1 MP, sans références.

Aucune clé API n'est persistée. Chaque téléchargement est limité à un hôte reconnu.
"""
import json
import re
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler

from generation import NoRedirect, cloudflare_image

PRICES = {
    # Hypothèses ~1 MP, génération texte seule. Estimation sans forfait/taxes.
    'cloudflare': (0.001148, 'Cloudflare : 4 tuiles de 512 px × 0,000287 $ (1024×768).'),
    'cf-klein-9b': (0.015, 'Cloudflare : 0,015 $ / premier mégapixel.'),
    'replicate-klein-4b': (0.001, 'Replicate : 0,001 $ / MP de sortie, sans référence.'),
    'replicate-klein-9b': (0.015, 'Replicate : 0,015 $ / MP de sortie, sans référence.'),
    'replicate-pro': (0.03, 'Replicate : 0,015 $ par appel + 0,015 $ / MP de sortie.'),
    'bfl-flux3-klein': (0.009, 'API BFL officielle : 0,009 $ par image au palier 1K.'),
}

REPLICATE_INPUTS = {
    'replicate-klein-4b': ('flux-2-klein-4b', {'output_megapixels': '1'}),
    'replicate-klein-9b': ('flux-2-klein-9b', {'output_megapixels': '1'}),
    'replicate-pro': ('flux-2-pro', {'resolution': '1 MP'}),
}
MAX_BYTES = 16 * 1024 * 1024
OPENER = build_opener(ProxyHandler({}), NoRedirect())


def describe_http_error(error, provider, token):
    """Expose la raison fournie par l'API sans montrer les secrets ou la réponse brute."""
    code = error.code
    try:
        raw = error.read(8192).decode('utf-8', errors='replace')
    except (OSError, UnicodeError):
        raw = ''
    detail = ''
    if raw:
        try:
            message = json.loads(raw)
        except (ValueError, TypeError):
            message = None
        if isinstance(message, dict):
            # Les fournisseurs renvoient selon les cas detail, error ou message.
            parts = []
            for key in ('title', 'detail', 'error', 'message'):
                value = message.get(key)
                if isinstance(value, dict):
                    value = value.get('message') or value.get('detail')
                if isinstance(value, str) and value.strip() and value.strip() not in parts:
                    parts.append(value.strip())
            detail = ' — '.join(parts)
    detail = ' '.join(detail.split())[:320]
    if token:
        detail = detail.replace(token, '[jeton masqué]')
    # Protection contre des jetons accidentellement inclus dans les messages serveur.
    detail = re.sub(r'r8_[A-Za-z0-9_\-]{8,}', '[jeton masqué]', detail)
    guidance = {
        400: 'Requête rejetée par le fournisseur.',
        401: 'Authentification refusée : vérifie le jeton API.',
        402: 'Facturation ou crédit insuffisant.',
        403: 'Accès refusé : vérifier le détail du fournisseur.',
        404: 'Modèle ou point de terminaison introuvable.',
        422: 'Paramètres de génération non acceptés par le modèle.',
        429: 'Limite de débit ou quota atteint. Réessaie plus tard.',
        500: 'Erreur interne du fournisseur. Le jeton n’est pas nécessairement en cause.',
        502: 'Erreur de passerelle chez le fournisseur.',
        503: 'Service du fournisseur temporairement indisponible.',
        504: 'Délai de réponse du fournisseur dépassé.',
    }.get(code, 'Erreur renvoyée par le fournisseur.')
    if code == 403 and ('1010' in raw or 'browser signature' in raw.lower()):
        guidance = 'Blocage de sécurité 1010 lié à la signature du client, pas nécessairement au compte.'
    request_id = error.headers.get('x-request-id', '') if error.headers else ''
    request_id = request_id.strip()
    if not re.fullmatch(r'[A-Za-z0-9._:-]{1,120}', request_id):
        request_id = ''
    suffix = (' Détail API : ' + detail + '.') if detail else ''
    if request_id:
        suffix += ' Référence requête : ' + request_id + '.'
    return f'{provider} : HTTP {code}. {guidance}{suffix}'


def request(url, token, *, provider, payload=None, timeout=120, max_bytes=MAX_BYTES):
    body = None if payload is None else json.dumps(payload).encode('utf-8')
    headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json'} if provider == 'replicate' else {'x-key': token}
    if provider == 'replicate':
        headers['User-Agent'] = 'Atelier-Images/1.0 (Replicate API; local educational tool)'
    if body is not None:
        headers['Content-Type'] = 'application/json'
    if provider == 'replicate' and body is not None:
        headers['Prefer'] = 'wait=60'
    try:
        with OPENER.open(Request(url, data=body, headers=headers), timeout=timeout) as r:
            data = r.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError('Réponse du fournisseur trop volumineuse.')
        return json.loads(data)
    except HTTPError as e:
        try:
            message = describe_http_error(e, provider, token)
        finally:
            e.close()
        raise ValueError(message) from None
    except (URLError, TimeoutError) as e:
        raise ValueError(f'{provider} est inaccessible : {e.reason if isinstance(e, URLError) else "délai dépassé"}.') from e


def download(url, provider):
    """Télécharge une image validée; suit au maximum 3 redirections autorisées.

    La validation est répétée à CHAQUE redirection pour empêcher un lien de sortie
    de pointer vers une machine locale ou un hôte externe non approuvé.
    """
    from urllib.parse import urljoin

    def valid_destination(address):
        parsed = urlsplit(address)
        host = (parsed.hostname or '').lower()
        if parsed.scheme != 'https' or parsed.username or parsed.password:
            raise ValueError('Lien de sortie du fournisseur non sûr.')
        if provider == 'replicate':
            allowed = (host == 'replicate.delivery' or host.endswith('.replicate.delivery')
                       or host == 'stream.replicate.com'
                       or re.fullmatch(r'ai-gateway-outputs\.[0-9a-f]{32}\.r2\.cloudflarestorage\.com', host) is not None)
        else:
            allowed = (host.endswith('.bfl.ai') or host == 'bfl.ai'
                       or host.endswith('.bfl-cdn.ai') or host == 'bfl-cdn.ai'
                       or (host.startswith('bfldelivery') and host.endswith('.blob.core.windows.net')))
        if not allowed:
            raise ValueError('Hôte de téléchargement non autorisé : ' + host)

    current = url
    download_headers = {'User-Agent': 'Atelier-Images/1.0 (Replicate API; local educational tool)'} if provider == 'replicate' else {}
    for redirects in range(4):
        valid_destination(current)
        try:
            with OPENER.open(Request(current, headers=download_headers), timeout=90) as response:
                data = response.read(MAX_BYTES + 1)
        except HTTPError as exc:
            code = exc.code
            location = exc.headers.get('Location') if exc.headers else None
            exc.close()
            if code in (301, 302, 303, 307, 308) and location:
                current = urljoin(current, location)
                valid_destination(current)
                continue
            raise ValueError(f'Téléchargement {provider} : HTTP {code}. ' +
                             ('La sortie Replicate est peut-être expirée.' if code in (403, 404, 410) else
                              'Le serveur de fichiers a refusé la requête.')) from None
        except (URLError, TimeoutError, OSError) as exc:
            raise ValueError(f'Téléchargement {provider} : {type(exc).__name__} ({str(exc)[:100]}).') from exc
        if not data or len(data) > MAX_BYTES:
            raise ValueError('Image vide ou supérieure à 16 Mo.')
        if provider == 'replicate' and not (
            data.startswith(b'\xff\xd8\xff') or data.startswith(b'\x89PNG\r\n\x1a\n')
            or (data.startswith(b'RIFF') and data[8:12] == b'WEBP')
            or data.startswith((b'GIF87a', b'GIF89a'))
        ):
            raise ValueError('Replicate a répondu, mais le fichier téléchargé n’est pas une image JPEG/PNG/WebP/GIF.')
        return data
    raise ValueError('Téléchargement : trop de redirections (maximum 3).')


def replicate_image(engine, token, prompt, reference=None, *, aspect_ratio="4:3", return_url=False, progress=None):
    slug, config = REPLICATE_INPUTS[engine]
    if aspect_ratio not in ('4:3', '1:1'):
        raise ValueError('Format Replicate inconnu.')
    inp = {'prompt': prompt, 'aspect_ratio': aspect_ratio, 'output_format': 'webp', **config}
    if reference is not None:
        import base64
        # Replicate accepte une liste de fichiers (jusqu'à 5 pour Klein, 8 pour Pro).
        # Atelier Images fournit une liste [maitre, style] pour les personnages.
        if isinstance(reference, (bytes, bytearray)):
            sources = [bytes(reference)]
        elif isinstance(reference, (list, tuple)):
            sources = list(reference)
        else:
            raise ValueError('Référence Replicate invalide : octets ou liste d’images attendus.')
        max_images = 8 if engine == 'replicate-pro' else 5
        if not 1 <= len(sources) <= max_images:
            raise ValueError('Replicate : nombre de références incorrect (maximum ' + str(max_images) + ').')
        encoded = []
        for index, blob in enumerate(sources, start=1):
            if not isinstance(blob, (bytes, bytearray)) or not 0 < len(blob) <= MAX_BYTES:
                raise ValueError('Référence Replicate n°' + str(index) + ' vide ou invalide.')
            blob = bytes(blob)
            if blob.startswith(b'\xff\xd8\xff'):
                mime = 'image/jpeg'
            elif blob.startswith(b'\x89PNG\r\n\x1a\n'):
                mime = 'image/png'
            elif blob.startswith(b'RIFF') and blob[8:12] == b'WEBP':
                mime = 'image/webp'
            elif blob.startswith((b'GIF87a', b'GIF89a')):
                mime = 'image/gif'
            else:
                raise ValueError('Référence Replicate n°' + str(index) + ' : JPEG, PNG, WebP ou GIF attendu.')
            encoded.append('data:' + mime + ';base64,' + base64.b64encode(blob).decode('ascii'))
        field = 'input_images' if engine == 'replicate-pro' else 'images'
        inp[field] = encoded
    url = 'https://api.replicate.com/v1/models/black-forest-labs/' + slug + '/predictions'
    prediction = request(url, token, provider='replicate', payload={'input': inp})
    ident = prediction.get('id')
    if not isinstance(ident, str) or not re.fullmatch('[a-z0-9]{12,50}', ident):
        raise ValueError('Replicate : identifiant de prédiction manquant.')
    if progress is not None:
        progress('Replicate a accepté la génération (' + ident + ').')
    deadline = monotonic() + 900
    previous_status = None
    while monotonic() < deadline:
        if not isinstance(prediction, dict):
            raise ValueError('Replicate : réponse de suivi invalide (' + ident + ').')
        status = prediction.get('status')
        if status != previous_status and progress is not None:
            progress('Replicate ' + ident + ' : ' + str(status or 'en attente') + '.')
            previous_status = status
        if status in ('failed', 'canceled', 'aborted'):
            raise ValueError('Replicate : ' + ident + ' interrompue : ' + str(prediction.get('error', 'échec'))[:200])
        output = prediction.get('output')
        if output:
            url = output[0] if isinstance(output, list) and len(output) >= 1 else output
            if not isinstance(url, str):
                raise ValueError('Replicate : sortie image inattendue (' + ident + ').')
            # Plusieurs tentatives de téléchargement SANS relancer une génération payante.
            for attempt in range(3):
                if progress is not None:
                    progress('Replicate ' + ident + ' : téléchargement image, tentative ' + str(attempt + 1) + '/3.')
                try:
                    image = download(url, 'replicate')
                except ValueError as exc:
                    if attempt == 2:
                        raise ValueError('Replicate ' + ident + ' : génération réussie, mais ' +
                                         'téléchargement échoué : ' + str(exc)[:220]) from exc
                    sleep(attempt + 1)
                    continue
                if progress is not None:
                    progress('Replicate ' + ident + ' : image reçue (' + str(len(image)) + ' octets).')
                return (image, url) if return_url else image
        if status == 'succeeded':
            raise ValueError('Replicate ' + ident + ' a réussi, mais ne fournit aucune URL d’image.')
        sleep(2)
        prediction = request('https://api.replicate.com/v1/predictions/' + ident, token, provider='replicate')
    raise ValueError('Replicate ' + ident + ' : génération non terminée après 15 minutes.')


def bfl_image(token, prompt, reference=None):
    import base64
    inp = {'prompt': prompt, 'aspect_ratio': '4:3', 'resolution': '1k', 'output_format': 'jpeg'}
    if reference:
        inp['images'] = [base64.b64encode(reference).decode('ascii')]
    prediction = request('https://api.bfl.ai/v1/flux-3-image-klein', token, provider='bfl', payload=inp)
    ident = prediction.get('id')
    if not isinstance(ident, str) or not re.fullmatch('[a-zA-Z0-9-]{8,100}', ident):
        raise ValueError('BFL : identifiant de génération manquant.')
    poll = prediction.get('polling_url')
    parsed = urlsplit(poll) if isinstance(poll, str) else None
    if not parsed or parsed.scheme != 'https' or parsed.hostname not in ('api.bfl.ai', 'api.us.bfl.ai', 'api.eu.bfl.ai'):
        raise ValueError('BFL : adresse de suivi invalide.')
    deadline = monotonic() + 900
    while monotonic() < deadline:
        sleep(2)
        result = request(poll, token, provider='bfl')
        if result.get('status') == 'Ready':
            url = (result.get('result') or {}).get('sample')
            if not isinstance(url, str):
                raise ValueError('BFL : adresse d’image absente.')
            return download(url, 'bfl')
        if result.get('status') in ('Error', 'Failed', 'Request Moderated', 'Content Moderated'):
            raise ValueError('BFL : tâche échouée : ' + str(result.get('status')))
    raise ValueError('BFL : génération non terminée après 15 minutes.')


def generate_cloud(engine, account, token, prompt, reference):
    if engine == 'cloudflare':
        return cloudflare_image(account, token, prompt, reference)
    if engine == 'cf-klein-9b':
        return cloudflare_image(account, token, prompt, reference, model='@cf/black-forest-labs/flux-2-klein-9b')
    if engine in REPLICATE_INPUTS:
        return replicate_image(engine, token, prompt, reference)
    if engine == 'bfl-flux3-klein':
        return bfl_image(token, prompt, reference)
    raise ValueError('Modèle cloud inconnu.')


def replicate_remove_background(token, image_bytes, *, image_url=None):
    """Détourage Bria RMBG 2.0 (Replicate). Renvoie les octets de l'image détourée.

    Le détourage et la génération sont deux appels payants distincts. Aucune clé
    ni URL de résultat n'est enregistrée; la sortie est téléchargée immédiatement.
    """
    import base64
    if not isinstance(image_bytes, bytes) or not 0 < len(image_bytes) <= MAX_BYTES:
        raise ValueError('Image à détourer invalide ou supérieure à 16 Mo.')
    if image_url is not None:
        parsed = urlsplit(image_url)
        host = (parsed.hostname or '').lower()
        if parsed.scheme != 'https' or parsed.username or parsed.password or not (
            host == 'replicate.delivery' or host.endswith('.replicate.delivery') or host == 'stream.replicate.com'
        ):
            raise ValueError('URL de l’image Replicate non sûre.')
        source = image_url  # Évite de réencoder un WebP de plusieurs Mo en base64.
    else:
        mime = 'image/webp' if image_bytes.startswith(b'RIFF') and image_bytes[8:12] == b'WEBP' else 'image/png'
        source = 'data:' + mime + ';base64,' + base64.b64encode(image_bytes).decode('ascii')
    api = 'https://api.replicate.com/v1/models/bria/remove-background/predictions'
    prediction = request(api, token, provider='replicate', payload={
        'input': {'image': source, 'preserve_alpha': True}
    })
    ident = prediction.get('id')
    if not isinstance(ident, str) or not re.fullmatch(r'[a-z0-9]{12,50}', ident):
        raise ValueError('Replicate : identifiant de détourage absent.')
    deadline = monotonic() + 900
    while monotonic() < deadline:
        if prediction.get('status') in ('failed', 'canceled'):
            raise ValueError('Détourage échoué : ' + str(prediction.get('error', 'échec'))[:200])
        output = prediction.get('output')
        if isinstance(output, list) and len(output) == 1:
            output = output[0]
        if isinstance(output, str):
            return download(output, 'replicate')
        if prediction.get('status') == 'succeeded':
            raise ValueError('Détourage terminé sans URL d’image valide.')
        sleep(2)
        prediction = request('https://api.replicate.com/v1/predictions/' + ident, token, provider='replicate')
    raise ValueError('Détourage non terminé après 15 minutes.')
