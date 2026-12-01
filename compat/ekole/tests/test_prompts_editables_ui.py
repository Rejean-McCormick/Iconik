"""Tests de l'édition persistante, isolée des appels Replicate."""
import json
from io import BytesIO
from http.server import ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch
from urllib.request import Request, urlopen
from PIL import Image
import atelier as server
import fournisseurs
from pathlib import Path
import tempfile
import unittest

import personnages_atelier as avatars
import prompts_editables
from prompts_personnages import build_prompt, ROLE_BRIEFS


class EditeurPromptsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = Path(__file__).resolve().parents[2] / 'ekole-quebec' / 'personnages' / 'catalogue.json'
        if not src.is_file():
            src = Path(__file__).resolve().parent / 'fixtures' / 'catalogue_38x2x8.json'
        cls.catalogue = json.loads(src.read_text(encoding='utf-8'))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name) / 'Atelier-Images'
        self.base.mkdir()
        self.pack = Path(self.temp.name) / 'ekole-quebec'
        (self.pack / 'personnages').mkdir(parents=True)
        (self.pack / 'pack.json').write_text(json.dumps({'personnages':'personnages/catalogue.json'}), encoding='utf-8')
        (self.pack / 'personnages' / 'catalogue.json').write_text(json.dumps(self.catalogue), encoding='utf-8')
        self.male = next(a for a in self.catalogue['assets'] if a['id'] == 'role-bucheron')
        self.female = next(a for a in self.catalogue['assets'] if a['id'] == 'role-bucheron-fille')
        self.pose = next(a for a in self.catalogue['assets'] if a['id'] == 'compagnon-bucheron-fille-pose-saluer')

    def prompt(self, asset):
        return avatars.preview_prompt(str(self.pack), self.base, asset['id'], '')['prompt']

    def test_role_saved_for_both_versions_and_all_poses(self):
        self.assertIn('une seule hache de bûcheron', self.prompt(self.male))
        phrase = 'Bûcheron avec une hache de travail visible tenue vers le sol, sans scie, égouine ni tronçonneuse.'
        avatars.save_prompt_edit(str(self.pack),self.base,self.male['id'],'role',phrase)
        for asset in (self.male,self.female,self.pose):
            result = self.prompt(asset)
            self.assertIn('une hache de travail',result)
            self.assertNotIn('scie manuelle rangée',result)
        info = avatars.editable_prompt(str(self.pack),self.base,self.female['id'],'')
        self.assertEqual(info['role_text'],phrase)
        self.assertTrue(info['role_modified'])
        self.assertFalse(info['image_modified'])
        self.assertTrue((self.base/'donnees/personnages/prompts_personnalises.json').is_file())

    def test_per_image_override_priority_and_reset(self):
        avatars.save_prompt_edit(str(self.pack), self.base, self.male['id'], 'role', 'Hache courte, tête visible, manche en bois.')
        exact = 'UNIQUE POUR GARÇON - prompt image plein pied précis.'
        avatars.save_prompt_edit(str(self.pack), self.base, self.male['id'], 'image', exact)
        self.assertEqual(self.prompt(self.male), exact)
        self.assertIn('Hache courte',self.prompt(self.female))
        avatars.save_prompt_edit(str(self.pack), self.base, self.male['id'], 'image', reset=True)
        self.assertIn('Hache courte',self.prompt(self.male))
        avatars.save_prompt_edit(str(self.pack), self.base, self.male['id'], 'role', reset=True)
        self.assertIn('une seule hache de bûcheron',self.prompt(self.female))
        self.assertTrue(list((self.base/'donnees/personnages/historique-prompts').glob('*.json')))

    def test_invalid_inputs_do_not_change_file(self):
        avatars.save_prompt_edit(str(self.pack),self.base,self.male['id'],'role','Hache.')
        path = self.base/'donnees/personnages/prompts_personnalises.json'
        before = path.read_bytes()
        for scope, text in [('role',''),('role','X'*1900),('image','Y'*10001),('unknown','Bonjour')]:
            with self.subTest(scope=scope, size=len(text)), self.assertRaises(ValueError):
                avatars.save_prompt_edit(str(self.pack),self.base,self.male['id'],scope,text)
        self.assertEqual(before,path.read_bytes())
        with self.assertRaises(ValueError):
            avatars.save_prompt_edit(str(self.pack),self.base,'role-unknown','role','Test')

    def test_generation_sends_saved_prompt_to_replicate(self):
        phrase = 'Bûcheron avec une hache tenue vers le sol; aucune scie.'
        avatars.save_prompt_edit(str(self.pack),self.base,self.male['id'],'role',phrase)
        image = Image.new('RGBA',(80,80),(0,0,0,0))
        for x in range(20,60):
            for y in range(20,60): image.putpixel((x,y),(100,30,40,255))
        output=BytesIO();image.save(output,'PNG')
        with patch.object(fournisseurs,'replicate_image',return_value=(b'WEBP-DUMMY','https://replicate.delivery/dummy.webp')) as api, \
             patch.object(avatars,'ensure_background_method',return_value=None), \
             patch.object(avatars,'remove_background',return_value=output.getvalue()):
            avatars.generate_one(self.base,self.male,self.catalogue,'','jeton-test',background='local')
        sent = api.call_args.args[2]
        self.assertIn('avec une hache tenue vers le sol',sent)
        self.assertNotIn('scie manuelle rangée',sent)
        self.assertEqual((self.base/'donnees/personnages/candidats/role-bucheron.prompt.txt').read_text(encoding='utf-8'),sent)

    def test_http_editor_endpoint_round_trip(self):
        with patch.object(server,'BASE',self.base):
            httpd = ThreadingHTTPServer(('127.0.0.1', 0),server.Handler)
            worker=Thread(target=httpd.serve_forever,daemon=True)
            worker.start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)
            origin=f'http://127.0.0.1:{httpd.server_port}'
            def call(endpoint,**data):
                payload=json.dumps({'root':str(self.pack),'mode':'maitres',**data}).encode('utf-8')
                req=Request(origin+'/api/personnages/'+endpoint,data=payload,
                    headers={'Origin':origin,'X-Atelier-Session':server.SESSION,'Content-Type':'application/json'})
                with urlopen(req,timeout=3) as reply:
                    return json.load(reply)
            initial=call('prompt-editeur',id=self.male['id'],style='')
            self.assertIn('une seule hache de bûcheron',initial['role_text'])
            call('prompt-enregistrer',id=self.male['id'],scope='role',text='Bûcheron avec hache, sans scie.')
            updated=call('prompt',id=self.female['id'],style='')
            self.assertIn('avec hache',updated['prompt'])
            call('prompt-enregistrer',id=self.male['id'],scope='role',reset=True)
            self.assertIn('une seule hache de bûcheron',call('prompt',id=self.male['id'],style='')['prompt'])

    def test_no_change_to_png_and_catalogue(self):
        candidate = avatars.candidate_path(self.base,self.male['id'])
        candidate.parent.mkdir(parents=True)
        candidate.write_bytes(b'KEEP IMAGE')
        cat_path = self.pack/'personnages/catalogue.json'
        original = cat_path.read_bytes()
        avatars.save_prompt_edit(str(self.pack),self.base,self.male['id'],'role','Hache au repos.')
        self.assertEqual(candidate.read_bytes(),b'KEEP IMAGE')
        self.assertEqual(cat_path.read_bytes(), original)


if __name__=='__main__':
    unittest.main()
