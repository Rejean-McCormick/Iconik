# Détourage local open source — Ékole Québec

## Objectif

Utiliser **FLUX.2 Pro pour les 76 portraits maîtres** et **Klein 4B pour les 532 poses**, puis **Rembg sur ton ordinateur** pour enlever le fond. Photoshop 2021 n'est pas nécessaire. **Bria est disponible uniquement sur demande explicite**, pour les images difficiles.

## Première préparation Windows (une seule fois)

1. Fermer Atelier Images.
2. Double-cliquer sur `PREPARER_DETOURAGE_LOCAL.cmd` dans le dossier `Atelier-Images`. Ce fichier lance `py -3 -m pip install "rembg[cpu]"` puis prépare le modèle `isnet-general-use` (poids téléchargés au premier usage).
3. Attendre le message `OK : moteur local prêt` puis relancer Atelier Images.

La documentation Rembg exige Python 3.11 à 3.13 (la version 3.14 n'est pas prise en charge par cette procédure).

## Dans Atelier Images

- Moteur : **Automatique économique (Pro pour maîtres / Klein 4B pour poses)**.
- Détourage : **Local gratuit · Rembg** (par défaut).
- Sélectionner quelques portraits neutres; contrôler le budget affiché puis générer.
- La publication est toujours une action d'approbation distincte.

## Si un détouré est mauvais

Les images initiales se conservent dans `donnees/personnages/bruts`. Choisir un ou plusieurs portraits et cliquer sur **Redétourer depuis les images brutes**. Cette fonction ne relance pas FLUX. Si le local échoue à détourer les détails, choisir **Bria sur Replicate** et redétourer le même brut, après confirmation du coût. Le jeton API n'est alors requis que pour Bria.

## Coût indicatif à 1 MP (sans reprises)

- 76 maîtres Pro, avec une référence de style de 1 MP : environ 3,42 $ US
- 532 poses Klein 4B, avec deux références de 1 MP : environ 1,60 $ US
- Rembg : 0 $ de coût API (calcul et téléchargement de poids effectués sur l'ordinateur)
- Total : environ **5,02 $ US**, sous hypothèses. Les tarifs réels dépendent de Replicate, des dimensions facturées et des reprises. **Ce n'est pas un plafond.**

## Sécurité

Le contrôle du modèle local a lieu **avant** l'appel payant à Replicate. En cas d'échec, le lot ne démarre pas. Aucun détouré n'est publié automatiquement.
