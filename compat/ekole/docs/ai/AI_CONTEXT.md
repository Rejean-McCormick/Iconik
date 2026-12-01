<!-- kOA Doc Server · Docs IA · lot 02 · rédaction dérivée d’une capture, à valider par le propriétaire -->
# Navigation IA — Atelier-Images

**Rôle observé :** Code local de production d'images, prompts, catalogues de diversité et personnages pour Ékole.

**Autorité :** Les catalogues et licences d'actifs restent propriétaires; les sauvegardes de publication ne sont pas les données actives.

**Provenance :** `SmartDump_20261120_221507.zip` → `Atelier-Images_Code_snapshot.zip` (20 novembre 2026). Cette capture ne prouve ni la présence actuelle du dossier Windows, ni un déploiement, ni une qualification.

## Objet et état de cette fiche

Le snapshot ne contient pas de `README.md` à la racine; partir des scripts cités ci-dessous. Cette fiche est un **guide de navigation**, non une spécification normative ni une validation de maturité.

## Processus conseillé

1. **Identifier la source et le profil.** Lire les scripts atelier.py, catalogues.py et generation.py, repérer l'usage des données de personnages avant toute production.
2. **Contrôler l’autorité.** Les catalogues et licences d'actifs restent propriétaires; les sauvegardes de publication ne sont pas les données actives.
3. **Préparer un environnement de test.** Utiliser les fichiers réels de la révision étudiée et des données fictives ou autorisées.
4. **Vérifier sans promouvoir.** Documenter commandes, périmètre, résultat, chemins et empreintes; ne jamais transformer une observation locale en preuve historique validée.
5. **Revue propriétaire.** Une publication, activation, import ou effet externe nécessite l’accord du propriétaire et les gates correspondants.

## Garde-fous particuliers

- Ne pas exporter des médias non autorisés ou déplacer des sauvegardes nécessaires au rollback; aucun README racine dans la capture.
- N’inclure aucun secret, donnée personnelle, sauvegarde privée ou sortie de diagnostic non autorisée dans les exports Doc Server.
- Préserver l’intégrité des sources et des états historiques; éviter toute réécriture automatique des références.

## Sources d’orientation vérifiables dans le snapshot

1. [`atelier.py`](../../atelier.py) — source propriétaire présente dans le snapshot.
2. [`catalogues.py`](../../catalogues.py) — source propriétaire présente dans le snapshot.
3. [`generation.py`](../../generation.py) — source propriétaire présente dans le snapshot.
4. [`EDITION_PROMPTS_PERSONNAGES.md`](../../EDITION_PROMPTS_PERSONNAGES.md) — source propriétaire présente dans le snapshot.

## Compatibilité Framework

S’il y a une dépendance Kristal, lire la révision du Framework et le profil **effectivement adoptés** par ce dépôt. Les nouvelles conventions v11 (identités sémantiques, dictionnaires séparés, provenance) servent de référence lorsque compatibles; **ne pas bloquer** la navigation IA ni imposer la migration de données historiques pour cette seule raison.
