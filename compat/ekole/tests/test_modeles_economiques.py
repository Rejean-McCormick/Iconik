"""Aucun appel payant : régression choix automatique des moteurs par phase."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import personnages_atelier as avatars
import fournisseurs
from prompts_personnages import POSES


def transparent_png():
    img=Image.new('RGBA',(512,512),(0,0,0,0))
    for x in range(120,390):
        for y in range(55,450):
            img.putpixel((x,y),(210,75,75,255))
    out=BytesIO();img.save(out,'PNG');return out.getvalue()


class AutoModelTests(unittest.TestCase):
    def setUp(self):
        self.work=tempfile.TemporaryDirectory();self.addCleanup(self.work.cleanup)
        root=Path(self.work.name)
        self.base=root/'Atelier-Images';self.base.mkdir()
        self.pack=root/'ekole-quebec';(self.pack/'personnages').mkdir(parents=True)
        (self.pack/'pack.json').write_text(json.dumps({'personnages':'personnages/catalogue.json'}))
        self.master={'id':'role-fermier','type':'role','role_id':'fermier','presentation':'garcon',
                     'pose':'neutre','fichier':'images/roles/fermier.png','alt':'Fermier','statut':'a_generer'}
        self.pose={'id':'compagnon-fermier-pose-saluer','type':'compagnon','personnage':'fermier',
                   'role_id':'fermier','presentation':'garcon','pose':'saluer',
                   'fichier':'images/compagnons/fermier/pose-saluer.png','alt':'Fermier saluer','statut':'a_generer'}
        self.cat={'format':'ekole.personnages/3','poses':list(POSES),'presentations':['garcon','fille'],
                  'compagnons':[], 'assets':[]}
        for presentation in ['garcon','fille']:
            pid='fermier' if presentation=='garcon' else 'fermier-fille'
            self.cat['compagnons'].append({'id':pid,'role_id':'fermier','presentation':presentation,
                                           'nom':'Fermier','poses':list(POSES)})
            self.cat['assets'].append({'id':'role-'+pid,'type':'role','role_id':'fermier',
                  'presentation':presentation,'pose':'neutre','fichier':f'images/roles/{pid}.png',
                  'alt':pid,'statut':'a_generer'})
            for pose in list(POSES)[1:]:
                self.cat['assets'].append({'id':f'compagnon-{pid}-pose-{pose}','type':'compagnon',
                  'personnage':pid,'role_id':'fermier','presentation':presentation,'pose':pose,
                  'fichier':f'images/compagnons/{pid}/pose-{pose}.png',
                  'alt':pid+'-'+pose,'statut':'a_generer'})
        (self.pack/'personnages'/'catalogue.json').write_text(json.dumps(self.cat))

    def test_model_policy_by_phase(self):
        self.assertEqual(avatars.chosen_engine('auto-4b',self.master),'replicate-pro')
        self.assertEqual(avatars.chosen_engine('auto-4b',self.pose),'replicate-klein-4b')
        self.assertEqual(avatars.chosen_engine('auto-9b',self.pose),'replicate-klein-9b')
        self.assertEqual(avatars.chosen_engine('replicate-pro',self.pose),'replicate-pro')
        with self.assertRaises(ValueError):avatars.chosen_engine('other',self.pose)

    def test_generation_uses_correct_engine_and_keeps_references(self):
        with patch.object(fournisseurs,'replicate_image',return_value=(b'RAW','https://replicate.delivery/fake.webp')) as call, \
             patch.object(fournisseurs,'replicate_remove_background',return_value=transparent_png()):
            avatars.generate_one(self.base,self.master,self.cat,'','test-token',engine='auto-4b',background='bria')
            self.assertEqual(call.call_args.args[0],'replicate-pro')
            meta=json.loads((self.base/'donnees/personnages/candidats/role-fermier.json').read_text())
            self.assertEqual(meta['engine'],'replicate-pro')
            self.assertEqual(meta['selection_mode'],'auto-4b')
        # Master is not automatically approved: the user must review it.
        with self.assertRaisesRegex(ValueError,'sans portrait maître'):
            avatars.generate_one(self.base,self.pose,self.cat,'','test-token',engine='auto-4b',background='bria')
        avatars.approve_master('',self.base,'role-fermier')
        # Style factice limité au dossier de test, pour valider deux références.
        avatars._atomic(avatars.reference_path(self.base,'style'), transparent_png())
        with patch.object(fournisseurs,'replicate_image',return_value=(b'RAW2','https://replicate.delivery/fake.webp')) as call, \
             patch.object(fournisseurs,'replicate_remove_background',return_value=transparent_png()):
            avatars.generate_one(self.base,self.pose,self.cat,'','test-token',engine='auto-4b',background='bria')
            self.assertEqual(call.call_args.args[0],'replicate-klein-4b')
            self.assertEqual(len(call.call_args.args[3]),2)
            meta=json.loads((self.base/'donnees/personnages/candidats/compagnon-fermier-pose-saluer.json').read_text())
            self.assertEqual(meta['engine'],'replicate-klein-4b')
            self.assertEqual(meta['references'],['role-fermier','style'])

if __name__=='__main__':unittest.main()
