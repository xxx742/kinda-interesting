import unittest
from server import cache_policy,IMMUTABLE_CACHE

class CachePolicyTest(unittest.TestCase):
 def test_content_addressed_images_and_hashed_assets_are_immutable(self):
  for p in ['/api/image/rev123/abcdef0123','/assets/index-CasH8usr.js','/assets/index-Ckca3cFE.css','/assets/pdf.worker.min-CIqJB0yW.mjs','/assets/cursor-editorTextHighlight-kG3uUOwL.svg']:self.assertEqual(cache_policy(p),IMMUTABLE_CACHE,p)
 def test_everything_else_stays_no_store(self):
  for p in ['/','/index.html','/api/state','/api/image/rev123','/api/image/a/b/c','/assets/app.js','/assets/index.js','/api/book-cover/x','/favicon.svg']:self.assertEqual(cache_policy(p),'no-store',p)
if __name__=='__main__':unittest.main()
