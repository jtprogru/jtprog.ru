import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class CheckSiteTest(unittest.TestCase):
    def test_build(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)

            metadata = root / 'metadata.json'

            def check(*args):
                return subprocess.run(
                    [sys.executable, Path(__file__).with_name('check-site.py'), root, *args],
                    capture_output=True, text=True,
                )

            (root / 'sitemap.xml').write_text(
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                '<url><loc>https://jtprog.ru/</loc></url></urlset>')
            (root / 'index.xml').write_text('<rss><channel><item/></channel></rss>')
            (root / 'index.json').write_text('[{"title":"Article"}]')
            (root / '404.html').write_text('<meta name="robots" content="noindex, nofollow">')
            page = ('<title>Article</title><link rel="canonical" href="https://jtprog.ru/">'
                    '<meta name="description" content="Test"><h2 id="тест">Test</h2>'
                    '<a href="#%D1%82%D0%B5%D1%81%D1%82">Local</a>'
                    '<a href="https://example.org/#other">External</a>')
            (root / 'index.html').write_text(page, encoding='utf-8')
            result = check()
            self.assertEqual(result.returncode, 0, result.stderr)

            result = check('--indexnow', metadata)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(metadata.read_text()), {
                'https://jtprog.ru/': {'title': 'Article', 'description': 'Test'},
            })
            metadata.unlink()
            (root / 'index.html').write_text(page.replace('jtprog.ru', 'example.org'), encoding='utf-8')
            self.assertNotEqual(check('--indexnow', metadata).returncode, 0)
            self.assertFalse(metadata.exists())

            (root / 'index.html').write_text(page + '<a href="#missing">Broken</a>', encoding='utf-8')
            result = check()
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stderr.strip(), 'bad fragment: / -> #missing')
