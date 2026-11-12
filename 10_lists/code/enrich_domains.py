#!/usr/bin/env python3
"""Find the official website of each AFSC company and cache it in 10_lists/output/company_domains.json.

    python3 -I 10_lists/code/enrich_domains.py

For each company not yet cached: read its stock tickers from its AFSC page (one request every 2 s), then ask Wikidata for the
official website (P856) of the item listing that ticker (P414 qualifier P249); a company with no ticker match is searched by
name, and a result is kept only when its description names a business. 00_common/input/brands.json overrides any domain found here.
"""
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, '10_lists', 'output')
CACHE = os.path.join(DATA, 'company_domains.json')
UA = 'boycott-ext/0.1 (https://github.com/bryceaspringfield/boycott-ext; list refresh)'  # Wikimedia answers 429 to an agent naming no URL or contact
BUSINESS = re.compile(r'compan|corporat|manufactur|bank|group|firm|conglomerate|contractor|retail|provider|insur|holding|'
                      r'enterprise|producer|developer|operator|airline|shipping|investment|business|maker|supplier', re.I)
SUFFIX = re.compile(r'\s*\b(inc|corp|co|ltd|plc|ag|sa|s\.a\.|spa|nv|se|asa|bm|lp|a/s|ab|oyj|sab de cv|holdings?|hldgs|'
                    r'corporation|company|limited)\.?$', re.I)


def get(url, accept='text/html'):
    for i in range(4):  # a 429 waits 65 s: Wikidata's query service allowed 1 request a minute on 2026-11-08
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': accept})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == 3:
                raise
            time.sleep(65)


def save(cache):
    tmp = CACHE + '.tmp'
    json.dump(dict(sorted(cache.items())), open(tmp, 'w'), indent=1, ensure_ascii=False)
    os.replace(tmp, CACHE)


def host(u):
    h = urllib.parse.urlparse(u).hostname or ''
    return re.sub(r'^www\d?\.', '', h.lower())


def tickers(page):
    return re.findall(r'<div class="v1">([^<]*)</div><span class="separator">:</span><div class="v2">([^<]*)</div>', page)


def by_ticker(syms):
    vals = ' '.join('"%s"' % s.replace('"', '') for s in syms)
    q = ('SELECT ?item ?sym ?site ?lab WHERE { VALUES ?sym { %s } ?item p:P414 ?st . ?st pq:P249 ?sym . ?item wdt:P856 ?site . '
         'OPTIONAL { ?item rdfs:label ?lab FILTER(lang(?lab) = "en") } }' % vals)
    d = json.loads(get('https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(q), 'application/sparql-results+json'))
    out = {}
    for b in d['results']['bindings']:
        out.setdefault(b['sym']['value'], []).append((b.get('lab', {}).get('value', ''), host(b['site']['value'])))
    return out


def by_name(name):
    base = name
    while SUFFIX.search(base):
        base = SUFFIX.sub('', base).strip(' ,')
    d = json.loads(get('https://www.wikidata.org/w/api.php?action=wbsearchentities&format=json&language=en&limit=3&search='
                       + urllib.parse.quote(base), 'application/json'))
    for r in d.get('search', []):
        if not BUSINESS.search(r.get('description', '')):
            continue
        e = json.loads(get('https://www.wikidata.org/wiki/Special:EntityData/%s.json' % r['id'], 'application/json'))
        claims = e['entities'][r['id']]['claims'].get('P856', [])
        sites = {host(c['mainsnak']['datavalue']['value']) for c in claims if 'datavalue' in c['mainsnak']}
        if sites:
            return sites, r['id'], r.get('description', '')
    return set(), None, ''


def words(name):
    stop = {'the', 'of', 'and', 'group', 'holdings', 'international', 'company', 'corporation', 'inc', 'ltd', 'corp', 'co', 'plc', 'sa'}
    return {w for w in re.findall(r'[a-z0-9]+', name.lower()) if len(w) > 2 and w not in stop}


def same_company(label, name):
    return bool(words(label) & words(name))


def main():
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    companies = {}
    for src in ('afsc', 'afsc_all'):
        p = os.path.join(DATA, 'source_%s.json' % src)
        if os.path.exists(p):
            for e in json.load(open(p))['entries']:
                companies[e['source_url']] = e['name']
    todo = [u for u in companies if u not in cache or 'checked' not in cache[u]]
    print('%d companies, %d to look up' % (len(companies), len(todo)))
    for u in todo:  # one AFSC request every 2 s: the site's limit is unmeasured
        try:
            if u in cache:
                continue
            cache[u] = {'name': companies[u], 'tickers': [list(t) for t in tickers(get(u))]}
            if len(cache) % 25 == 0:
                save(cache)
        except Exception as e:
            print('page failed', u, repr(e)[:100])
        time.sleep(2)
    save(cache)
    syms = sorted({t[1] for u in todo if u in cache for t in cache[u]['tickers']})
    found = {}
    for i in range(0, len(syms), 400):  # one query for every ticker: the query service's limit binds per request
        found.update(by_ticker(syms[i:i + 400]))
    for u in todo:
        if u not in cache:
            continue
        c = cache[u]
        doms = set()
        for _, s in c['tickers']:  # one symbol can list different companies on different exchanges: the names must share a word
            doms |= {h for lab, h in found.get(s, []) if same_company(lab, c['name'])}
        if doms:
            c.update(domains=sorted(doms), method='wikidata ticker')
        else:
            try:
                doms, qid, desc = by_name(c['name'])
            except Exception as e:
                doms, qid, desc = set(), None, repr(e)[:80]
            c.update(domains=sorted(doms), method='wikidata name search' if doms else 'none', wikidata=qid, wikidata_description=desc)
            time.sleep(1)
        c['checked'] = time.strftime('%Y-%m-%d')
    save(cache)
    n = sum(bool(cache[u].get('domains')) for u in companies if u in cache)
    print('%d of %d companies have a domain' % (n, len(companies)))


if __name__ == '__main__':
    main()
