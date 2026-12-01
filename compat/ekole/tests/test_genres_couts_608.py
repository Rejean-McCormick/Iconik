"""Régression v3 : deux maîtres indépendants, 8 poses chacun, aucune API externe."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import personnages_atelier as atelier
import fournisseurs
from prompts_personnages import POSES


def rgba_png():
    im=Image.new('RGBA',(512,512),(0,0,0,0))
    for x in range(130,390):
        for y in range(60,480): im.putpixel((x,y),(80,100,160,255))
    out=BytesIO();im.save(out,'PNG');return out.getvalue()


class DeuxGenresTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.base=root/'Atelier-Images';self.base.mkdir()
        self.pack=root/'ekole-quebec';folder=self.pack/'personnages';folder.mkdir(parents=True)
        (self.pack/'pack.json').write_text(json.dumps({'personnages':'personnages/catalogue.json'}))
        poses=list(POSES)
        self.cat={'format':'ekole.personnages/3','poses':poses,'presentations':['garcon','fille'],
                  'compagnons':[], 'assets':[]}
        for g in ['garcon','fille']:
            cid='photographe'+('-fille' if g=='fille' else '')
            self.cat['compagnons'].append({'id':cid,'nom':'Photographe ('+g+')','role_id':'photographe',
                'presentation':g,'sigle':'P','poses':poses})
            self.cat['assets'].append({'id':'role-'+cid,'type':'role','role_id':'photographe',
                'presentation':g,'pose':'neutre','fichier':'images/roles/'+cid+'.png',
                'alt':cid,'statut':'a_generer'})
            for pose in poses[1:]:
                self.cat['assets'].append({'id':f'compagnon-{cid}-pose-{pose}',
                  'type':'compagnon','personnage':cid,'role_id':'photographe','presentation':g,
                  'pose':pose,'fichier':f'images/compagnons/{cid}/pose-{pose}.png',
                  'alt':cid+'-'+pose,'statut':'a_generer'})
        self.file=folder/'catalogue.json';self.file.write_text(json.dumps(self.cat),encoding='utf-8')
        # Référence de style synthétique de test, sans actif de production.
        atelier._atomic(atelier.reference_path(self.base,'style'), rgba_png())

    def test_16_assets_and_distinct_prompts(self):
        data=atelier.inventory('',self.base)
        self.assertEqual((data['counts']['total'],data['counts']['maitres'],data['counts']['poses']),(16,2,14))
        boy=atelier.preview_prompt('',self.base,'role-photographe','')
        girl=atelier.preview_prompt('',self.base,'role-photographe-fille','')
        self.assertIn('masculine (garçon)',boy['prompt'])
        self.assertIn('féminine (fille)',girl['prompt'])
        self.assertEqual(boy['references'],['style'])
        self.assertEqual(girl['references'],['style'])
        self.assertTrue(atelier.preview_prompt('',self.base,'compagnon-photographe-fille-pose-presenter','')['master_required'])

    def test_master_boy_does_not_unlock_girl_and_references_separated(self):
        boy='role-photographe';girl='role-photographe-fille'
        atelier._atomic(atelier.candidate_path(self.base,boy),rgba_png())
        atelier.approve_master('',self.base,boy)
        boypose='compagnon-photographe-pose-ecouter';girlpose='compagnon-photographe-fille-pose-ecouter'
        self.assertEqual(atelier.preview_prompt('',self.base,boypose,'')['references'],[boy,'style'])
        self.assertTrue(atelier.preview_prompt('',self.base,girlpose,'')['master_required'])
        with self.assertRaisesRegex(ValueError,'sans portrait maître'):
            atelier.generate_one(self.base,next(a for a in self.cat['assets'] if a['id']==girlpose),self.cat,'','not-a-token',background='bria')
        atelier._atomic(atelier.candidate_path(self.base,girl),rgba_png())
        atelier.approve_master('',self.base,girl)
        self.assertEqual(atelier.preview_prompt('',self.base,girlpose,'')['references'],[girl,'style'])
        with patch.object(fournisseurs,'replicate_image',return_value=(b'RAW','https://replicate.delivery/example.webp')) as call,\
             patch.object(fournisseurs,'replicate_remove_background',return_value=rgba_png()):
            girlasset=next(a for a in self.cat['assets'] if a['id']==girlpose)
            atelier.generate_one(self.base,girlasset,self.cat,'','not-a-token',background='bria')
            self.assertEqual(len(call.call_args.args[3]),2)
        self.assertTrue(atelier.candidate_path(self.base,girlpose).is_file())
        self.assertEqual(next(a for a in self.cat['assets'] if a['id']==girlpose)['statut'],'a_generer')


if __name__=='__main__':unittest.main()
