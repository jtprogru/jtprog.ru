import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


SCRIPT = Path(__file__).resolve().with_name('indexnow.sh')
ARCHIVE = 'https://jtprog.ru/tags/sre/'
POST = 'https://jtprog.ru/posts/article/'


class IndexNowTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git('init', '-q')
        self.git('commit', '--allow-empty', '-qm', 'previous build')

    def git(self, *args):
        subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.org',
                        '-c', 'commit.gpgsign=false', *args], cwd=self.root, check=True)

    def delta(self, previous, current):
        if previous is not None:
            (self.root / 'before.json').write_text(json.dumps(previous))
        (self.root / 'after.json').write_text(json.dumps(current))
        output = self.root / 'output'
        output.write_text('')
        env = dict(os.environ, BEFORE='HEAD~1', AFTER='HEAD', RUNNER_TEMP=str(self.root),
                   GITHUB_OUTPUT=str(output), INDEXNOW_KEY='')
        subprocess.run(['bash', SCRIPT, 'after.json', 'before.json'], env=env,
                       cwd=self.root, check=True, stdout=subprocess.PIPE)
        fields = dict(line.split('=', 1) for line in output.read_text().splitlines())
        urls = Path(fields['urls-file']).read_text().splitlines()
        self.assertEqual(int(fields['count']), len(urls))
        return urls

    def test_theme_only(self):
        self.git('commit', '--allow-empty', '-qm', 'no content changes')
        current = {ARCHIVE: {'title': 'SRE', 'description': 'New'}, POST: {'title': 'Same'}}
        self.assertEqual(self.delta(None, current), [])
        self.assertEqual(self.delta(current, current), [])
        previous = {**current, ARCHIVE: {'title': 'SRE', 'description': 'Old'}}
        self.assertEqual(self.delta(previous, current), [ARCHIVE])

    def test_merge_content_and_metadata(self):
        for slug in ('article', 'external'):
            post = self.root / 'content' / 'posts' / slug
            post.mkdir(parents=True)
            (post / 'index.md').write_text('Updated body')
        self.git('add', 'content')
        self.git('commit', '-qm', 'change content')
        current = {POST: {'title': 'Article'}, ARCHIVE: {'title': 'SRE'}}
        self.assertEqual(self.delta(None, current), [POST])
        self.assertEqual(self.delta(current, current), [POST])
        self.assertEqual(self.delta({POST: {'title': 'Old'}}, current), [POST, ARCHIVE])
