"""Vérification du détourage local gratuit sans appel payant en ligne."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
from types import SimpleNamespace
from PIL import Image
import personnages_atelier as atelier
import fournisseurs


def picture(fmt='WEBP', alpha=False):
    p=Image.new('RGBA' if alpha else 'RGB',(128,128), (150,90,40,255) if alpha else (150,90,40))
    if alpha:
        for x in range(0,20):
            for y in range(0,128):p.putpixel((x,y),(0,0,0,0))
    out=BytesIO();p.save(out,fmt);return out.getvalue()


class LocalCutoutTests(unittest.TestCase):
    def setUp(self):
        self.work=tempfile.TemporaryDirectory();self.addCleanup(self.work.cleanup)
        self.base=Path(self.work.name)
        self.role={'id':'role-fermier','type':'role','role_id':'fermier','pose':'neutre',
                   'fichier':'images/roles/fermier.png','alt':'Fermier','statut':'a_generer'}
        self.cat={'format':'ekole.personnages/1','compagnons':[],'assets':[self.role]}

    def test_local_preflight_blocks_all_replicate_calls_if_unavailable(self):
        with patch.object(atelier,'local_cutout_session',side_effect=ValueError('Rembg indisponible')), \
             patch.object(fournisseurs,'replicate_image') as remote:
            with self.assertRaisesRegex(ValueError,'Rembg indisponible'):
                atelier.generate_one(self.base,self.role,self.cat,'','dummy',background='local')
            remote.assert_not_called()

    def test_local_cutout_never_calls_paid_bria_and_saves_candidate(self):
        mock_rembg=SimpleNamespace(remove=lambda raw,session: picture('PNG',alpha=True))
        with patch.dict(sys.modules,{'rembg':mock_rembg}), \
             patch.object(atelier,'local_cutout_session',return_value=object()), \
             patch.object(fournisseurs,'replicate_image',return_value=(picture(), 'https://replicate.delivery/fake.webp')), \
             patch.object(fournisseurs,'replicate_remove_background') as bria:
            result=atelier.generate_one(self.base,self.role,self.cat,'','dummy',background='local')
            bria.assert_not_called()
            self.assertTrue(atelier.candidate_path(self.base,'role-fermier').is_file())
            self.assertEqual(Image.open(BytesIO(result)).size,(512,512))
            metadata=json.loads((self.base/'donnees/personnages/candidats/role-fermier.json').read_text())
            self.assertEqual(metadata['background_method'],'local')

    def test_redetourer_uses_existing_webp_without_regeneration(self):
        f=atelier.raw_path_for(self.base,'role-fermier');f.parent.mkdir(parents=True)
        f.write_bytes(picture())
        with patch.object(atelier,'remove_background',return_value=picture('PNG',alpha=True)) as remove, \
             patch.object(atelier,'local_cutout_session',return_value=object()), \
             patch.object(fournisseurs,'replicate_image') as paid:
            atelier.redetourer(self.base,self.role,method='local')
            paid.assert_not_called()
            self.assertEqual(remove.call_args.args[2],'local')
            self.assertTrue(atelier.candidate_path(self.base,'role-fermier').is_file())

    def test_bria_requires_explicit_selection_and_token(self):
        with self.assertRaisesRegex(ValueError,'Jeton Replicate requis'):
            atelier.remove_background(b'dummy','',method='bria')
        with patch.object(fournisseurs,'replicate_remove_background',return_value=b'PNG') as remote:
            self.assertEqual(atelier.remove_background(b'raw','secret',method='bria'), b'PNG')
            remote.assert_called_once()

if __name__=='__main__':unittest.main()
