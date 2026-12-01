> **Archive fonctionnelle V2 (état historique).** Cette page décrit la première génération des 38 compagnons et ne décrit plus le mode de démarrage actuel. Au 23 novembre 2026, Ékole Québec conserve **3 040 ressources d'identités suivies (/4)** et propose **304 illustrations libres**. Atelier-Images démarre en mode **libre**; le parcours des 76 maîtres est disponible en mode **`maitres`** explicite. Voir [MODE_LIBRE_304.md](MODE_LIBRE_304.md) et [CONTRAT_MODES_PERSONNAGES_2026-11-23.md](CONTRAT_MODES_PERSONNAGES_2026-11-23.md). Les étapes ci-dessous sont conservées comme référence historique et ne doivent pas être interprétées comme une publication autorisée.

# Atelier Images : upgrade intégré « 38 compagnons-rôles × 8 poses »

Une seule application, **Atelier Images**. Les fonctions de scènes pédagogiques restent disponibles, tandis que l'espace **Personnages · Ékole Québec** exploite le nouveau catalogue v2.

## Mise en route

1. Installer Python et Pillow si nécessaire (`py -3 -m pip install Pillow`).
2. Placer `Atelier-Images`, `ekole` et `ekole-quebec` côte à côte (ou indiquer le chemin Ékole Québec dans l’interface).
3. Lancer `LANCER_ATELIER_IMAGES.cmd` sous Windows.
4. Ouvrir **Personnages · Ékole Québec** et cliquer **Charger les personnages**.
5. Optionnel : importer une image de **style global** originale et approuvée. Elle guide la cohérence des 38 identités.
6. Cliquer **Sélectionner les 38 portraits neutres** puis, pour un premier essai, garder seulement `role-fermier`, `role-photographe`, `role-sorciere`. Générer avec Replicate après lecture du prompt et confirmation du coût.
7. Examiner les candidats. Pour chaque portrait neutre retenu, sélectionner **un seul** candidat, puis cliquer **Approuver ... comme maître**. Cette étape rend disponibles ses sept poses.
8. Cliquer **Sélectionner les 266 poses** (ou une sélection plus petite), générer celles des rôles approuvés, vérifier les résultats puis les publier explicitement avec le bouton de publication.
9. Redémarrer Ékole pour que le serveur relise le catalogue et les nouveaux PNG. Les ressources absentes affichent un sigle de repli.

## Les huit poses

`neutre`, `saluer`, `expliquer`, `aider`, `celebrer`, `reflechir`, `ecouter`, `presenter`.

Les poses ne sont **pas** multipliées par année scolaire ou par thème. Le portrait neutre est aussi celui des fiches de rôle (une identité commune). Voir `OPTIMISATION_PROMPTS_PERSONNAGES.md` pour l'architecture détaillée.

## Sécurité, coût et qualité

- **Aucune génération ni publication automatique** pendant l'installation. Les 304 entrées du catalogue sont `a_generer` ; aucun PNG n'est inventé.
- Les prompts incluent une description propre à chacun des 38 rôles, une pose précise, une direction artistique globale, et — pour les sept poses — la **référence maître du rôle**.
- Tant que le maître n'est pas approuvé, le serveur refuse d'envoyer une pose à Replicate. Cela réduit le risque de dérive, mais ne supprime pas le besoin de revue humaine.
- La génération FLUX.2 via Replicate et le détourage Bria via Replicate entraînent des coûts variables. Vérifier le prix actuel et tester un petit lot avant 304 images.
- Le jeton API Replicate n'est pas conservé. Les images restent des candidats locaux dans `donnees/personnages/candidats/` jusqu'à publication explicite dans Ékole Québec.
- La publication contrôle le format PNG RGBA 512×512 et la transparence, conserve un backup du catalogue et des images remplacées, puis marque l'asset `pret` avec SHA256.
- L'intégration ne déploie pas de site distant et ne manipule aucun dossier différent de celui choisi par l'utilisateur.

## Fichiers principaux

- `personnages_atelier.py` : inventaire, références, préparation, validation, publication.
- `prompts_personnages.py` : 38 fiches de rôles + 8 poses + direction artistique commune.
- `fournisseurs.py` : flux Replicate et détourage (déjà intégrés au dépôt antérieur).
- `atelier.py` : routes locales, exécution par lots, blocage sans maître.
- `web/personnages.js` et `web/index.html` : interface, sélection neutres/poses, bouton d'approbation maître.
- `PROMPTS_304_EKOLE_QUEBEC.csv` : les 304 prompts de base exportés.

## Vérifications locales sans API

Dans `Atelier-Images` : `py -3 -m unittest discover -s tests -v`.
Dans le dossier parent : `python ekole-quebec/tools/verifier_personnages.py`.

**Compatibilité** : `personnages_atelier.py` peut encore lire un ancien catalogue `ekole.personnages/1`. Le pack livré utilise `ekole.personnages/2`. L'ancien catalogue est archivé dans Ékole Québec.
