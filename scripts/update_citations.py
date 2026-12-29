#!/usr/bin/env python3
"""Refresh citation counts from the public Google Scholar profile."""
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

PROFILE = 'QwFekkYAAAAJ'
URL = f'https://scholar.google.com/citations?user={PROFILE}&hl=en&cstart=0&pagesize=100'
PAGE = Path(__file__).resolve().parent.parent / 'index.html'


class ScholarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_row = False
        self.field = None
        self.depth = 0
        self.identifier = None
        self.count = None
        self.buffer = []
        self.results = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = attrs.get('class', '').split()
        if tag == 'tr' and 'gsc_a_tr' in classes:
            self.in_row = True
            self.identifier = self.count = None
        if self.in_row and tag == 'a' and 'gsc_a_at' in classes:
            identifier = parse_qs(urlparse(attrs.get('href', '')).query).get('citation_for_view', [''])[0]
            if identifier.startswith(PROFILE + ':'):
                self.identifier = identifier.split(':', 1)[1]
        if self.in_row and 'gsc_a_ac' in classes:
            self.field, self.depth, self.buffer = tag, 1, []
        elif self.field:
            self.depth += 1

    def handle_data(self, data):
        if self.field:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if self.field:
            self.depth -= 1
            if self.depth == 0:
                value = ''.join(self.buffer).strip()
                if value and not value.isdecimal():
                    raise ValueError(f'Unexpected citation count: {value!r}')
                self.count = int(value) if value else 0
                self.field = None
        if tag == 'tr' and self.in_row:
            if not self.identifier or self.count is None or self.identifier in self.results:
                raise ValueError('Invalid or duplicate Scholar publication row')
            self.results[self.identifier] = self.count
            self.in_row = False


def main():
    request = Request(URL, headers={'User-Agent': 'Mozilla/5.0 (compatible; academic-profile-update/1.0)'})
    with urlopen(request, timeout=30) as response:
        html = response.read().decode('utf-8')
    parser = ScholarParser()
    parser.feed(html)
    page = PAGE.read_text(encoding='utf-8')
    pattern = re.compile(r'(<span data-scholar-id="([\w-]+)">)(.*?)(</span>)', re.DOTALL)
    ids = {match.group(2) for match in pattern.finditer(page)}
    if len(ids) < 25 or not ids.issubset(parser.results):
        raise ValueError(f'Incomplete Scholar profile; missing IDs: {sorted(ids - parser.results.keys())}')

    def update(match):
        count = parser.results[match.group(2)]
        content = re.sub(r' · \d+ citations?\s*$', '', match.group(3))
        suffix = f' · {count} citation{"s" if count != 1 else ""}' if count else ''
        return match.group(1) + content + suffix + match.group(4)

    updated = pattern.sub(update, page)
    if updated != page:
        PAGE.write_text(updated, encoding='utf-8')
        print('Updated citation counts.')
    else:
        print(f'Citation counts are current for {len(ids)} publications.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'Citation update failed: {exc}', file=sys.stderr)
        sys.exit(1)
