"""Non payant: 76 maîtres Pro; variantes Klein depuis ces maîtres; 7 poses dérivées."""
import json
import tempfile
from pathlib import Path
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from PIL import Image

import personnages_atelier as a
import fournisseurs


def png():
    pic=Image.new('RGBA',(512,512),(0,0,0,0));pic.paste((12,80,80,255),(70,70,440,450))
    out=BytesIO();pic.save(out,'PNG');return out.getvalue()

class TestMaitresDerives(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=json.loads((Path(__file__).resolve().parents[2]/'ekole-quebec/personnages/catalogue.json').read_text(encoding='utf8'))

    def setUp(self):
        self.d=tempfile.TemporaryDirectory();self.addCleanup(self.d.cleanup)
        self.base=Path(self.d.name)/'Atelier-Images';self.base.mkdir()
        self.pack=Path(self.d.name)/'ekole-quebec';(self.pack/'personnages').mkdir(parents=True)
        (self.pack/'pack.json').write_text(json.dumps({'personnages':'personnages/catalogue.json'}))
        (self.pack/'personnages/catalogue.json').write_text(json.dumps(self.fixture))
    def asset(self,id): return next(x for x in self.fixture['assets'] if x['id']==id)
    def approve_original(self,id):
        a._atomic(a.candidate_path(self.base,id),png());a.approve_master('',self.base,id)

    def test_76_only(self):
        inv=a.inventory('',self.base);stats=inv['counts']
        self.assertEqual((stats['maitres'],stats['variantes'],stats['poses']), (76,304,2660))
        self.assertEqual(len(inv['targets']), 77)
        self.assertEqual(sum(x['phase']=='maitre' for x in inv['assets']), 76)
        self.assertEqual(sum(x['phase']=='variante' for x in inv['assets']),304)
        with self.assertRaisesRegex(ValueError,'76 portraits originaux'):
            a.approve_master('',self.base,'role-bucheron-fille-arabe')

    def test_variant_uses_same_gender_original_and_klein(self):
        derived=self.asset('role-bucheron-fille-autochtone')
        self.assertEqual(a.chosen_engine('auto-4b',derived),'replicate-klein-4b')
        self.assertEqual(a.chosen_engine('auto-4b',self.asset('role-bucheron-fille')),'replicate-pro')
        self.assertIsNotNone(a.precondition_error(self.base,derived,self.fixture))
        self.approve_original('role-bucheron-fille')
        self.assertIsNone(a.precondition_error(self.base,derived,self.fixture))
        statement,refs=a.prepared_prompt(self.base,derived,self.fixture,'')
        self.assertEqual([name for name,_ in refs], ['role-bucheron-fille'])
        self.assertIn('référence de TENUE',statement)
        self.assertIn('autochtone contemporain',statement)
        pose=self.asset('compagnon-bucheron-fille-autochtone-pose-saluer')
        self.assertIsNotNone(a.precondition_error(self.base,pose,self.fixture))
        with patch.object(fournisseurs,'replicate_image',return_value=(b'RAW','https://replicate.delivery/test.webp')) as spy, \
             patch.object(a,'remove_background',return_value=png()), patch.object(a,'ensure_background_method'):
            a.generate_one(self.base,derived,self.fixture,'','a-fake-test-token','auto-4b','local')
            self.assertEqual(spy.call_args.args[0],'replicate-klein-4b')
            self.assertIsInstance(spy.call_args.args[3], bytes)
        self.assertIsNone(a.precondition_error(self.base,pose,self.fixture))
        statement,refs=a.prepared_prompt(self.base,pose,self.fixture,'')
        self.assertEqual([name for name,_ in refs], ['role-bucheron-fille-autochtone'])
        self.assertIn('portrait neutre de cette variante',statement)
        self.assertIsNotNone(a.precondition_error(self.base,self.asset('compagnon-bucheron-fille-arabe-pose-saluer'),self.fixture))
        with patch.object(fournisseurs,'replicate_image',return_value=(b'RAW','https://replicate.delivery/test.webp')) as spy, \
             patch.object(a,'remove_background',return_value=png()), patch.object(a,'ensure_background_method'):
            a.generate_one(self.base,pose,self.fixture,'','a-fake-test-token','auto-4b','local')
            self.assertEqual(spy.call_args.args[0],'replicate-klein-4b')
            self.assertIsInstance(spy.call_args.args[3], bytes)

    def test_poses_original_need_master(self):
        pose=self.asset('compagnon-bucheron-fille-pose-saluer')
        self.assertIn('sans portrait maître',a.precondition_error(self.base,pose,self.fixture))
        self.approve_original('role-bucheron-fille')
        self.assertIsNone(a.precondition_error(self.base,pose,self.fixture))
