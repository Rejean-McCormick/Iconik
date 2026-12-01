"""Essais hors réseau de l'extension Atelier Personnages.

Exécution : py -3 -m unittest discover -s tests -v
"""
import base64
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

import personnages_atelier as avatars
import fournisseurs


def image_bytes(format='PNG', transparent=False):
    image = Image.new('RGBA' if transparent else 'RGB', (100, 100), (250, 245, 239, 0) if transparent else (250, 245, 239))
    if transparent:
        for y in range(20, 80):
            for x in range(30, 70):
                image.putpixel((x, y), (20, 95, 130, 255))
    stream = BytesIO()
    image.save(stream, format=format)
    return stream.getvalue()


class CharacterAtelierTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name) / 'Atelier-Images'
        self.base.mkdir()
        self.root = self.base.parent / 'ekole-quebec'
        (self.root / 'personnages').mkdir(parents=True)
        self.cat = {
            'format': 'ekole.personnages/1',
            'compagnons': [{'id': 'mila', 'nom': 'Mila'}],
            'assets': [
                {'id': 'compagnon-mila-pose-saluer', 'type': 'compagnon', 'personnage': 'mila',
                 'annee': None, 'pose': 'saluer', 'alt': 'Mila qui salue',
                 'fichier': 'images/compagnons/mila/pose-saluer.png', 'statut': 'a_generer'},
                {'id': 'role-photographe', 'type': 'role', 'role_id': 'photographe',
                 'alt': 'Un photographe', 'fichier': 'images/roles/photographe.png',
                 'statut': 'a_generer'},
            ]
        }
        (self.root / 'pack.json').write_text(json.dumps({'personnages': 'personnages/catalogue.json'}), encoding='utf-8')
        self.catalogue_path = self.root / 'personnages' / 'catalogue.json'
        self.catalogue_path.write_text(json.dumps(self.cat), encoding='utf-8')

    def test_inventory_finds_catalogue_and_slots(self):
        result = avatars.inventory('', self.base)
        self.assertEqual({k: result['counts'][k] for k in ('total', 'candidats', 'publies')}, {'total': 2, 'candidats': 0, 'publies': 0})
        self.assertIn('compagnon-mila', {target['id'] for target in result['targets']})
        self.assertIn('role-photographe', {target['id'] for target in result['targets']})
        self.assertIn('style', {target['id'] for target in result['targets']})

    def test_rejects_path_traversal_and_duplicate_ids(self):
        data = self.cat.copy()
        data['assets'] = [dict(self.cat['assets'][0], fichier='images/../../outside.png')]
        self.catalogue_path.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(ValueError):
            avatars.read_catalogue('', self.base)
        data['assets'] = [self.cat['assets'][0], self.cat['assets'][0]]
        self.catalogue_path.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(ValueError):
            avatars.read_catalogue('', self.base)

    def test_save_identity_reference_and_fallback(self):
        encoded = base64.b64encode(image_bytes()).decode('ascii')
        avatars.save_reference('', self.base, 'compagnon-mila', encoded)
        reference, target = avatars._reference(self.base, self.cat['assets'][0])
        self.assertTrue(reference.startswith(b'\xff\xd8'))
        self.assertEqual(target, 'compagnon-mila')
        with self.assertRaises(ValueError):
            avatars.save_reference('', self.base, 'role-inexistant', encoded)

    def test_normalize_requires_alpha_and_returns_square_png(self):
        with self.assertRaises(ValueError):
            avatars.normalize_png(image_bytes())
        candidate = avatars.normalize_png(image_bytes(transparent=True))
        with Image.open(BytesIO(candidate)) as image:
            self.assertEqual(image.size, (512, 512))
            self.assertEqual(image.mode, 'RGBA')
            self.assertEqual(image.getchannel('A').getextrema(), (0, 255))

    def test_generation_uses_reference_then_detours_and_stages(self):
        avatars.save_reference('', self.base, 'style', base64.b64encode(image_bytes()).decode())
        raw = image_bytes(format='WEBP')
        cut = image_bytes(transparent=True)
        with patch.object(fournisseurs, 'replicate_image', return_value=(raw, 'https://replicate.delivery/test.webp')) as generating, \
             patch.object(fournisseurs, 'replicate_remove_background', return_value=cut) as cutting:
            avatars.generate_one(self.base, self.cat['assets'][1], self.cat,
                                 avatars.DEFAULT_STYLE, 'jeton-test', 'replicate-pro', background='bria')
            self.assertEqual(generating.call_args.kwargs['aspect_ratio'], '1:1')
            self.assertIsNotNone(generating.call_args.args[3])
            cutting.assert_called_once_with('jeton-test', raw, image_url='https://replicate.delivery/test.webp')
        self.assertTrue(avatars.candidate_path(self.base, 'role-photographe').is_file())
        self.assertFalse((self.root / 'personnages/images/roles/photographe.png').exists())
        self.assertEqual(json.loads(self.catalogue_path.read_text())['assets'][1]['statut'], 'a_generer')

    def test_publish_valid_candidate_with_backup_and_sha(self):
        key = 'role-photographe'
        png = avatars.normalize_png(image_bytes(transparent=True))
        avatars._atomic(avatars.candidate_path(self.base, key), png)
        result = avatars.publish('', self.base, [key])
        self.assertEqual(result['published'], 1)
        self.assertTrue(Path(result['backup']).exists())
        saved = json.loads(self.catalogue_path.read_text())
        role = saved['assets'][1]
        self.assertEqual(role['statut'], 'pret')
        self.assertTrue(role['sha256'].startswith('sha256:'))
        self.assertEqual((self.root / 'personnages' / role['fichier']).read_bytes(), png)
        self.assertEqual(json.loads(Path(result['backup']).read_text())['assets'][1]['statut'], 'a_generer')

    def test_publish_rejects_opaque_png_and_does_not_change_pack(self):
        key = 'role-photographe'
        avatars._atomic(avatars.candidate_path(self.base, key), image_bytes())
        before = self.catalogue_path.read_bytes()
        with self.assertRaises(ValueError):
            avatars.publish('', self.base, [key])
        self.assertEqual(self.catalogue_path.read_bytes(), before)
        self.assertFalse((self.root / 'personnages' / 'sauvegardes').exists())

    def test_role_prompts_and_pose(self):
        role = avatars.prompt(self.cat['assets'][1], self.cat, '', False)
        self.assertIn('appareil photo', role)
        self.assertIn('sans texte', role)
        companion = avatars.prompt(self.cat['assets'][0], self.cat, '', True)
        self.assertIn('salue', companion)
        self.assertIn('STRICTEMENT', companion)


if __name__ == '__main__':
    unittest.main()
