# Modes Personnages — contrat local au 23 novembre 2026

## Frontière

- **`libre` (défaut)** : 38 rôles × 8 poses, 304 illustrations indépendantes (`libre-*`). Pas de portrait maître requis. Aucun envoi de référence visuelle; revue humaine avant toute publication.
- **`maitres` (explicite)** : catalogue `ekole.personnages/4` de **3 040 ressources suivies**, 380 compagnons et 76 maîtres originaux, avec variantes et poses. Les références doivent être présentes et approuvées selon les règles du moteur.
- Le catalogue est lu depuis le dépôt frère `ekole-quebec`; **aucun fichier approuvé n'est régénéré ni publié** par cette mise à jour.

## Contrat HTTP (serveur local)

L'API utilise `mode=libre` si `mode` n'est pas fourni. Une requête d'édition d'identité suivie doit spécifier `mode=maitres`. Exemple local, sans réseau externe ni coût :

```json
{
  "root": "C:\\mycode\\Ekole\\ekole-quebec",
  "mode": "maitres",
  "id": "role-bucheron",
  "style": ""
}
```

Appliquer explicitement ce champ à `/api/personnages/prompt-editeur`, `/api/personnages/prompt-enregistrer` et `/api/personnages/prompt`. Les autres endpoints conservent leurs contrôles de sécurité et d'approbation. Il n'y a pas de rétrocompatibilité implicite confirmée pour les anciens clients qui omettent le mode.

## Conditions de test

```powershell
cd C:\mycode\Ekole\Atelier-Images
python -m unittest discover -s tests -v
```

Les tests d'intégration du catalogue doivent trouver `C:\mycode\Ekole\ekole-quebec\personnages\catalogue.json`. Le test d'installation automatique du style utilise une **image purement synthétique en dossier temporaire**, qui ne remplace pas `assets/style-ekole-fermier.png` dans la livraison. La présence de cette image approuvée doit toujours être vérifiée séparément sur Windows. Les services Replicate, Cloudflare et autres moteurs facturables ne sont pas contactés par les tests unitaires.
