#!/usr/bin/env python3
"""Fetch the three source lists and write 10_lists/output/source_<name>.json, each entry with its source URL and the date fetched.

    python3 -I 10_lists/code/refresh.py [--from-dir DIR]     (--from-dir parses saved HTML files instead of fetching)

A parse returning under half the entries of the previous file keeps the previous file and exits 2, since a changed page
layout would otherwise empty a list in the shipped extensions.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, '10_lists', 'output')
UA = 'Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0'
SOURCES = {
    'bds': 'https://bdsmovement.net/Guide-to-BDS-Boycott',
    'afsc': 'https://investigate.afsc.org/divest',
    'aflcio': 'https://aflcio.org/boycott',
    'afsc_all': 'https://investigate.afsc.org/all-companies',
}
TODAY = dt.date.today().isoformat()


def text(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', s)).split())


def fetch(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en-US,en;q=0.8'})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode('utf-8', 'replace')
        except Exception as e:
            err = e
            time.sleep(10 * (i + 1))
    raise err


def parse_bds(t, url):
    """Consumer and pressure targets sit in accordion items; organic targets in a bulleted list between the two."""
    out = []
    # The intro repeats each heading in plain text; the section headings are the bold ones.
    i1 = t.find('<strong>1. Consumer boycott priority targets')
    i2 = t.find('<strong>2. Grassroots organic boycott targets')
    i3 = t.find('<strong>3. Pressure targets')
    i4 = t.find('More Resources', i3)
    if min(i1, i2, i3) < 0:
        raise ValueError('BDS page: a section heading is missing')
    item = re.compile(r'(?s)<button[^>]*accordion-trigger[^>]*>(.*?)<svg.*?<div class="accordion-description[^"]*">(.*?)</div>\s*</div>')
    for kind, a, b in (('boycott', i1, i2), ('pressure', i3, i4 if i4 > 0 else len(t))):
        for m in item.finditer(t, a, b):
            name, desc = text(m.group(1)), text(m.group(2))
            if name:
                out.append({'name': name, 'kind': kind, 'description': desc, 'source_url': url, 'source_date': TODAY})
    seg = t[i2:i3]
    seg = seg[seg.find('<ul'):]
    for li in re.findall(r'(?s)<li[^>]*>(.*?)</li>', seg[:seg.find('</ul>')]):
        name = text(li)
        if name:
            out.append({'name': name, 'kind': 'organic', 'description': '', 'source_url': url, 'source_date': TODAY})
    return out


def parse_afsc(t, url, whole=False):
    out = []
    i = 0 if whole else t.find('BDS divestment shortlist </div>')
    if i < 0:
        i = max(t.find('list-of-companies'), 0)  # the shortlist page no longer marks its start (2026-11-10): every row is read
    for row in t[i:].split('<div class="views-row">')[1:]:
        m = re.search(r'<a href="(?:/index%2Ephp)?(/company/[^"]+)"[^>]*>(.*?)</a>', row)
        if not m:
            continue
        hq = re.search(r'(?s)field-company-headquarters.*?field-content">(.*?)</div>', row)
        sm = re.search(r'(?s)field-company-summary.*?field-content">(.*?)</div>', row)
        out.append({'name': text(m.group(2)), 'kind': 'divest', 'headquarters': text(hq.group(1)) if hq else '',
                    'description': text(sm.group(1)) if sm else '', 'source_url': 'https://investigate.afsc.org' + m.group(1),
                    'source_date': TODAY})
    seen, uniq = set(), []
    for e in out:
        if e['name'] not in seen:
            seen.add(e['name']); uniq.append(e)
    return afsc_reasons(uniq)


def afsc_reasons(entries):
    """AFSC's reasons for each company: the issue tags on its company page (e.g., Gaza Genocide; Weapons and Military Equipment),
    cached in afsc_tags.json by page URL, since a company's tags rarely change; 4 pages at once, 0.25 s apart."""
    from concurrent.futures import ThreadPoolExecutor
    path = os.path.join(DATA, 'afsc_tags.json')
    cache = json.load(open(path)) if os.path.exists(path) else {}
    def one(u):
        time.sleep(0.25)
        try:
            h = fetch(u)
        except Exception:
            return u, None
        i = h.find('field--name-field-tags')
        return u, [text(x) for x in re.findall(r'<a href="/tags/[^"]*"[^>]*>(.*?)</a>', h[i:i + 3000])] if i >= 0 else []
    todo = sorted({e['source_url'] for e in entries} - set(cache))
    with ThreadPoolExecutor(4) as ex:
        for u, tags in ex.map(one, todo):
            if tags is not None:
                cache[u] = tags
    json.dump(cache, open(path + '.tmp', 'w'), indent=1, ensure_ascii=False); os.replace(path + '.tmp', path)
    for e in entries:
        if cache.get(e['source_url']):
            e['reason'] = 'AFSC issues: ' + '; '.join(cache[e['source_url']]) + '.'
    return entries


