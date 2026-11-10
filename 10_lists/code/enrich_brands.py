#!/usr/bin/env python3
"""Add each BDS target's subsidiaries and brands from Wikidata: every subsidiary (P355) of the company, and every item naming it as
parent organization (P749), directly or through other subsidiaries (a minority stake, P127, is left out), with an official website (P856) and no end date (P576).

    python3 -I 10_lists/code/enrich_brands.py     writes 10_lists/output/wikidata_brands.json

The company is found by name search and the choice is printed; TARGETS pins the item where the search picks wrongly. build.py adds
these names and domains to the entry (00_common/input/brands.json keeps its own, which are listed first). Wikidata allows about
1 request a second, and a 429 waits 65 s.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, '10_lists', 'output', 'wikidata_brands.json')
UA = 'boycott-ext/0.1 (list refresh; private research)'
# entry name in brands.json -> Wikidata item (or the search text)
TARGETS = {
    'Microsoft': 'Q2283', 'Google and Amazon (US)': ['Q20800404', 'Q3884'], 'Intel': 'Q248', 'DELL': 'Q27500963',
    'Hewlett Packard (HP)': ['Q21404084', 'Q19923099'], 'Siemens': 'Q81230', 'Chevron (including Caltex and Texaco brands)': 'Q319642',
    'Carrefour': 'Carrefour', 'AXA': 'AXA', 'Reebok': 'Reebok', 'Disney+': 'Disney+', 'Teva Pharmaceutical Industries': 'Teva Pharmaceutical Industries',
    'SodaStream': 'SodaStream', 'RE/MAX': 'RE/MAX', 'McDonald’s': "McDonald's", 'Coca Cola': 'The Coca-Cola Company', 'Burger King': 'Burger King',
    'Papa John’s': "Papa John's", 'Pizza Hut': 'Pizza Hut', "Domino's Pizza": "Domino's", 'WIX': 'Wix.com',
    'Booking/Airbnb/Expedia': ['Booking Holdings', 'Airbnb', 'Expedia Group'],
}


# domains Wikidata lists under a target but another target or no target owns today (Expedia's sites were never Microsoft's)
EXCLUDE = {'Microsoft': ('travelocity', 'trivago', 'hotels.com', 'orbitz', 'vrbo', 'ebookers', 'hotwire', 'cheaptickets', 'homeaway', 'findatour', 'expedia'),
           'Siemens': ('nokia',), 'Google and Amazon (US)': ('nasa.gov', 'bu.mp')}


def get(url):
    for i in range(6):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'}), timeout=90))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503, 504):
                raise
            time.sleep(65)
    raise RuntimeError(url)


def qid(text):
    if re.fullmatch(r'Q\d+', text):
        return text
    r = get('https://www.wikidata.org/w/api.php?action=wbsearchentities&format=json&language=en&limit=5&search=' + urllib.parse.quote(text))
    pick = next((x for x in r['search'] if re.search(r'compan|corporat|brand|chain|conglomerate|restaurant|firm|manufactur|insur|retail', x.get('description', ''), re.I)),
                r['search'][0] if r['search'] else None)
    print('  %s -> %s (%s)' % (text, pick and pick['id'], pick and pick.get('description', '')[:60]), flush=True)
    time.sleep(1.5)
    return pick['id'] if pick else None


def owned(root):
    rows = []
    for pattern in ('?x wdt:P749+ wd:%s' % root, 'wd:%s wdt:P355+ ?x' % root):  # two light queries in place of one UNION, which timed out
        q = ('SELECT DISTINCT ?x ?xLabel ?site WHERE { %s . ?x wdt:P856 ?site . FILTER NOT EXISTS { ?x wdt:P576 [] } '
             'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } LIMIT 600' % pattern)
        rows += get('https://query.wikidata.org/sparql?format=json&query=' + urllib.parse.quote(q))['results']['bindings']
        time.sleep(2)
    return rows


def host(u):
    h = urllib.parse.urlparse(u).hostname or ''
    return re.sub(r'^(www|www2|en|us|global)\.', '', h.lower())


def main():
    out = json.load(open(OUT)) if os.path.exists(OUT) else {}
    for name, roots in TARGETS.items():
        if name in out and '--all' not in sys.argv:
            continue
        print(name, flush=True)
        brands, domains, rows = [], [], []
        for r in ([roots] if isinstance(roots, str) else roots):
            root = qid(r)
            if not root:
                continue
            try:
                rows = owned(root)
            except Exception as e:
                print('  %s failed: %r; rerun to retry' % (root, e)); rows = None; break
            for b in rows:
                label = b['xLabel']['value']
                if re.fullmatch(r'Q\d+', label):
                    continue
                h = host(b['site']['value'])
                if any(x in h for x in EXCLUDE.get(name, ())):
                    continue
                if h and h not in domains:
                    domains.append(h)
                if len(label) >= 6 and label not in brands and not re.search(r'\(|operations|development|research|casual|garage|update|docs|academic|catalog|tracker|channel|translator|maps|news|ireland|canada|sweden|danmark|egypt|morocco|saudi|ukraine|israel|s\.r\.o|corp\.|ltd|gmbh', label, re.I):
                    brands.append(label)
            time.sleep(2)
        if rows is None:
            continue
        out[name] = {'brands': brands, 'domains': domains}
        print('  %d brands, %d domains' % (len(brands), len(domains)), flush=True)
        json.dump(out, open(OUT + '.tmp', 'w'), indent=1, ensure_ascii=False); os.replace(OUT + '.tmp', OUT)


if __name__ == '__main__':
    main()
