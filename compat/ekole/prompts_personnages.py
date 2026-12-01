"""Direction artistique et fiches de rôles Ékole Québec (sans appels API).

Le texte retourné par build_prompt est exactement celui transmis à Replicate.
Toutes les cartes, cadres, noms et textes sont produits ailleurs : ici, portraits seuls.
"""

PROMPT_VERSION = 'ekole-personnages-v7.3-traits-visuels-variantes'

DEFAULT_STYLE = (
    'Illustration originale de mascotte pour Ékole Québec, série cohérente de personnages '
    'pédagogiques destinés à des enfants du primaire. Style illustré 2D de livre jeunesse '
    'contemporain : silhouettes arrondies et expressives, dessin net, contour brun-ardoise '
    'fin et uniforme, aplats de couleurs douces légèrement texturés, ombrage simple et '
    'cohérent, proportions de personnages homogènes, expression bienveillante et naturelle. '
    'Direction artistique unique pour toute la collection, lisible en vignette de 64 pixels. '
    'Palette harmonisée : bleu pétrole doux, corail, ocre, sauge, crème, avec un ou deux '
    'accents distinctifs par rôle. Ni photoréalisme ni rendu 3D.'
)

# Une fiche distincte par rôle du catalogue fourni par Ékole Québec.
# Ces indications donnent des accessoires et gestes reconnaissables sans imposer un visage précis.
ROLE_BRIEFS = {
    'architecte': 'Architecte souriant tenant un plan roulé; carnet de croquis, règle de dessin accrochée à la ceinture; veste pratique, posture attentive.',
    'astronaute': 'Astronaute imaginaire amical en combinaison spatiale sobre et originale; casque tenu sous le bras, bottes spatiales, petite étoile décorative non marquée.',
    'boulanger': 'Boulanger chaleureux en tablier de boulangerie et toque souple, portant une miche de pain et une petite pelle à enfourner.',
    'bucheron': 'Bûcheron prudent en chemise à carreaux et bottes solides, tenant une seule hache de bûcheron traditionnelle clairement visible. Hache tenue par le manche, lame orientée vers le sol, posture calme et sans geste de coupe. Aucun autre outil : ni scie, ni égouine, ni tronçonneuse. Deux bras et deux mains anatomiquement corrects.',
    'chevalier': 'Chevalier de conte bienveillant en armure légère originale, cape courte, bouclier simple sans emblème officiel, épée de bois dans son fourreau.',
    'clown': 'Clown joyeux de spectacle familial, costume coloré bien défini, nez rond et grand nœud papillon, tenant deux balles de jonglage.',
    'coiffeuse': 'Coiffeuse professionnelle sympathique en tablier moderne, tenant un peigne et une paire de ciseaux fermée; coiffure soignée, posture accueillante.',
    'comptable': 'Comptable organisé tenant une calculatrice et un carnet de comptes simplifié sans chiffres lisibles; chemise à manches retroussées.',
    'createur-jeux': 'Créateur de jeux inventif, carnet de conception et manette générique sans marque, petit dé coloré, vêtements confortables.',
    'cuisinier': 'Cuisinier enthousiaste en tablier, toque souple et spatule, portant une petite casserole, sans nourriture renversée.',
    'danseur': 'Enfant danseur ou enfant danseuse de l’école primaire, âge apparent 6 à 10 ans, petite stature, tête légèrement plus grande et visage aux proportions clairement enfantines. Vêtements de danse simples et confortables pour enfant : t-shirt, pantalon souple ou legging, chaussons ou chaussures discrètes. Attitude joyeuse et naturelle; aucun maquillage, aucune silhouette mature, aucune apparence adolescente ou adulte, aucune pose de mannequin.',
    'dresseur-animaux': 'Éducateur animalier bienveillant tenant une petite pochette de friandises et une longe souple; sans animal cachant le personnage.',
    'ecrivain': 'Écrivain rêveur tenant un carnet ouvert aux pages blanches et un crayon, petite sacoche en bandoulière, expression inspirée.',
    'explorateur': 'Explorateur curieux avec sac à dos compact, jumelles autour du cou et boussole sans chiffres lisibles, chaussures de marche.',
    'extraterrestre': 'Petit extraterrestre entièrement original, non effrayant, avec antennes délicates, combinaison de voyage imaginaire et petit communicateur sans logo.',
    'fermier': 'Fermier sympathique en salopette et bottes de ferme, tenant un petit panier de légumes frais, chapeau de paille souple.',
    'forgeron': 'Forgeron artisan avec tablier épais, gants de protection et petit marteau de métier non brandi, une pièce métallique refroidie à la main.',
    'inventeur': 'Inventeur ingénieux avec lunettes de protection sur la tête, tablier d’atelier, tenant un petit mécanisme imaginaire coloré et un tournevis.',
    'jardinier': 'Jardinier enthousiaste avec gants de jardinage, petit arrosoir et jeune plante en pot, vêtements de travail doux.',
    'lecteur': 'Lecteur passionné tenant un livre ouvert aux pages sans texte, lunettes facultatives, sac à livres léger, attitude calme et curieuse.',
    'mecanicien': 'Mécanicien en salopette de travail propre, tenant une clé plate et un petit engrenage, manches remontées, sourire confiant.',
    'menuisier': 'Menuisier artisan avec tablier à outils, règle d’équerre et petite planche de bois, outils rangés de façon sécuritaire.',
    'messager': 'Messager dynamique portant sacoche de livraison et enveloppe cachetée sans écriture, chaussures confortables, posture prête à partir.',
    'metteur-en-scene': 'Metteur en scène de théâtre tenant un clap de répétition vierge et un petit carnet, foulard simple, geste invitant à jouer.',
    'mineur': 'Mineur d’exploration géologique avec casque de sécurité à lampe éteinte, combinaison de travail et une pierre minérale, ambiance sécuritaire. Le casque est bien ajusté, à la bonne taille, posé directement sur le sommet de la tête et couvrant les cheveux sur le dessus. Cheveux courts ou coiffés/rassemblés sous le casque, y compris cheveux crépus ou bouclés; aucune masse de cheveux plus haute que le casque, aucun volume excessif dépassant sur les côtés, aucun cheveu traversant la coque, aucun petit casque perché sur une grande coiffure.',
    'musicien': 'Musicien enthousiaste portant un petit instrument acoustique original, posture musicale naturelle, aucun texte ni portée.',
    'mystique': 'Personnage mystique de conte original et rassurant, manteau orné de motifs abstraits, petite lanterne lumineuse et talisman géométrique inventé.',
    'origamiste': 'Artiste origamiste minutieux présentant un seul objet : une grue en origami terminée, pliée en volume, clairement reconnaissable et tenue dans ses mains. Pour la pose neutre, les deux mains soutiennent ce même origami; si une pose exige un geste, une main tient l’origami et l’autre effectue le geste. Exactement deux bras et deux mains naturellement reliés au personnage, jamais de troisième main ou bras supplémentaire. Aucune feuille plate, aucun papier non plié, aucun deuxième origami ni autre accessoire.',
    'pecheur': 'Pêcheur responsable en veste de plein air et bottes, petite canne à pêche repliée sans hameçon visible, panier de matériel.',
    'peintre': 'Peintre artiste en blouse tachée de petites touches de couleur, tenant un pinceau et une palette de peinture sans texte.',
    'photographe': 'Photographe curieux tenant un appareil photo générique à objectif rond, dragonne au poignet, gilet à poches et sac de matériel.',
    'politicien': 'Représentant civique fictif et neutre, veste simple, dossier de consultation sans inscription, geste de discussion calme; aucun symbole partisan.',
    'redacteur': 'Rédacteur concentré avec carnet de notes, crayon et petite tablette neutre sans contenu lisible, tenue professionnelle confortable.',
    'regisseur': 'Régisseur de spectacle portant casque de communication neutre, petite liste de contrôle vierge et lampe de poche, tenue sombre pratique.',
    'scientifique': 'Scientifique curieux en blouse claire, lunettes de sécurité, tenant une éprouvette fermée contenant un liquide coloré, posture prudente.',
    'sorciere': 'Sorcière de conte amusante et bienveillante, chapeau étoilé original, robe simple avec petite cape, livre magique fermé et baguette douce.',
    'traducteur': 'Traducteur attentionné avec deux petits carnets de couleurs différentes, écouteurs génériques autour du cou, geste de dialogue; aucun texte.',
    'veterinaire': 'Vétérinaire rassurant en blouse courte, stéthoscope autour du cou, petite trousse de soins et badge vierge sans texte.',
}

