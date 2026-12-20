"""Synthetic adversarial EPUB fixtures; optional real public edition is local only."""
import io,json,tempfile,unittest,zipfile,copy
from pathlib import Path
from book_intake import parse,intake,validate_source,citation,sha
from source_locations import revision,catalog

def epub(change='',unsafe=None):
 parts={'mimetype':'application/epub+zip','META-INF/container.xml':'<container><rootfiles><rootfile full-path="OPS/content.opf"/></rootfiles></container>',
 'OPS/content.opf':'<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uid"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">TEST_ONLY_book</dc:identifier><dc:title>TEST_ONLY</dc:title></metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/><item id="b" href="b.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="a"/><itemref idref="b"/></spine></package>',
 'OPS/nav.xhtml':'<html xmlns:epub="http://www.idpf.org/2007/ops"><nav epub:type="toc"><ol><li><a href="a.xhtml#one">One</a></li><li><a href="a.xhtml#two">Two</a><ol><li><a href="b.xhtml#more">More</a></li></ol></li></ol></nav></html>',
 'OPS/a.xhtml':'<html><head><title>ignored</title></head><body><h1 id="one">One</h1><p id="p1">TEST_ONLY alpha '+change+'</p><h1 id="two">Two</h1><p id="p2">TEST_ONLY beta</p><script>fetch("https://example.com")</script></body></html>',
 'OPS/b.xhtml':'<html><body><p id="more">TEST_ONLY continued</p></body></html>'}
 if unsafe:parts.update(unsafe)
 b=io.BytesIO()
 with zipfile.ZipFile(b,'w') as z:
  for k,v in parts.items():z.writestr(k,v)
 return b.getvalue()

def epub_opf():
 with zipfile.ZipFile(io.BytesIO(epub())) as z:return z.read('OPS/content.opf').decode()

class BookTest(unittest.TestCase):
 def test_real_boundaries_cross_file_and_evidence_interface(self):
  b,items=parse(epub());self.assertEqual([c['title'] for c in b['chapters']],['One','Two'])
  self.assertIn('continued',items[1]['content']['text']);self.assertNotIn('fetch',items[1]['content']['text']);self.assertTrue(catalog(items[1]))
  self.assertEqual([s['href'] for s in b['spine']],['OPS/a.xhtml','OPS/b.xhtml'])
 def test_idempotence_restart_roundtrip_and_revisions(self):
  with tempfile.TemporaryDirectory() as temp:
   root=str(Path(temp).resolve())
   raw=epub();b=intake(root,raw);paths=list(Path(root).rglob('*'));before={str(p):p.read_bytes() for p in paths if p.is_file()};self.assertEqual(b,intake(root,raw));self.assertEqual(before,{str(p):p.read_bytes() for p in paths if p.is_file()})
   p=next((Path(root)/'imports/book').glob('*.json'));i=json.loads(p.read_text());validate_source(i,root);e=i['evidence'][1];l=e['locator'];ref={'source_revision':revision(i),'paragraph_id':e['id'],'start':l['start'],'end':l['end'],'quote':i['content']['text'][l['start']:l['end']]}
   self.assertTrue(citation(root,i,ref)['verified'])
   for field,value in [('source_revision','changed'),('paragraph_id','missing'),('quote','wrong')]:
    with self.assertRaises(ValueError):citation(root,i,{**ref,field:value})
   altered=copy.deepcopy(i);altered['evidence'][0]['locator']['original_id']='wrong'
   with self.assertRaises(ValueError):validate_source(altered,root)
   original=Path(root)/i['book']['archive_path'];original.write_bytes(epub('changed'))
   with self.assertRaises(ValueError):citation(root,i,ref)
 def test_changed_edition_distinct_but_same_work(self):
  a,ai=parse(epub());b,bi=parse(epub('changed'));self.assertEqual(a['work_id'],b['work_id']);self.assertNotEqual(a['edition_sha256'],b['edition_sha256']);self.assertNotEqual(ai[0]['id'],bi[0]['id'])
 def test_archive_path_entity_drm_limits_and_no_symlinks(self):
  for extra in [{'../escape':'x'},{'/escape':'x'},{'x\\escape':'x'},{'META-INF/encryption.xml':'<encryption/>'},{'OPS/a.xhtml':'<!DOCTYPE x [<!ENTITY x SYSTEM "file:///etc/passwd">]><html><p>&x;</p></html>'}]:
   with self.assertRaises(Exception):parse(epub(unsafe=extra))
  with tempfile.TemporaryDirectory() as root,tempfile.TemporaryDirectory() as elsewhere:
   (Path(root)/'books').symlink_to(elsewhere)
   with self.assertRaises(ValueError):intake(root,epub())
 def test_zip_expansion_size_and_symlink_entries(self):
  from book_intake import archive,MAX_FILE
  with self.assertRaisesRegex(ValueError,'20 MiB'):archive(b'x'*(MAX_FILE+1))
  b=io.BytesIO()
  with zipfile.ZipFile(b,'w',compression=zipfile.ZIP_DEFLATED) as z:
   z.writestr('mimetype','application/epub+zip');z.writestr('bomb','x'*1024*1024)
  with self.assertRaisesRegex(ValueError,'expansion'):archive(b.getvalue())
  b=io.BytesIO()
  with zipfile.ZipFile(b,'w') as z:
   z.writestr('mimetype','application/epub+zip');i=zipfile.ZipInfo('link');i.create_system=3;i.external_attr=0o120777<<16;z.writestr(i,'/outside')
  with self.assertRaisesRegex(ValueError,'symlink'):archive(b.getvalue())
 def test_cover_is_the_declared_image_or_none(self):
  from book_intake import cover
  png=b'\x89PNG\r\n\x1a\nTEST_ONLY'
  opf=lambda manifest:{'OPS/content.opf':epub_opf().replace('<manifest>','<manifest>'+manifest),'OPS/c.png':png}
  for manifest in ('<item id="c" href="c.png" media-type="image/png" properties="cover-image"/>',):
   with tempfile.TemporaryDirectory() as temp:
    root=str(Path(temp).resolve());raw=epub(unsafe=opf(manifest));book=intake(root,raw);self.assertEqual(cover(root,book['edition_sha256']),(png,'image/png'))
  with tempfile.TemporaryDirectory() as temp:
   root=str(Path(temp).resolve());book=intake(root,epub());self.assertIsNone(cover(root,book['edition_sha256']))
   with self.assertRaises(ValueError):cover(root,'../x')

 def test_missing_toc_anchor_visible(self):
  b,items=parse(epub(unsafe={'OPS/nav.xhtml':'<html xmlns:epub="http://www.idpf.org/2007/ops"><nav epub:type="toc"><ol><li><a href="a.xhtml#one">One</a></li><li><a href="a.xhtml#missing">Missing</a></li></ol></nav></html>'}));self.assertTrue(b['issues']);self.assertIsNone(b['toc'][1]['position'])
 def test_store_cache_rechecks_original_and_quarantine(self):
  import sys
  from server import Store
  with tempfile.TemporaryDirectory() as temp:
   root=str(Path(temp).resolve())
   intake(root,epub());s=Store(root)
   try:
    items,q,_=s.imports();self.assertEqual(len(items),2);self.assertFalse(q)
    orig=next((Path(root)/'books/originals').glob('*.epub'));orig.write_bytes(epub('mutated'))
    items,q,_=s.imports();self.assertFalse(items);self.assertEqual(len(q),2)
   finally:s.close()
if __name__=='__main__':unittest.main()
