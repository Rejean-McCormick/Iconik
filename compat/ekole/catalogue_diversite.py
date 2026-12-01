"""Migration conservatrice du catalogue 38 roles × deux genres × cinq variantes × huit poses.
Les identifiants et états historiques sont préservés. Aucun appel externe ni fichier image modifié.
"""
from __future__ import annotations
from copy import deepcopy

ORIGINES = ['original', 'asiatique', 'noir', 'autochtone', 'arabe']
LABELS = {'original': 'Version actuelle', 'asiatique': 'Asiatique', 'noir': 'Noir',
          'autochtone': 'Autochtone', 'arabe': 'Arabe'}

def migrate(data):
    if data.get('format') == 'ekole.personnages/4':
        validate_counts(data)
        return deepcopy(data)
    if data.get('format') != 'ekole.personnages/3':
        raise ValueError('Le catalogue doit être au format /3 ou /4. Migration non lancée.')
    poses = data['poses']
    if len(poses) != 8 or data.get('presentations') != ['garcon', 'fille']:
        raise ValueError('Catalogue /3 invalide : genres ou poses.')
    original = deepcopy(data)
    existing = {c['id'] for c in original['compagnons']}
    if len(existing) != len(original['compagnons']) or len(existing) != 76 or len(original['assets']) != 608:
        raise ValueError('Catalogue /3 inattendu. Aucune modification effectuée.')
    roles = {c['role_id'] for c in original['compagnons']}
    if len(roles) != 38 or any(c['id'] != c['role_id'] + ('-fille' if c['presentation']=='fille' else '') for c in original['compagnons']):
        raise ValueError('Identifiants historiques incohérents.')
    for c in original['compagnons']: c['origine'] = 'original'
    for a in original['assets']: a['origine'] = 'original'
    additions_people = []
    additions_assets = []
    for c in data['compagnons']:
        base_id = c['id']
        base_name = c['nom'].split(' (')[0]
        for origine in ORIGINES[1:]:
            cid = base_id + '-' + origine
            item = deepcopy(c)
            item.update(id=cid, nom=f'{base_name} ({c["presentation"]}, {LABELS[origine].lower()})', origine=origine)
            additions_people.append(item)
            common = dict(role_id=c['role_id'], presentation=c['presentation'], origine=origine, statut='a_generer')
            additions_assets.append(dict(id='role-'+cid, type='role', pose='neutre',
                fichier=f'images/roles/{cid}.png', alt=f'{base_name} — {c["presentation"]}, {LABELS[origine].lower()}, portrait neutre', **common))
            for pose in poses[1:]:
                additions_assets.append(dict(id=f'compagnon-{cid}-pose-{pose}',type='compagnon',personnage=cid,
                    pose=pose,fichier=f'images/compagnons/{cid}/pose-{pose}.png',
                    alt=f'{base_name} — {c["presentation"]}, {LABELS[origine].lower()}, pose {pose}', **common))
    original['compagnons'].extend(additions_people)
    original['assets'].extend(additions_assets)
    original['format'] = 'ekole.personnages/4'
    original['version'] = '4.0'
    original['origines'] = list(ORIGINES)
    original['description'] = '38 rôles, 2 présentations, 5 origines représentées, 8 poses; original préservé.'
    validate_counts(original)
    return original

def validate_counts(data):
    if data.get('format') != 'ekole.personnages/4' or data.get('origines') != ORIGINES:
        raise ValueError('Schéma de variantes incohérent.')
    if len(data.get('compagnons',[])) != 380 or len(data.get('assets',[])) != 3040:
        raise ValueError('Nombre de variantes incohérent.')
    cids = [c['id'] for c in data['compagnons']]
    aids = [a['id'] for a in data['assets']]
    paths = [a['fichier'] for a in data['assets']]
    if len(set(cids)) != 380 or len(set(aids)) != 3040 or len(set(paths)) != 3040:
        raise ValueError('Identifiants ou chemins dupliqués.')