# Personnages récurrents : ne pas inventer les caractéristiques physiques; les références
# visuelles approuvées ont priorité sur les mots.
COMPANION_BRIEFS = {
    'mila': 'Mila, mascotte récurrente du quotidien scolaire. Attitude attentive et encourageante; conserver son visage, sa coiffure, son costume et ses couleurs à l’identique de sa référence approuvée.',
    'leo': 'Léo, mascotte récurrente du quotidien scolaire. Attitude curieuse et joviale; conserver son visage, sa coiffure, son costume et ses couleurs à l’identique de sa référence approuvée.',
    'alex': 'Alex, mascotte récurrente du quotidien scolaire. Attitude collaborative et enthousiaste; conserver son visage, sa coiffure, son costume et ses couleurs à l’identique de sa référence approuvée.',
    'fermier': 'Fermier, mascotte récurrente de l’univers de la ferme. Salopette et accessoires ruraux selon sa référence maître; identité, silhouette et costume constants.',
    'extraterrestre': 'Extraterrestre, mascotte récurrente de l’univers du cosmos. Personnage entièrement original et amical; garder antennes, visage, teintes et silhouette conformes à la référence maître.',
}

POSES = {
    'neutre': 'debout en léger trois-quarts, mains et accessoires au repos, posture ouverte et accueillante',
    'saluer': 'saluer avec une main levée, sourire doux et main entière visible',
    'expliquer': 'expliquer clairement en faisant un geste ouvert de la main vers un espace vide, expression attentive',
    'aider': 'offrir son aide avec une main ouverte, geste de soutien bienveillant sans toucher une autre personne',
    'celebrer': 'célébrer un effort ou une étape accomplie, bras légèrement levés, joie chaleureuse sans confettis',
    'reflechir': 'réfléchir, main posée près du menton, regard curieux et concentré, expression calme',
    'ecouter': 'écouter attentivement, posture légèrement tournée, regard engagé et mains au repos',
    'presenter': 'pointer ou présenter une zone vide à côté du personnage avec la main ouverte, sans texte ni tableau',
}

