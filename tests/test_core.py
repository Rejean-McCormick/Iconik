import io, json, tempfile, unittest, zipfile
from pathlib import Path
from PIL import Image
from iconik.core import Store,bootstrap,parse_csv
class Core(unittest.TestCase):
 def test_flow(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(d);bootstrap(s);self.assertEqual(len(s.tasks('konstellation-light')),126)
   s.create('demo','Démo',size=384);s.import_tasks('demo',parse_csv('id;label\na;Agriculture\nb;Musique'))
   s.edit('demo','a','Une pousse et un soleil');self.assertIn('Une pousse',s.prompt('demo','a'))
   b=io.BytesIO();Image.new('RGBA',(800,600),'red').save(b,'PNG');h=s.save('demo','a',b.getvalue())
   with Image.open(s.image('demo','a',h)) as im:self.assertEqual(im.size,(384,384))
   with self.assertRaises(ValueError):s.export('demo')
   s.approve('demo','a',h);z=s.export('demo')
   with zipfile.ZipFile(z) as f:
    self.assertEqual(set(f.namelist()),{'a.webp','manifest.json'});self.assertEqual(json.loads(f.read('manifest.json'))['entries'][0]['sha256'],h)
   s.approve('demo','a',None);self.assertIsNone(s.record('demo','a')['approved'])
 def test_paths(self):
  with tempfile.TemporaryDirectory() as d:
   s=Store(d)
   with self.assertRaises(ValueError):s.create('../bad','bad')
if __name__=='__main__':unittest.main()
