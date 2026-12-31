"""Run after make build-prod robots: python3 scripts/check-site.py public"""
import json
import sys
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree as ET

if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
    sys.exit('Usage: python3 scripts/check-site.py <build-directory>')
root = Path(sys.argv[1])
base = 'https://jtprog.ru'
errors = []


class Page(HTMLParser):
    def __init__(self, file):
        super().__init__()
        self.ids, self.hrefs, self.meta = set(), [], {}
        self.canonical, self.title, self.in_title = '', '', False
        self.feed(file.read_text(encoding='utf-8'))
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('id'):
            self.ids.add(a['id'])
        if tag == 'a' and a.get('href'):
            self.hrefs.append(a['href'])
        if tag == 'link' and 'canonical' in (a.get('rel') or '').lower().split():
            self.canonical = a.get('href') or ''
        if tag == 'meta':
            key = (a.get('name') or a.get('property') or '').lower()
            self.meta[key] = self.meta.get(key, '') + ' ' + (a.get('content') or '')
        if tag == 'title' and not self.title:
            self.in_title = True

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False

    def handle_data(self, text):
        if self.in_title:
            self.title += text


def read_index(name, parse):
    try:
        return parse((root / name).read_text(encoding='utf-8'))
    except (OSError, ValueError, ET.ParseError) as exc:
        sys.exit(f'{name}: {exc}')


pages = {}
for file in sorted(root.rglob('*.html')):
    path = '/' + file.relative_to(root).as_posix()
    if file.name == 'index.html':
        path = path.removesuffix('index.html')
    pages[path] = Page(file)
locs = read_index('sitemap.xml', ET.fromstring).findall('./{*}url/{*}loc')
if not locs:
    errors.append('empty sitemap')
seen = defaultdict(list)
for loc in locs:
    url = (loc.text or '').strip()
    path = unquote(urlsplit(url).path)
    if not url.startswith(base + '/') or path not in pages:
        errors.append('missing or foreign sitemap URL: ' + url)
        continue
    page = pages[path]
    if 'noindex' in page.meta.get('robots', '').lower():
        errors.append('noindex in sitemap: ' + path)
    if unquote(page.canonical) != unquote(url):
        errors.append('canonical mismatch: ' + path + ' -> ' + page.canonical)
    for key, text in [('title', page.title), ('description', page.meta.get('description', ''))]:
        value = ' '.join(text.split()).casefold()
        if not value:
            errors.append('missing ' + key + ': ' + path)
        if path.startswith(('/categories/', '/tags/')):
            seen[key, value].append(path)
for (key, value), paths in seen.items():
    if len(paths) > 1:
        errors.append(f'duplicate {key} ({len(paths)}): {sorted(paths)[:3]}')
for src, page in pages.items():
    for href in page.hrefs:
        link = urlsplit(urljoin(base + src, href))
        if link.hostname != 'jtprog.ru' or not link.fragment:
            continue
        target = pages.get(unquote(link.path))
        anchor = unquote(link.fragment).split(':~:text=', 1)[0]
        if target and anchor and anchor not in target.ids:
            errors.append('bad fragment: ' + src + ' -> ' + href)
if '/404.html' not in pages:
    errors.append('missing 404.html')
elif 'noindex' not in pages['/404.html'].meta.get('robots', '').lower():
    errors.append('404.html needs noindex')
if not read_index('index.xml', ET.fromstring).findall('./channel/item'):
    errors.append('empty RSS')
search = read_index('index.json', json.loads)
if not isinstance(search, list) or not search:
    errors.append('invalid or empty search index')
if errors:
    sys.exit('\n'.join(sorted(errors)))
print(f'OK: {len(pages)} HTML files, {len(locs)} sitemap URLs')