ANNEES = {
    1: 'petit sac d’école',
    2: 'crayon de couleur',
    3: 'cahier fermé sans écriture',
    4: 'livre fermé sans inscription',
    5: 'règle de géométrie',
    6: 'carnet de projets sans texte',
}

COMPOSITION = (
    'CONSTANTES DE PRODUCTION : une seule mascotte, vue entière de la tête aux chaussures, '
    'face en léger trois-quarts, à la même échelle visuelle que les autres portraits de la série. '
    'Vue dégagée, posture stable et silhouette claire, les mains et les accessoires restent entièrement visibles. '
    'Personnage occupant environ 75 à 85 % de la hauteur d’une composition carrée 1:1, '
    'avec une marge libre de tous côtés, pas de membres coupés. '
    'Fond uni crème presque blanc, plat, contrastant avec les contours du personnage, '
    'sans décor, ombre portée, halo, piédestal ni éléments flottants pour permettre un détourage précis. '
    'Image sans texte. Ne pas dessiner de nom, lettre, chiffre, statistique, carte à collectionner, bordure, '
    'légende, logo, filigrane, marque commerciale, ni deuxième personnage.'
)


# Ces descriptions donnent UN exemple de personnage fictif par variante.
# Aucune origine ne se reconnaît de façon certaine à ses traits physiques.
# Les presets peuvent être personnalisés par image dans l’éditeur de prompts.
ORIGIN_PROMPTS = {
    'original': '',
    'asiatique': (
        'APPARENCE À DESSINER pour cette variante asiatique (inspiration est-asiatique, sans généralisation) : '
        'teint beige doré chaleureux, cheveux noirs ou brun très foncé, lisses et soignés, '
        'yeux brun foncé en amande avec un pli épicanthique discret et naturel, visage aux proportions douces et individuelles. '
        'La forme des yeux doit être lisible et naturelle, sans exagération caricaturale.'
    ),
    'noir': (
        'APPARENCE À DESSINER pour cette variante noire : teint brun foncé profond et lumineux, '
        'cheveux naturellement crépus ou bouclés serrés, bien dessinés, yeux brun foncé, '
        'visage individualisé et expressif. Ne pas exagérer les lèvres, le nez ni aucun autre trait.'
    ),
    'autochtone': (
        'APPARENCE À DESSINER pour un personnage autochtone contemporain fictif : '
        'teint brun cuivré moyen et chaud, cheveux brun très foncé ou noirs, épais et lisses ou légèrement ondulés, '
        'yeux brun foncé, visage ovale aux traits individuels naturels. '
        'Cet exemple visuel ne prétend pas représenter toutes les nations autochtones. '
        'Aucune coiffe, plume, tenue cérémonielle ni symbole sacré.'
    ),
    'arabe': (
        'APPARENCE À DESSINER pour CET exemple de personnage fictif d’origine arabe : '
        'peau beige-brun doré clair à moyen, sous-tons chauds neutres, teint lumineux et naturel; '
        'AUCUN sous-ton vert, gris, kaki ou olive verdâtre sur la peau du visage, des bras ou des mains. '
        'Cheveux brun très foncé légèrement ondulés, yeux brun foncé, sourcils naturellement dessinés, '
        'visage expressif aux traits individuels. Conserver les couleurs du costume, mais ne jamais '
        'appliquer la couleur verte des vêtements à la peau. Ne pas imposer de vêtement religieux ou traditionnel. '
        'Cet exemple visuel ne définit pas toutes les apparences possibles des personnes arabes.'
    ),
}

