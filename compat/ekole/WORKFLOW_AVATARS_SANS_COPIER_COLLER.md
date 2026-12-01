# Workflow Ékole : aucun transfert manuel d’images

## Le principe

Le fermier validé comme **direction artistique** est inclus dans `assets/style-ekole-fermier.png`.
Au premier chargement du catalogue Personnages, Atelier Images prépare automatiquement
`donnees/personnages/references/style.jpg` si ce fichier n’existe pas.
Il ne remplace **jamais** une référence de style déjà importée.

Le fermier n’est qu’une **référence de technique** (contours, volumes, rendu),
pas une identité à copier pour le photographe ou la sorcière. Le prompt le précise.

## Chemin de production

1. Charger les personnages : style global chargé automatiquement, sans coller de fichier.
2. Sélectionner les portraits neutres, choisir Replicate et lancer un lot payé.
3. Examiner les candidats découpés localement (`donnees/personnages/candidats`).
4. Approuver **un portrait neutre** : son image maître est enregistrée automatiquement.
   Les sept autres poses de ce personnage sont sélectionnées automatiquement.
5. Lancer le lot de poses : Atelier transmet automatiquement **deux références** au
   générateur (identité du personnage + style global), puis effectue le détourage.
6. Vérifier et publier les PNG : Atelier les copie et met à jour le catalogue
   d’Ékole Québec, avec sauvegarde avant remplacement.

Les validations humaines évitent de publier des visages ou costumes incohérents.
Aucune image ne doit être copiée/collée manuellement entre DALL·E, Replicate,
Atelier Images et Ékole Québec. Seul un jeton API Replicate valide est nécessaire
pour la génération payante. Ni Replicate ni Bria n’ont été testés en direct dans ce pack.

## Compatibilité

Ce patch ne modifie **que** Atelier-Images : aucun changement requis dans `ekole`
ou `ekole-quebec` après l'installation 38×8.
Il ne remplace ni les images précédentes, ni les candidats, ni les références déjà enregistrées.


## Collection garçon/fille et estimation (novembre 2026)

Chaque rôle comporte désormais deux personnages distincts : version garçon et version fille, avec leur maître respectif et sept poses. 76 portraits maîtres, 532 poses, 608 images. Les 304 IDs historiques sont conservés pour la version garçon; les nouvelles variantes portent le suffixe `-fille`. Aucun transfert manuel : le maître approuvé est automatiquement transmis à Replicate. Les prix affichés dans Atelier Images sont des estimations en USD, pas une réservation de crédit.
