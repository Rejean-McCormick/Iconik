"""Régression hors ligne : six grades, trois images par défaut et vidéo g6 facultative."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import qualites_pastorale as q
import pastorale_video as v
import generation as gen
import atelier

class QualityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.state = root/'donnees'/'ecole-pastorale'
        self.state.mkdir(parents=True)
        self.jobs = [gen.Job('aquarelle','message','epc-msg-001','Cours test','concept','','UNE image avec un banc.',False),
                     gen.Job('aquarelle','message','epc-msg-001','Cours test','situation','','UNE image avec une personne.',False)]
        self.theme = {'aquarelle':{'name':'Aquarelle'}}
        self.load = patch.object(q, 'load_pack', return_value=(self.state,self.theme,self.jobs))
        self.load.start()
        self.addCleanup(self.load.stop)
        self.body = {'profile':'ecole-pastorale','root':'','keys':[self.jobs[0].key]}

    def test_three_images_and_one_video_cost_opt_in(self):
        result=q.listing(self.body)
        self.assertEqual(result['total'], 2)
        self.assertEqual(len(result['rows'][0]['grades']), 6)
        self.assertEqual(result['rows'][0]['grades']['g4']['kind'], 'image')
        self.assertEqual(result['rows'][0]['grades']['g5']['kind'], 'image')
        self.assertEqual(result['rows'][0]['grades']['g6']['kind'], 'video')
        self.assertEqual(result['rows'][0]['prompt'],self.jobs[0].prompt)
        self.assertEqual(q.plan(self.body)['missing'],3)
        self.assertEqual(q.plan(self.body)['video_count'],0)
        self.assertAlmostEqual(q.plan(self.body)['cost_usd'], 0.046)
        complete=q.plan({**self.body,'include_video':True})
        self.assertEqual(complete['missing'],4)
        self.assertEqual(complete['video_count'],1)
        self.assertAlmostEqual(complete['cost_usd'], 1.086)

    def test_grade3_source_and_grade6_mp4_paths_are_independent(self):
        job = self.jobs[0]
        still=gen.output_path(q._grade_state(self.state,'g3',job),job)
        gen.atomic_write(still,b'fakewebp')
        vid=q.video_path(self.state,job)
        gen.atomic_write(vid,b'\x00\x00\x00\x18ftypmp42' + b'0' * 24)
        self.assertEqual(q.plan({**self.body,'include_video':True})['missing'],2)
        row=q.listing(self.body)['rows'][0]
        self.assertTrue(row['grades']['g6']['url'].endswith('/concept.mp4'))
        self.assertIn('minimax-h3-2k-8s',str(vid))
        self.assertTrue(row['grades']['g6']['present'])
        self.assertTrue(still.exists())

    def test_old_grade4_image_does_not_appear_as_video(self):
        job=self.jobs[0]
        original=gen.output_path(q._grade_state(self.state,'g4',job),job)
        gen.atomic_write(original,b'old Pro still')
        self.assertIsNone(q.image_path(self.state,'g4',job))
        self.assertEqual(q.plan({**self.body,'include_video':True})['video_count'],1)
        self.assertEqual(original.read_bytes(),b'old Pro still')

    def test_old_wan_fast_video_not_used_as_premium(self):
        job=self.jobs[0]
        old=gen.output_path(q._grade_state(self.state,'g4',job),job).with_suffix('.mp4')
        gen.atomic_write(old,b'\x00\x00\x00\x18ftypmp42' + b'0' * 24)
        self.assertIsNone(q.image_path(self.state,'g4',job))
        self.assertEqual(q.plan({**self.body,'include_video':True})['video_count'],1)
        self.assertEqual(old.read_bytes()[4:8],b'ftyp')

    def test_luxe_maximum_five_per_batch(self):
        many=[gen.Job('aquarelle','message',f'epc-msg-{i:03d}','Cours test','concept','','one example',False) for i in range(1,7)]
        with patch.object(q,'load_pack',return_value=(self.state,self.theme,many)):
            body={**self.body,'keys':[j.key for j in many],'include_video':True}
            with self.assertRaisesRegex(ValueError,'[Mm]aximum 5 vidéos'):
                q.plan(body)
            with self.assertRaisesRegex(ValueError,'Maximum 5 vidéos'):
                q.jobs_to_generate(body)
            self.assertEqual(q.plan({**body,'include_video':False})['video_count'],0)

    def test_luxe_keeps_old_notes_but_not_visible_without_new_video(self):
        job=self.jobs[0]
        still=gen.output_path(q._grade_state(self.state,'g3',job),job)
        gen.atomic_write(still,b'fakewebp')
        vid=q.video_path(self.state,job)
        gen.atomic_write(vid,b'\x00\x00\x00\x18ftypmp42' + b'0'*24)
        q.record({**self.body,'key':job.key,'grade':'g6','note':4,'best':'g6'})
        vid.unlink()
        row=q.listing(self.body)['rows'][0]
        self.assertEqual(row['notes'],{})
        self.assertIsNone(row['best'])
        self.assertIn(q.LUXE_RATING_KEY,q.read_evaluations(self.state)[job.key+'@'+q.prompt_version(job)]['notes'])

    def test_wan_best_and_score_never_carry_over_to_h3(self):
        job=self.jobs[0]
        path=q.evaluations_path(self.state)
        key=job.key+'@'+q.prompt_version(job)
        import json
        gen.atomic_write(path, json.dumps({'format':'ekole.pastorale.qualites/1',
                                           'scenes':{key:{'notes':{'g4':4},'best':'g4'}}}).encode())
        gen.atomic_write(q.video_path(self.state,job),b'\x00\x00\x00\x18ftypmp42' + b'0'*24)
        row=q.listing(self.body)['rows'][0]
        self.assertEqual(row['notes'],{})
        self.assertIsNone(row['best'])
        q.record({**self.body,'key':job.key,'grade':'g6','note':3,'best':'g6'})
        row=q.listing(self.body)['rows'][0]
        self.assertEqual(row['notes'],{'g6':3})
        self.assertEqual(row['best'],'g6')
        original=q.read_evaluations(self.state)[key]
        self.assertEqual(original['notes']['g4'],4)  # historique Wan préservé
        self.assertEqual(original['notes'][q.LUXE_RATING_KEY],3)

    def test_versioned_ratings_persist(self):
        job=self.jobs[0]
        first=gen.output_path(q._grade_state(self.state,'g1',job),job)
        gen.atomic_write(first,b'old')
        q.record({**self.body,'key':job.key,'grade':'g1','note':4,'best':'g1'})
        replacement=gen.Job(job.theme,job.discipline,job.course,job.title,job.slot,job.alt,job.prompt+' new',False)
        with patch.object(q,'load_pack',return_value=(self.state,self.theme,[replacement])):
            self.assertEqual(q.listing(self.body)['rows'][0]['notes'],{})
            self.assertEqual(q.plan(self.body)['missing'],3)
        self.assertEqual(first.read_bytes(),b'old')

    def test_guard_against_unapproved_video_note(self):
        with self.assertRaisesRegex(ValueError,'absente'):
            q.record({**self.body,'key':self.jobs[0].key,'grade':'g4','note':4,'best':'g4'})

    def test_generation_worker_calls_video_only_after_grade3(self):
        from PIL import Image
        img=Image.new('RGB',(640,480),'white')
        buf=io.BytesIO();img.save(buf,'PNG');payload=buf.getvalue()
        state, themes, jobs, missing=q.jobs_to_generate({**self.body,'include_video':True})
        models=[]
        video_sources=[]
        def fake_still(model,account,token,prompt,ref):
            self.assertIsNone(ref)
            self.assertEqual(prompt,self.jobs[0].prompt)
            models.append(model)
            return payload
        def fake_video(state,job,source,token,progress=None):
            video_sources.append(source)
            self.assertTrue(source.is_file())
            gen.atomic_write(q.video_path(state,job),b'\x00\x00\x00\x18ftypmp42' + b'0' * 24)
        with patch.object(atelier,'BUDGET',Path(self.tmp.name)/'budget'),\
             patch.object(atelier.fournisseurs,'generate_cloud',side_effect=fake_still),\
             patch.object(atelier.pastorale_video,'generate',side_effect=fake_video),\
             patch.object(atelier,'RUN',{'active':True,'message':''}):
            atelier.STOP_REQUESTED.clear()
            atelier.pastoral_qualities_worker(self.state,missing,'not-a-real-token')
            self.assertEqual(atelier.RUN['qualites']['done'],4)
        self.assertEqual(models,['replicate-klein-4b','replicate-klein-9b','replicate-pro'])
        self.assertEqual(len(video_sources),1)
        self.assertEqual(q.plan({**self.body,'include_video':True})['missing'],0)

    def test_video_download_retries_only_file_transfer(self):
        from urllib.error import HTTPError
        class FakeResponse:
            def __enter__(self):return self
            def __exit__(self,*args): pass
            def read(self,limit):return b'\x00\x00\x00\x18ftypmp42' + b'0' * 20
        calls=[]
        def open_fake(req,timeout):
            calls.append(req.full_url)
            if len(calls)<3:
                raise HTTPError(req.full_url,500,'temporary',{},None)
            return FakeResponse()
        url='https://replicate.delivery/path/output.mp4'
        with patch.object(v.fournisseurs.OPENER,'open',side_effect=open_fake):
            result=v.download_mp4(url,pause=lambda delay:None)
        self.assertEqual(len(calls),3)
        self.assertIn(b'ftyp',result)
        with self.assertRaisesRegex(ValueError,'non autorisé'):
            v.download_mp4('https://evil.example/output.mp4')

    def test_reuse_grade3_before_paying_for_video(self):
        job=self.jobs[0]
        with self.assertRaisesRegex(ValueError,'absente'):
            v._source_image_data(self.state/'missing.webp')
        self.assertIn('loop',v.video_prompt(job.prompt))

    def test_video_api_uses_existing_still_no_extra_still_generation(self):
        from PIL import Image
        img=Image.new('RGB',(768,512),'white')
        stream=io.BytesIO(); img.save(stream,'WEBP')
        source=gen.output_path(q._grade_state(self.state,'g3',self.jobs[0]), self.jobs[0])
        gen.atomic_write(source,stream.getvalue())
        api_calls=[]
        def fake_request(url,token,**kw):
            api_calls.append((url,kw))
            if len(api_calls)==1:
                self.assertIn('minimax/h3/predictions',url)
                inp=kw['payload']['input']
                self.assertTrue(inp['first_frame_image'].startswith('data:image/jpeg;base64,'))
                self.assertEqual(inp['duration'],8)
                self.assertEqual(inp['last_frame_image'],inp['first_frame_image'])
                self.assertNotIn('generate_audio',inp)
                self.assertEqual(inp['resolution'],'2K')
                self.assertEqual(inp['ratio'],'adaptive')
                self.assertNotIn('negative_prompt',inp)
                self.assertNotIn('aspect_ratio',inp)
                self.assertNotIn('image',inp)
                return {'id':'abcdefghijklmnop','status':'starting'}
            return {'id':'abcdefghijklmnop','status':'succeeded','output':'https://replicate.delivery/a.mp4'}
        with patch.object(v.fournisseurs,'request',side_effect=fake_request), \
             patch.object(v,'download_mp4',return_value=b'\x00\x00\x00\x18ftypmp42' + b'0' * 24), \
             patch.object(v,'sleep'):
            out=v.generate(self.state,self.jobs[0],source,'not-a-real-token')
        self.assertEqual(out.read_bytes()[4:8],b'ftyp')
        self.assertEqual(len(api_calls),2)
        # Reprendre sans nouvel appel Replicate après un résultat présent.
        with patch.object(v.fournisseurs,'request',side_effect=AssertionError('API not needed')):
            self.assertEqual(v.generate(self.state,self.jobs[0],source,'token'),out)

    def test_three_consecutive_errors_still_stop(self):
        _,_,_,missing=q.jobs_to_generate({**self.body,'include_video':True})
        calls=[]
        def fail(*args):
            calls.append(args[0]);raise ValueError('test network')
        with patch.object(atelier,'BUDGET',Path(self.tmp.name)/'budget'),\
             patch.object(atelier.fournisseurs,'generate_cloud',side_effect=fail),\
             patch.object(atelier,'RUN',{'active':True,'message':''}):
            atelier.STOP_REQUESTED.clear()
            atelier.pastoral_qualities_worker(self.state,missing,'fake')
            self.assertEqual(atelier.RUN['qualites']['failed'],3)
            self.assertTrue(atelier.RUN['qualites']['stopped'])
        self.assertEqual(len(calls),3)

if __name__ == '__main__':unittest.main()