def build_prompt(asset, catalogue, style, *, has_identity=False, has_style=False, has_template=False):
    """Assemble toutes les consignes. Les références sont ordonnées : identité, style."""
    if not isinstance(style, str) or len(style) > 2500:
        raise ValueError('Direction artistique invalide.')
    style = style.strip() or DEFAULT_STYLE
    if catalogue.get('format') in ('ekole.personnages/3','ekole.personnages/4'):
        rid = asset.get('role_id')
        if rid not in ROLE_BRIEFS: raise ValueError('Rôle sans fiche : '+str(rid))
        pose = asset.get('pose','neutre')
        if pose not in POSES: raise ValueError('Pose inconnue : '+str(pose))
        gender=asset.get('presentation')
        if gender not in ('garcon','fille'): raise ValueError('Version garçon/fille obligatoire')
        cid=(asset['id'][5:] if asset.get('type') == 'role' else asset.get('personnage')) if catalogue.get('format') == 'ekole.personnages/4' else (asset.get('personnage') or rid + ('-fille' if gender=='fille' else ''))
        companion=next((c for c in catalogue['compagnons'] if c['id']==cid),None)
        if companion is None: raise ValueError('Compagnon introuvable : '+cid)
        role_label=companion['nom'].split(' (')[0]
        origine = asset.get('origine','original')
        if origine not in ORIGIN_PROMPTS: raise ValueError('Origine représentée inconnue.')
        ethnic = ORIGIN_PROMPTS[origine]
        subject=(f'IDENTITÉ : {role_label}. Créer une mascotte distincte de présentation '
                 f'{"masculine (garçon)" if gender=="garcon" else "féminine (fille)"}, âge apparent adapté au primaire. '
                 f'RÔLE : {ROLE_BRIEFS[rid]} Choisir une personnalité, un visage et une coiffure propres à '
                 'ce compagnon, sans clichés genrés ni code vestimentaire stéréotypé. '
                 'Même profession, mais identité différente de la version de l’autre genre. '
                 + ('VARIANTE D’ORIGINE : ' + ethnic + ' ' if ethnic else '')
                 + 'Ne jamais copier le visage d’un autre maître; même métier et mêmes accessoires.')
        action=f'POSE {pose.upper()} : {POSES[pose]}. Identité, tenue et accessoires constants sur les huit poses.'
        template_only = (catalogue.get('format') == 'ekole.personnages/4' and origine != 'original'
                         and asset.get('type') == 'role' and not has_identity and has_template)
        if template_only:
            refs=('IMAGE 1 SEULEMENT : portrait maître existant du même rôle et du même genre, '
                  'référence de TENUE, d’accessoires, de style et de composition UNIQUEMENT; '
                  'créer UN SEUL personnage au visage différent, conforme à la variante '
                  'd’origine demandée. Ne pas dessiner le maître et sa variante côte à côte. ')
            if has_style:
                refs += 'IMAGE 2 : référence du style commun seulement; aucun personnage supplémentaire.'
        elif has_identity and has_style:
            refs=('IMAGE 1 : ' + ('portrait neutre DÉRIVÉ de cette variante à conserver fidèlement sur les sept poses' if origine != 'original' else 'portrait maître OFFICIEL de ce personnage, visage et tenue à conserver') +
                  '. IMAGE 2 : style de la collection, NE PAS reproduire son sujet.')
        elif has_identity:
            refs='IMAGE 1 : ' + ('portrait neutre de cette variante, identité constante.' if origine != 'original' else 'portrait maître officiel approuvé de CE personnage, à conserver exactement.')
        elif has_style:
            refs='IMAGE 1 : référence de STYLE seulement; ne pas copier son visage, sa silhouette ni ses vêtements.'
        else:
            refs='Créer le portrait neutre avec les références prévues avant de produire les sept autres poses.'
        return '\n\n'.join((style,subject,action,refs,COMPOSITION))
    if catalogue.get('format') == 'ekole.personnages/2':
        rid = asset.get('role_id') or asset.get('personnage')
        if rid not in ROLE_BRIEFS:
            raise ValueError('Rôle sans fiche artistique : ' + str(rid))
        pose = asset.get('pose', 'neutre')
        if pose not in POSES:
            raise ValueError('Pose non définie : ' + str(pose))
        name = next((c['nom'] for c in catalogue['compagnons'] if c['id'] == rid), rid)
        sujet = ('IDENTITÉ MAÎTRE : ' + name + '. ' + ROLE_BRIEFS[rid] +
                 ' Il s’agit du même compagnon-rôle sur les huit images; genre, âge apparent, '
                 'visage, coiffure, tenue, accessoires caractéristiques et couleurs restent stables.')
        action = 'POSE ' + pose.upper() + ' : ' + POSES[pose] + '. Ne modifier que les membres et l’expression nécessaires.'
        if has_identity and has_style:
            refs = ('IMAGE 1 : référence MAÎTRE APPROUVÉE de ce personnage, à préserver en priorité. '
                    'IMAGE 2 : référence de STYLE commune, sans reprendre le visage de son sujet.')
        elif has_identity:
            refs = 'IMAGE 1 : référence MAÎTRE APPROUVÉE; préserver fidèlement l’identité et la tenue.'
        elif has_style:
            refs = 'IMAGE 1 : STYLE de la collection seulement, ne pas copier l’identité illustrée.'
        else:
            refs = 'Aucune référence. Pour une pose autre que neutre, approuver/importer d’abord un maître.'
        return '\n\n'.join((style, sujet, action, refs, COMPOSITION))
    if asset['type'] == 'role':
        role = asset['role_id']
        if role not in ROLE_BRIEFS:
            raise ValueError('Rôle sans fiche de prompt : ' + str(role))
        subject = 'SUJET — RÔLE ' + role.replace('-', ' ').upper() + ' : ' + ROLE_BRIEFS[role]
        subject += ' Dessiner une mascotte originale (pas un personnage de franchise).'
    else:
        companion = asset['personnage']
        default = next((c.get('nom', companion) for c in catalogue['compagnons'] if c['id'] == companion), companion)
        subject = 'SUJET — COMPAGNON ' + default + ' : ' + COMPANION_BRIEFS.get(
            companion, 'Compagnon récurrent, identité et costume fidèles à la référence approuvée.')
        if asset.get('annee') is not None:
            annee = asset['annee']
            subject += (f' Variante scolaire {annee} : garder le même personnage et le même âge apparent; '
                        f'ajouter uniquement un petit accessoire scolaire distinctif : {ANNEES.get(annee, "carnet")}.'
                        ' Aucun chiffre ni niveau scolaire inscrit dans l’image.')
        else:
            pose = asset.get('pose')
            subject += ' Action demandée : ' + POSES.get(pose, 'être debout, attitude ouverte') + '.'
            subject += ' Ne modifier ni le visage ni l’habit pour changer la pose.'
    if has_identity and has_style:
        refs = ('RÉFÉRENCES FOURNIES : image 1 = IDENTITÉ EXACTE du personnage (priorité visage, '
                'costume, coiffure, silhouette et couleurs). Image 2 = STYLE DE LA COLLECTION '
                '(réutiliser uniquement la technique, la palette, les contours et les proportions; '
                'ne pas emprunter un autre visage ou costume).')
    elif has_identity:
        refs = ('RÉFÉRENCE FOURNIE : image 1 = IDENTITÉ EXACTE du personnage. Conserver STRICTEMENT '
                'les traits distinctifs et les vêtements, changer seulement la pose ou le petit accessoire demandé.')
    elif has_style:
        refs = ('RÉFÉRENCE FOURNIE : image 1 = STYLE UNIQUEMENT. '
                'Copier l’esthétique, la palette et le niveau de détail; ne pas reproduire le personnage représenté.')
    else:
        refs = ('AUCUNE RÉFÉRENCE : premier concept à soumettre à approbation avant toute série de variantes. '
                'Pour garantir la continuité, créer ensuite une image maître validée.')
    return '\n\n'.join((style, subject, refs, COMPOSITION))
