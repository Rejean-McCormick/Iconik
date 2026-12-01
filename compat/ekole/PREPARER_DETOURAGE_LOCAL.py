"""Prépare le détourage open source Rembg AVANT les appels payants Replicate."""
from __future__ import annotations
import sys
from personnages_atelier import ensure_background_method, REMBG_MODEL

if __name__ == '__main__':
    print('Chargement du détourage local Rembg :', REMBG_MODEL)
    print('Au premier lancement, des poids du modèle peuvent être téléchargés.')
    try:
        ensure_background_method('local')
    except ValueError as exc:
        print('ERREUR :', exc)
        sys.exit(1)
    print('OK : moteur local prêt. Aucun crédit Replicate utilisé.')
