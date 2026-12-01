<!-- kOA Doc Server · Docs IA · lot 02 · rédaction dérivée d’une capture, à valider par le propriétaire -->
# Navigation IA — Atelier-Images

**Rôle observé :** Code local de production d'images, prompts, catalogues de diversité et personnages pour Ékole.

**Autorité :** Les catalogues et licences d'actifs restent propriétaires; les sauvegardes de publication ne sont pas les données actives.

**Provenance :** `SmartDump_20261120_221507.zip` → `Atelier-Images_Code_snapshot.zip` (20 novembre 2026). Cette capture ne prouve ni la présence actuelle du dossier Windows, ni un déploiement, ni une qualification.

## Ordre de lecture fondé sur les sources

1. [`atelier.py`](../../atelier.py) — source propriétaire présente dans le snapshot.
2. [`catalogues.py`](../../catalogues.py) — source propriétaire présente dans le snapshot.
3. [`generation.py`](../../generation.py) — source propriétaire présente dans le snapshot.
4. [`EDITION_PROMPTS_PERSONNAGES.md`](../../EDITION_PROMPTS_PERSONNAGES.md) — source propriétaire présente dans le snapshot.

## Pour une intervention IA

1. Définir le changement envisagé et relire les documents propriétaires ci-dessus.
2. Lire les scripts atelier.py, catalogues.py et generation.py, repérer l'usage des données de personnages avant toute production.
3. Identifier les tests de la révision locale et préserver les traces avant de proposer une modification.
4. Présenter les limites de couverture et demander l’accord du propriétaire avant une opération à effet.

## Limites à ne pas perdre

- Ne pas exporter des médias non autorisés ou déplacer des sauvegardes nécessaires au rollback; aucun README racine dans la capture.
- L’overlay ne certifie pas le produit et n’autorise pas une écriture distante.
- Les contrats et `AGENTS.md` propriétaires priment sur cet index dérivé.
- Le Framework Kristal v11 est une cible documentaire facultative; toute adoption exige un profil explicitement épinglé.

## Aides complémentaires

- [`AI_CONTEXT.md`](AI_CONTEXT.md) — workflow et frontières de confiance propres au dépôt.
- `PROFIL_INGENIERIE.md` — facultatif, mesuré par RepoSurveyor sur le checkout local avec confirmation.
