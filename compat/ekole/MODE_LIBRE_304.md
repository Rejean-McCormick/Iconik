# Mode libre · 304 illustrations · Ékole Québec

Le mode **Variantes libres** est sélectionné **par défaut** dans Atelier Images V8.

- 38 rôles × 8 poses = **304 illustrations indépendantes**. Une pose ne dépend d'aucun portrait maître.
- Chaque rôle reçoit 4 poses avec un personnage garçon et 4 avec un personnage fille; les cinq variantes d'apparence sont représentées au moins une fois par rôle. Répartition initiale pseudoaléatoire enregistrée dans `donnees/personnages/libres/plan.json`.
- **Redistribuer les variantes non créées** attribue de nouveaux genres/apparences aux images manquantes. Les images déjà candidates ou publiées restent verrouillées, pour éviter que leurs descriptions changent.
- La génération utilise **Klein 4B** en mode économique et **Rembg local**; **aucune image de référence** n'est envoyée à Replicate. La direction artistique et les prompts de rôle personnalisés restent utilisables.
- Les 304 images ont des identifiants distincts `libre-<role>-<pose>`; bruts et candidats ne remplacent pas les images de l'ancien mode.
- **Publier** ajoute les images choisies dans `personnages/catalogue.json` sous `illustrations_libres` et les PNG dans `personnages/images/illustrations-libres/<role>/<pose>.png`. Ékole utilise les images libres publiées quand elles existent, avec repli sur l'ancien mode.
- Les **3 040 ressources historiques**, les **76 portraits maîtres** et les prompts personnalisés restent en place et accessibles via **Identités suivies (avancé)**. Ce mode doit être activé manuellement.
- Si la génération n'est pas conforme, ne démarrez pas les 304 images d'un seul coup. Testez un rôle complet (8 poses) et inspectez les PNG avant publication.

## Vérifier gratuitement

```powershell
py -3 VERIFIER_MODE_LIBRE_SANS_CREDIT.py --racine "C:\mycode\Ekole"
```

## Retour au mode maître

Dans l'interface **Personnages**, choisissez **Identités suivies — portraits maîtres (avancé)**. Aucun ancien candidat ou fichier maître n'a été effacé. Cette bascule n'est pas enregistrée comme préférence : chaque nouvelle ouverture démarre en mode libre.

## Contrat des appels locaux (23 novembre 2026)

Les points d'entrée HTTP `/api/personnages/*` sélectionnent le **mode `libre` par défaut** si le corps JSON omet `mode`. Pour modifier un prompt d'une **identité suivie**, transmettre explicitement `"mode": "maitres"` dans `prompt-editeur`, `prompt-enregistrer` et `prompt`. Ne pas convertir un ancien appel maître en mode libre implicitement. Les tests utilisent cette sélection et ne déclenchent aucun appel payant.

Voir aussi [CONTRAT_MODES_PERSONNAGES_2026-11-23.md](CONTRAT_MODES_PERSONNAGES_2026-11-23.md).
