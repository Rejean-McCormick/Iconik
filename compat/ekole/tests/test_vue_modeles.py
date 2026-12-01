"""Vue modèles : l’inventaire doit distinguer le candidat PNG du maître JPEG approuvé."""
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
import personnages_atelier as atelier

class VueModelesTests(unittest.TestCase):
    def test_jpeg_maitre_disponible_sans_candidat(self):
        with tempfile.TemporaryDirectory() as dir:
            base=Path(dir)/'Atelier-Images';base.mkdir()
            target=atelier.reference_path(base,'role-bucheron')
            target.parent.mkdir(parents=True)
            target.write_bytes(b'jpeg-de-test')
            data={'assets':[{'id':'role-bucheron','role_id':'bucheron','type':'role','pose':'neutre',
                   'presentation':'garcon','origine':'original','statut':'a_generer','alt':'Bûcheron'}],
                  'compagnons':[{'id':'bucheron','nom':'Bûcheron','role_id':'bucheron'}],
                  'format':'ekole.personnages/4'}
            with patch.object(atelier,'read_catalogue',return_value=(None,None,data)), \
                 patch.object(atelier,'ensure_style_reference',return_value=False), \
                 patch.object(atelier,'_targets',return_value=['role-bucheron']):
                result=atelier.inventory('',base)
            row=result['assets'][0]
            self.assertTrue(row['master_ready'])
            self.assertFalse(row['candidate'])
            self.assertIsNone(row['preview'])
            self.assertEqual(row['master_preview'],'/api/personnages/modele/role-bucheron')

    def test_candidat_sans_approbation_non_modele(self):
        with tempfile.TemporaryDirectory() as dir:
            base=Path(dir)/'Atelier-Images';base.mkdir()
            file=atelier.candidate_path(base,'role-origamiste');file.parent.mkdir(parents=True)
            file.write_bytes(b'candidat-de-test')
            data={'assets':[{'id':'role-origamiste','role_id':'origamiste','type':'role','pose':'neutre',
                   'presentation':'garcon','origine':'original','statut':'a_generer','alt':'Origamiste'}],
                  'compagnons':[{'id':'origamiste','nom':'Origamiste','role_id':'origamiste'}],
                  'format':'ekole.personnages/4'}
            with patch.object(atelier,'read_catalogue',return_value=(None,None,data)), \
                 patch.object(atelier,'ensure_style_reference',return_value=False), \
                 patch.object(atelier,'_targets',return_value=['role-origamiste']):
                result=atelier.inventory('',base)
            row=result['assets'][0]
            self.assertFalse(row['master_ready'])
            self.assertTrue(row['candidate'])
            self.assertIsNone(row['master_preview'])
            self.assertEqual(row['preview'],'/api/personnages/apercu/role-origamiste')

    def test_route_http_modele_sert_le_jpeg_mais_pas_un_candidat(self):
        import atelier as site
        with tempfile.TemporaryDirectory() as dir:
            base=Path(dir)
            target=atelier.reference_path(base,'role-bucheron')
            target.parent.mkdir(parents=True);target.write_bytes(b'JE_SUIS_LE_JPEG_MAITRE')
            atelier.candidate_path(base,'role-bucheron').parent.mkdir(parents=True)
            atelier.candidate_path(base,'role-bucheron').write_bytes(b'CANDIDAT_A_NE_PAS_SERVIR')
            class FakeHandler:
                path='/api/personnages/modele/role-bucheron'
                result=None
                def local(self):return True
                def send(self,*args):self.result=args
                def json(self,*args):self.result=args
            with patch.object(site,'BASE',base):
                fake=FakeHandler()
                site.Handler.do_GET(fake)
                self.assertEqual(fake.result,(200,'image/jpeg',b'JE_SUIS_LE_JPEG_MAITRE'))
                fake.path='/api/personnages/modele/role-inconnu'
                site.Handler.do_GET(fake)
                self.assertEqual(fake.result[0],404)

if __name__=='__main__':unittest.main()
