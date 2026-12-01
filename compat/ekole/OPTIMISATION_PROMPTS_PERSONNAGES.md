# Atelier Personnages V3 — 38 rôles × 8 poses

Le catalogue `ekole-quebec/personnages/catalogue.json` définit 38 compagnons-rôles, un même personnage visuel par rôle. **304 ressources sont préparées : 38 neutres et 266 poses.** Les poses : neutre, saluer, expliquer, aider, célébrer, réfléchir, écouter, présenter.

## Génération par étapes (pour maîtriser le drift)

1. Importer idéalement une **référence de style commune** validée (facultatif mais recommandé).
2. Générer les premiers portraits **neutres** (`role-fermier`, `role-photographe`, `role-sorciere`, etc.), avec des prompts particuliers à chacun des 38 rôles.
3. Vérifier visages, costumes, proportions, palette, détourage, lisibilité en 64 px. Sélectionner un seul candidat neutre à la fois et cliquer **Approuver le portrait neutre comme maître**.
4. La référence validée `role-<id>.jpg` est utilisée pour les **sept autres poses** du même compagnon. Le serveur bloque toute pose qui n'a pas encore sa référence maître.
5. Après vérification humaine, **Publier** les PNG approuvés. Le serveur valide la transparence et sauvegarde le catalogue et les éventuels fichiers écrasés.

Les références sont dans `donnees/personnages/references/`; les candidats dans `donnees/personnages/candidats/`; les bruts (avant détourage) sont conservés pour diagnostic. Le **portrait neutre est lui-même une ressource publique** partagée avec les cartes de rôle; il n'y a plus deux identités différentes pour « rôle » et « compagnon ».

## Contrat technique

- Prompts exacts : `prompts_personnages.py` (version `ekole-personnages-v3.0-38roles-8poses`).
- Modèles de génération : FLUX.2 via Replicate, puis détourage sur Replicate; aucun appel dans le pack.
- Tous les exports : PNG RGBA 512 × 512, marge libre, personnage entier, pas de texte ni de décor incorporé.
- Prompts modèles sans référence : `PROMPTS_304_EKOLE_QUEBEC.csv` (Excel). Lors de la génération, le prompt final indique les références réellement disponibles.
- Pas de variantes obligatoires par thème, par année ou par univers; les personnages restent réutilisables avec les fonds des scènes pédagogiques.

**Limite** : le prompting et les références réduisent le drift sans garantir une identité parfaite sur 304 images. Il faut évaluer quelques portraits maîtres et poses réellement produits avant une génération de masse. Chaque image finale entraîne normalement **un appel de génération et un appel de détourage**, sous réserve du modèle et de ses tarifs du moment.
