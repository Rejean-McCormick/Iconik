"""Tests sans génération payante : catalogue v4 et références d'identité isolées."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from io import BytesIO
from PIL import Image

import catalogue_diversite
import personnages_atelier as atelier


class DiversiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = Path(__file__).resolve().parents[1]
        sibling = work.parent / 'ekole-quebec' / 'personnages' / 'catalogue.json'
        if not sibling.is_file(): sibling = work / 'ekole-quebec' / 'personnages' / 'catalogue.json'
        cls.fixture = json.loads(sibling.read_text(encoding='utf8'))

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.base = Path(self.td.name) / 'Atelier-Images'
        self.base.mkdir()
        self.pack = Path(self.td.name) / 'ekole-quebec'
        (self.pack / 'personnages').mkdir(parents=True)
        (self.pack / 'pack.json').write_text(json.dumps({'personnages':'personnages/catalogue.json'}))
        self.data = copy.deepcopy(self.fixture)
        self.catfile = self.pack/'personnages'/'catalogue.json'
        self.catfile.write_text(json.dumps(self.data,ensure_ascii=False), encoding='utf8')

    def asset(self, id):
        return next(a for a in self.data['assets'] if a['id']==id)

    def test_catalogue_all_variants(self):
        _,_,cat=atelier.read_catalogue('', self.base)
        self.assertEqual(len(cat['assets']),3040)
        self.assertEqual(len(cat['compagnons']),380)
        inv=atelier.inventory('',self.base)
        self.assertEqual((inv['counts']['total'],inv['counts']['maitres'],inv['counts']['variantes'],inv['counts']['poses']), (3040,76,304,2660))
        self.assertEqual(len(inv['roles']),38)
        self.assertEqual(atelier._target_for(self.asset('role-bucheron-fille-autochtone'), cat),'role-bucheron-fille-autochtone')
        self.assertEqual(atelier._target_for(self.asset('compagnon-bucheron-fille-autochtone-pose-saluer'),cat),'role-bucheron-fille-autochtone')
        self.assertEqual(atelier._target_for(self.asset('compagnon-bucheron-autochtone-pose-saluer'),cat),'role-bucheron-autochtone')

    def test_preserves_published_history(self):
        historical = next(a for a in self.fixture['assets'] if a['id']=='role-bucheron')
        self.assertEqual(historical['id'],'role-bucheron')
        self.assertEqual(historical['origine'],'original')
        self.assertIn('role-bucheron-autochtone',{a['id'] for a in self.fixture['assets']})
        self.assertIn('role-bucheron-arabe',{a['id'] for a in self.fixture['assets']})
        self.assertNotEqual('autochtone','arabe')

    def test_original_reference_as_wardrobe_template_only(self):
        # The previously approved original master of the SAME gender is the
        # starting visual reference; it is NOT the new character's identity.
        atelier._atomic(atelier.reference_path(self.base,'role-bucheron-fille'), b'JPEG-TEMPLATE')
        p=atelier.preview_prompt('',self.base,'role-bucheron-fille-autochtone','')
        self.assertEqual(p['references'],['role-bucheron-fille'])
        self.assertIn('référence de TENUE',p['prompt'])
        self.assertIn('personnage autochtone contemporain',p['prompt'])
        other=atelier.preview_prompt('',self.base,'role-bucheron-fille-arabe','')
        self.assertIn('origine arabe',other['prompt'])
        self.assertNotIn('personnage autochtone contemporain',other['prompt'])

    def test_variant_neutral_reuses_original_master_without_extra_approval(self):
        pose='compagnon-bucheron-fille-autochtone-pose-saluer'
        self.assertTrue(atelier.preview_prompt('',self.base,pose,'')['master_required'])
        atelier._atomic(atelier.reference_path(self.base,'role-bucheron-fille'),b'OLD')
        self.assertTrue(atelier.preview_prompt('',self.base,pose,'')['master_required'])
        pic=Image.new('RGBA',(512,512),(0,0,0,0))
        pic.paste((180,80,55,255),(100,100,400,480))
        stream=BytesIO();pic.save(stream,'PNG')
        atelier._atomic(atelier.candidate_path(self.base,'role-bucheron-fille-autochtone'),stream.getvalue())
        with self.assertRaisesRegex(ValueError,'76 portraits originaux'):
            atelier.approve_master('',self.base,'role-bucheron-fille-autochtone')
        p=atelier.preview_prompt('',self.base,pose,'')
        self.assertFalse(p['master_required'])
        self.assertEqual(p['references'],['role-bucheron-fille-autochtone'])
        self.assertTrue(atelier.preview_prompt('',self.base,'compagnon-bucheron-fille-arabe-pose-saluer','')['master_required'])

    def test_role_prompt_shared_across_origins(self):
        atelier.save_prompt_edit('',self.base,'role-origamiste-fille-autochtone','role','Une seule grue en origami, deux mains.',False)
        for id in ['role-origamiste','role-origamiste-fille-autochtone','compagnon-origamiste-fille-arabe-pose-ecouter']:
            prompt=atelier.preview_prompt('',self.base,id,'')['prompt']
            self.assertIn('Une seule grue en origami, deux mains.',prompt)
            self.assertNotIn('feuille plate à plier',prompt)


if __name__ == '__main__': unittest.main()
