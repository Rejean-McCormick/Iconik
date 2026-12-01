# Atelier Images — Modifier et enregistrer les prompts Ékole

Cette amélioration ajoute une interface de modification des prompts, **sans éditer Python**.
Elle conserve tous les portraits, images maîtres, candidats et publications existants.

## Modifier un accessoire pour toutes les variantes d'un rôle

1. Dans **Personnages · Ékole Québec**, charge les personnages.
2. Sélectionne uniquement une image du rôle voulu, par exemple **Bûcheron garçon — neutre**.
3. Clique sur **Modifier le prompt du personnage sélectionné**.
4. Dans **Ce que je veux modifier**, garde **Description du rôle (toutes les poses, garçon et fille)**.
5. Remplace la description du rôle dans la zone **Texte modifiable**.
6. Clique sur **Enregistrer les modifications**.
7. Clique sur **Voir le prompt exact** pour confirmer que la nouvelle description est utilisée.

Pour le bûcheron, exemple :

> Personnage forestier sympathique, en chemise à carreaux et bottes solides, tenant une **hache de bûcheron clairement visible, lame orientée vers le sol, dans une posture sécuritaire**. Accessoire distinctif : hache. Ne montrer **aucune scie, égouine ni tronçonneuse**. Pas de geste de coupe ni scène dangereuse.

Cette modification s'applique au **bûcheron garçon et fille, dans les huit poses**, pour les **prochaines générations**.

## Modifier un seul portrait ou une seule pose

Choisis **Prompt complet (cette image seulement)** dans le menu de l'éditeur.
Le champ contient alors le prompt complet utilisé pour l'image choisie, y compris les contraintes de style et de composition. Enregistre pour créer une exception individuelle.

**Priorité :** une exception individuelle est prioritaire sur la description commune du rôle. Pour qu'une modification commune affecte de nouveau cette image, clique **Restaurer le prompt d’origine** dans le mode « Prompt complet » de cette image.

## Comment faire apparaître la correction à l'écran

L'enregistrement n'altère aucun PNG déjà créé. Pour refaire une image :

1. Sélectionne sa fiche.
2. Coche **Régénérer aussi les candidats déjà présents**.
3. Lance la génération Replicate et valide le nouveau candidat.
4. Pour un portrait **maître** modifié, réapprouve-le puis régénère ses sept poses afin de conserver l'identité.
5. Publie uniquement les PNG approuvés dans Ékole Québec.

## Où sont conservées les modifications ?

`Atelier-Images/donnees/personnages/prompts_personnalises.json`

Les versions précédentes sont sauvegardées dans :

`Atelier-Images/donnees/personnages/historique-prompts/`

Les autres profils d'Atelier Images, les prompts des illustrations pédagogiques et le catalogue Ékole Québec ne sont pas modifiés. Ces fichiers de données sont **personnels et ne sont pas inclus dans les correctifs**.

## Vérifications

Dans le dossier `Atelier-Images` :

```powershell
py -3 -m unittest -q tests.test_prompts_editables_ui
```

Aucun appel à Replicate n'est effectué pendant ces tests.
