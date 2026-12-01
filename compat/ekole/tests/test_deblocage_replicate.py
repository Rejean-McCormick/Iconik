"""Tests gratuits du transfert Replicate, de l'arrêt de sécurité et de la sauvegarde locale."""
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError

import fournisseurs
import personnages_atelier as avatars
import atelier


class DownloadTests(unittest.TestCase):
    def test_redirect_replicate_allowlisted(self):
        redir = HTTPError('https://replicate.delivery/a', 302, 'Found',
                          {'Location': 'https://sub.replicate.delivery/image.webp'}, None)
        data = b'RIFF' + b'\x00' * 4 + b'WEBP' + b'payload'
        response = BytesIO(data)
        with patch.object(fournisseurs.OPENER, 'open', side_effect=[redir, response]) as req:
            self.assertEqual(fournisseurs.download('https://replicate.delivery/a', 'replicate'), data)
        self.assertEqual(req.call_count, 2)

    def test_redirect_to_unknown_host_refused(self):
        redir = HTTPError('https://replicate.delivery/a', 302, 'Found',
                          {'Location': 'http://127.0.0.1/admin'}, None)
        with patch.object(fournisseurs.OPENER, 'open', side_effect=[redir]) as req:
            with self.assertRaisesRegex(ValueError, 'non sûr'):
                fournisseurs.download('https://replicate.delivery/a', 'replicate')
        self.assertEqual(req.call_count, 1)

    def test_succeeded_prediction_download_retries_without_new_paid_generation(self):
        raw = b'RIFF' + b'\x00' * 4 + b'WEBP' + b'payload'
        steps=[]
        prediction = {'id': 'mda5wf789xrzt0d1x8ftd8kmpg', 'status': 'succeeded',
                      'output': ['https://replicate.delivery/image.webp']}
        with patch.object(fournisseurs, 'request', return_value=prediction) as api, \
             patch.object(fournisseurs, 'download', side_effect=[ValueError('HTTP 502'), raw]) as load, \
             patch.object(fournisseurs, 'sleep'):
            value, url = fournisseurs.replicate_image('replicate-klein-4b', 'token', 'x',
                               return_url=True, progress=steps.append)
        self.assertEqual(value,raw)
        self.assertEqual(load.call_count, 2)
        self.assertEqual(api.call_count,1)
        self.assertTrue(any('mda5wf789' in s for s in steps))

    def test_download_failure_contains_prediction_id(self):
        prediction = {'id': 'mda5wf789xrzt0d1x8ftd8kmpg', 'status': 'succeeded',
                      'output': ['https://replicate.delivery/image.webp']}
        with patch.object(fournisseurs, 'request', return_value=prediction), \
             patch.object(fournisseurs, 'download', side_effect=ValueError('HTTP 403')), \
             patch.object(fournisseurs, 'sleep'):
            with self.assertRaisesRegex(ValueError, 'mda5wf789.*téléchargement échoué'):
                fournisseurs.replicate_image('replicate-klein-4b', 'token', 'x')


class FailSafeTests(unittest.TestCase):
    def test_stops_after_first_failure_even_with_304_jobs(self):
        jobs = [{'id':f'role-test-{i}'} for i in range(304)]
        before = atelier.RUN.copy()
        try:
            with patch.object(atelier.gen, 'exclusive_run', return_value=nullcontext()), \
                 patch.object(atelier.avatars, 'generate_one', side_effect=ValueError('Téléchargement HTTP 403')) as gen:
                atelier.avatars_worker('',jobs,{},'', 'token','auto-4b','local')
            gen.assert_called_once()
            self.assertEqual(atelier.RUN['avatars_done'],0)
            self.assertEqual(atelier.RUN['avatars_count'],304)
            self.assertIn('ARRÊT SÉCURISÉ',atelier.RUN['message'])
            self.assertIn('HTTP 403',atelier.RUN['message'])
        finally:
            atelier.RUN.clear();atelier.RUN.update(before)

    def test_raw_is_preserved_when_rembg_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            a={'id':'role-photographe', 'role_id':'photographe', 'type':'role'}
            raw=b'RIFF' + b'\x00'*4 + b'WEBP' + b'data'
            with patch.object(avatars,'prepared_prompt',return_value=('prompt',[])), \
                 patch.object(avatars,'precondition_error',return_value=None), \
                 patch.object(avatars,'ensure_background_method'), \
                 patch.object(avatars.fournisseurs,'replicate_image',return_value=(raw,'https://replicate.delivery/a')), \
                 patch.object(avatars,'remove_background',side_effect=ValueError('Rembg échoué')):
                with self.assertRaisesRegex(ValueError,'Rembg échoué'):
                    avatars.generate_one(base,a,{},'','token', 'auto-4b','local')
            self.assertEqual(avatars.raw_path_for(base, a['id']).read_bytes(),raw)
            self.assertFalse(avatars.candidate_path(base,a['id']).exists())


if __name__ == '__main__':
    unittest.main()
