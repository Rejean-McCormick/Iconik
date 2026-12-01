"""Tests du flux maître -> sept poses -> publication, sans API facturée."""
import base64
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

import personnages_atelier as atelier
import fournisseurs
from prompts_personnages import ROLE_BRIEFS, POSES


def image_bytes(kind='PNG', transparency=False):
    img=Image.new('RGBA' if transparency else 'RGB',(96,96),(246,243,234,0) if transparency else (246,243,234))
    if transparency:
        for x in range(30,66):
            for y in range(20,85):img.putpixel((x,y),(40,80,110,255))
    out=BytesIO();img.save(out,kind);return out.getvalue()


class TestV3(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.base=root/'Atelier-Images';self.base.mkdir()
        self.qc=root/'ekole-quebec';(self.qc/'personnages').mkdir(parents=True)
        poses=list(POSES)
        c={'id':'photographe','nom':'Photographe','role_id':'photographe','sigle':'P','poses':poses}
        self.assets=[{'id':'role-photographe','role_id':'photographe','pose':'neutre','type':'role',
                      'fichier':'images/roles/photographe.png','alt':'Photographe neutre','statut':'a_generer'}]
        for pose in poses[1:]:
            self.assets.append({'id':f'compagnon-photographe-pose-{pose}','role_id':'photographe','personnage':'photographe',
                'pose':pose,'type':'compagnon', 'fichier':f'images/compagnons/photographe/pose-{pose}.png',
                'alt':f'Photographe {pose}','statut':'a_generer'})
        self.cat={'format':'ekole.personnages/2','poses':poses,'compagnons':[c], 'assets':self.assets}
        (self.qc/'pack.json').write_text(json.dumps({'personnages':'personnages/catalogue.json'}))
        self.cpath=self.qc/'personnages/catalogue.json';self.cpath.write_text(json.dumps(self.cat))

    def test_inventory_8_and_prompt_has_pose_instruction(self):
        inv=atelier.inventory('',self.base)
        self.assertEqual((inv['counts']['maitres'], inv['counts']['poses']), (1,7))
        self.assertIn('role-photographe', [a['id'] for a in inv['assets']])
        self.assertEqual(len(ROLE_BRIEFS),38)
        for pose in POSES:
            a=self.assets[0] if pose=='neutre' else next(a for a in self.assets if a['pose']==pose)
            prompt=atelier.preview_prompt('',self.base,a['id'],'')
            self.assertIn('POSE '+pose.upper(),prompt['prompt'])
            self.assertIn('appareil photo',prompt['prompt'])
            self.assertEqual(prompt['master_required'],pose!='neutre')

    def test_pose_requires_approved_master_and_shared_reference(self):
        pose=self.assets[1]
        with self.assertRaisesRegex(ValueError,'sans portrait maître'):
            atelier.generate_one(self.base,pose,self.cat,'','jeton-exemple',background='bria')
        normalized=atelier.normalize_png(image_bytes(transparency=True))
        atelier._atomic(atelier.candidate_path(self.base,'role-photographe'),normalized)
        result=atelier.approve_master('',self.base,'role-photographe')
        self.assertTrue(result['saved'])
        self.assertTrue(atelier.reference_path(self.base,'role-photographe').is_file())
        prompt=atelier.preview_prompt('',self.base,pose['id'],'')
        self.assertFalse(prompt['master_required'])
        self.assertEqual(prompt['references'],['role-photographe'])  # aucun style importé ici
        with patch.object(fournisseurs,'replicate_image',return_value=(image_bytes('WEBP'), 'https://replicate.delivery/example.webp')) as generate,\
             patch.object(fournisseurs,'replicate_remove_background',return_value=image_bytes(transparency=True)) as cut:
            atelier.generate_one(self.base,pose,self.cat,'','jeton-exemple',background='bria')
            self.assertTrue(generate.called)
            self.assertEqual(generate.call_args.kwargs['aspect_ratio'],'1:1')
            self.assertIsNotNone(generate.call_args.args[3])
            cut.assert_called_once()
        self.assertTrue(atelier.candidate_path(self.base,pose['id']).is_file())
        self.assertEqual(json.loads(self.cpath.read_text())['assets'][1]['statut'],'a_generer')
        result=atelier.publish('',self.base,[pose['id']])
        self.assertEqual(result['published'],1)
        self.assertTrue((self.qc/'personnages'/pose['fichier']).is_file())
        self.assertTrue(json.loads(self.cpath.read_text())['assets'][1]['sha256'].startswith('sha256:'))

    def test_global_style_included_automatically_and_never_overwrites_custom(self):
        style = atelier.reference_path(self.base, 'style')
        self.assertFalse(style.exists())
        # Image synthétique créée en mémoire pour les tests uniquement :
        # ne remplace PAS l'illustration de style approuvée absente du SmartDump.
        source = Path(self.tmp.name) / 'fixture-style.png'
        source.write_bytes(image_bytes(transparency=True))
        with patch.object(atelier, 'BUNDLED_STYLE', source):
            info = atelier.inventory('', self.base)
            self.assertTrue(info['style_installed'])
            self.assertTrue(style.read_bytes().startswith(b'\xff\xd8'))
            self.assertIn('style', atelier.preview_prompt('', self.base, 'role-photographe', '')['references'])
            custom = b'CUSTOM-REFERENCE-PRESERVED'
            style.write_bytes(custom)
            info = atelier.inventory('', self.base)
            self.assertFalse(info['style_installed'])
            self.assertEqual(style.read_bytes(), custom)

    def test_approval_restricted_to_neutral_and_invalid_candidates(self):
        with self.assertRaisesRegex(ValueError,'portrait neutre'):
            atelier.approve_master('',self.base,self.assets[1]['id'])
        with self.assertRaisesRegex(ValueError,'absent'):
            atelier.approve_master('',self.base,'role-photographe')

if __name__=='__main__':unittest.main()
