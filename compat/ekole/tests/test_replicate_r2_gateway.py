"""Tests non payants des sorties Cloudflare R2 de Replicate."""
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
import fournisseurs

GOOD='https://ai-gateway-outputs.0d37909e38d3e99c29fa2cd343ac421a.r2.cloudflarestorage.com/p/portrait.webp?X-Amz-Signature=abc'
IMAGE=b'RIFF'+b'\x00'*4+b'WEBP'+b'dummy'

class TestReplicateR2Gateway(TestCase):
    def test_direct_signed_url_accepted(self):
        with patch.object(fournisseurs.OPENER,'open',return_value=BytesIO(IMAGE)) as req:
            self.assertEqual(fournisseurs.download(GOOD,'replicate'), IMAGE)
            self.assertEqual(req.call_count,1)

    def test_redirect_to_r2_accepted(self):
        redirect=HTTPError('https://replicate.delivery/out',302,'Found',{'Location':GOOD},None)
        with patch.object(fournisseurs.OPENER,'open',side_effect=[redirect, BytesIO(IMAGE)]) as req:
            self.assertEqual(fournisseurs.download('https://replicate.delivery/out','replicate'),IMAGE)
            self.assertEqual(req.call_count,2)

    def test_unknown_r2_bucket_rejected(self):
        blocked=GOOD.replace('ai-gateway-outputs.','other-bucket.')
        with patch.object(fournisseurs.OPENER,'open') as req:
            with self.assertRaisesRegex(ValueError, 'non autorisé'):
                fournisseurs.download(blocked,'replicate')
            req.assert_not_called()

    def test_lookalike_host_rejected(self):
        blocked=GOOD.replace('.r2.cloudflarestorage.com','.r2.cloudflarestorage.com.evil.example')
        with patch.object(fournisseurs.OPENER,'open') as req:
            with self.assertRaisesRegex(ValueError,'non autorisé'):
                fournisseurs.download(blocked,'replicate')
            req.assert_not_called()

    def test_wrong_account_label_rejected(self):
        blocked=GOOD.replace('0d37909e38d3e99c29fa2cd343ac421a','invalid-account')
        with patch.object(fournisseurs.OPENER,'open') as req:
            with self.assertRaisesRegex(ValueError,'non autorisé'):
                fournisseurs.download(blocked,'replicate')
            req.assert_not_called()

    def test_non_https_rejected(self):
        blocked=GOOD.replace('https://','http://')
        with patch.object(fournisseurs.OPENER,'open') as req:
            with self.assertRaisesRegex(ValueError,'non sûr'):
                fournisseurs.download(blocked,'replicate')
            req.assert_not_called()

    def test_unauthorized_redirect_rejected(self):
        redirect=HTTPError('https://replicate.delivery/out',302,'Found',{'Location':'https://evil.example/image.webp'},None)
        with patch.object(fournisseurs.OPENER,'open',side_effect=[redirect]) as req:
            with self.assertRaisesRegex(ValueError,'non autorisé'):
                fournisseurs.download('https://replicate.delivery/out','replicate')
            self.assertEqual(req.call_count,1)