def parse_afsc_all(t, url):
    """AFSC's full company database, one page listing every company; the shortlist's companies appear here too."""
    out = parse_afsc(t, url, whole=True)  # parse_afsc has added the reasons
    for e in out:
        e['kind'] = 'divest_db'
    return out


def parse_aflcio(t, url):
    """Sections are h2 (NATIONWIDE, BY LOCATION) and h4 (the category); each paragraph opens with a bold company or place."""
    out = []
    upd = re.search(r'Updated:\s*([A-Z][a-z]+ \d{1,2}, \d{4})', text(t))
    updated = dt.datetime.strptime(upd.group(1), '%B %d, %Y').date().isoformat() if upd else ''
    i = t.find('NATIONWIDE')
    j = t.find('Updated:', i)
    body = t[t.rfind('<h2', 0, i):j if j > 0 else len(t)]
    scope = cat = ''
    for m in re.finditer(r'(?s)<(h2|h4)[^>]*>(.*?)</\1>|<p[^>]*>(.*?)</p>', body):
        if m.group(1) == 'h2':
            scope = text(m.group(2)).title(); continue
        if m.group(1) == 'h4':
            c = text(m.group(2))
            if c:
                cat = c.capitalize()
            continue
        p = m.group(3)
        lead = re.match(r'\s*<strong>(.*?)</strong>', p)
        lines = [text(x) for x in re.split(r'<br\s*/?>', re.sub(r'^\s*<strong>.*?</strong>', '', p, count=1))]
        lines = [x for x in lines if re.search(r'\w', x)]
        lead = text(lead.group(1)).rstrip('.') if lead else ''
        base = {'kind': 'labor', 'scope': scope, 'category': cat, 'source_url': url, 'source_date': TODAY, 'list_updated': updated}
        if scope == 'Nationwide' and lead and lead != 'Nationwide':
            out.append(dict(base, name=lead, description='; '.join(lines)))
            continue
        place = '' if lead == 'Nationwide' else lead
        for ln in lines:
            if re.match(r'(Do not|Only|Excludes?)\b', ln) and out:
                out[-1]['description'] = (out[-1]['description'] + ' ' + ln).strip(); continue
            loc, name = place, ln
            mm = re.match(r'(.+?) - (.+)', ln)
            if mm:
                loc = (mm.group(1) + (', ' + place if place else '')).strip(', ')
                name = mm.group(2)
            note = re.search(r'\(([^)]*)\)\s*$', name)
            out.append(dict(base, name=re.sub(r'\s*\([^)]*\)\s*$', '', name).strip(), location=loc,
                            description=note.group(1) if note else ''))
    return out


PARSERS = {'bds': parse_bds, 'afsc': parse_afsc, 'aflcio': parse_aflcio, 'afsc_all': parse_afsc_all}


def main():
    src_dir = sys.argv[sys.argv.index('--from-dir') + 1] if '--from-dir' in sys.argv else None
    status = 0
    for key, url in SOURCES.items():
        path = os.path.join(DATA, 'source_%s.json' % key)
        try:
            t = open(os.path.join(src_dir, key + '.html'), encoding='utf-8').read() if src_dir else fetch(url)
            entries = PARSERS[key](t, url)
        except Exception as e:
            print('%s: fetch or parse failed: %r' % (key, e)); status = 2; continue
        prev = json.load(open(path)) if os.path.exists(path) else None
        if prev and len(entries) < len(prev['entries']) / 2:
            print('%s: %d entries against %d before; previous file kept' % (key, len(entries), len(prev['entries']))); status = 2; continue
        strip = lambda es: [{k: v for k, v in e.items() if k not in ('source_date', 'first_seen')} for e in es]
        changed = not prev or strip(prev['entries']) != strip(entries)
        first = {e['name']: e.get('first_seen', e['source_date']) for e in prev['entries']} if prev else {}
        for e in entries:  # source_date: the day the source last listed the entry; first_seen: the first such day
            e['first_seen'] = first.get(e['name'], TODAY)
        doc = {'source': key, 'url': url, 'fetched': TODAY, 'entries': entries}
        tmp = path + '.tmp'
        json.dump(doc, open(tmp, 'w'), indent=1, ensure_ascii=False)
        os.replace(tmp, path)
        print('%s: %d entries%s' % (key, len(entries), ' (changed)' if changed else ''))
    sys.exit(status)


if __name__ == '__main__':
    main()
