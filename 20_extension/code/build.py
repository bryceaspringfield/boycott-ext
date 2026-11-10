#!/usr/bin/env python3
"""Build the two extensions for Firefox and Chrome from 20_extension/code/ext/, 00_common/input/, and 10_lists/output/.

    python3 -I 20_extension/code/build.py   writes 20_extension/output/<list>-<browser>/ and 20_extension/output/<list>-<browser>-<version>.zip

The version is the date of the lists (YYYY.M.D), so each daily refresh which changes a list yields a new version.
"""
import datetime as dt
import json
import os
import re
import shutil
import struct
import sys
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, '10_lists', 'output')  # the fetched lists
INP = os.path.join(ROOT, '00_common', 'input')  # the hand-edited files
DIST = os.path.join(ROOT, '20_extension', 'output')
EXT_FILES = ['match.js', 'background.js', 'content.js', 'content.css', 'popup.html', 'popup.js', 'popup.css',
             'list.html', 'list.js', 'list.css']

# Product cards on shopping and travel sites; a card naming a listed brand gets blurred.
CARD_SELECTORS = [
    '[data-component-type="s-search-result"]', '#centerCol', '#ppd', '.a-carousel-card',  # Amazon
    '[data-item-id]', '[data-testid="list-view"] > div',  # Walmart
    '[data-test="@web/site-top-of-funnel/ProductCardWrapper"]', '[data-test="product-details"]',  # Target
    'li.s-item', 'li.s-card', '.x-item-title',  # eBay
    'li.sku-item', '.sku-item', '.shop-product-title',  # Best Buy
    '[data-testid="property-card"]', '[data-stid="lodging-card-responsive"]', '[data-testid="card-container"]',  # Booking, Expedia, Airbnb
    '.product-tile', '.product-card', '.product-item', '.productCard', '[class*="ProductCard"]', '[class*="product-card"]',
    '[itemtype*="schema.org/Product"]', '[data-testid*="product-card"]', '[data-product-id]',
]

LISTS = {
    'bds': {
        'title': 'BDS Boycott Helper',
        'description': 'Flags BDS boycott, pressure, and divestment targets, named organizations, and .il sites, and suggests alternatives. All matching runs in the browser.',
        'sources': [('bds', 'BDS movement, Guide to BDS Boycott'), ('afsc', 'AFSC Investigate, BDS divestment shortlist'),
                    ('afsc_all', 'AFSC Investigate, full divestment database')],
        'orgs': 'named_orgs_bds.json',
        'kind_labels': {'boycott': 'BDS consumer boycott target', 'organic': 'BDS-supported grassroots boycott',
                        'pressure': 'BDS pressure target', 'divest': 'BDS divestment target (AFSC)',
                        'divest_db': 'AFSC divestment database'},
        # Popup options, off by default: each adds the banner and blur to a kind, or (gated) matches the kind at all.
        'options': [('pressure', 'Also banner and blur pressure targets'),
                    ('divest', 'Also banner and blur divestment targets'),
                    ('divest_db', 'Include AFSC\'s full divestment database ({n_divest_db} more companies)')],
        'optional_kinds': {'pressure': 'pressure', 'divest': 'divest', 'divest_db': 'divest'},
        'gated_kinds': {'divest_db': 'divest_db'},
        'banner_kinds': ['boycott', 'organic'],
        # Red banners for the priority consumer and grassroots (organic) boycotts; pressure and divestment targets get yellow ones (2026-11-09).
        'red_kinds': ['boycott', 'organic'],
        # A copy of BDS's target graphic, shown on every red banner; downloaded 2026-11-09 from the source below.
        # The graphic shows the priority, organic, and pressure targets, so their banners show it (2026-11-09).
        'image_kinds': ['boycott', 'organic', 'pressure'],
        # Small text at the popup's foot (2026-11-09): joining DSA, and funds to give to.
        'give': [('Join DSA', 'https://dsausa.org/join'), ('Palestine Children\'s Relief Fund', 'https://www.pcrf.net/donate'),
                 ('UNRWA', 'https://www.unrwausa.org/donate')],
        'give_tail': '.',
        'red_image': {'file': 'bds_targets.png', 'alt': 'BDS boycott targets, September 2025',
                      'source_url': 'https://bdsmovement.net/sites/default/files/inline-images/September%202025%20%281%29.png'},
        'blur_kinds': ['boycott', 'organic'],
        'warn_il': True,
        'colors': ('#000000', '#ffffff', '#149954', '#e4312b'),
    },
    'labor': {
        'title': 'Union Boycott Helper',
        'description': 'Flags companies, products, and places on the AFL-CIO boycott list and suggests alternatives. All matching runs in the browser.',
        'sources': [('aflcio', 'AFL-CIO Boycott List')],
        'orgs': 'named_orgs_labor.json',
        'kind_labels': {'labor': 'AFL-CIO boycott'},
        'options': [],
        'optional_kinds': {}, 'gated_kinds': {},
        'banner_kinds': ['labor'],
        'red_kinds': ['labor'],
        'red_image': None,
        # Labor gifts go straight to unions, reform caucuses, and strike funds (2026-11-09).
        'give': [('Join DSA', 'https://dsausa.org/join'), ('DSA Labor', 'https://act.dsausa.org/donate/strike_solidarity_fund_2022/'), ('UAW', 'https://uaw.org/'),
                 ('UE', 'https://www.ueunion.org/'), ('SBWU', 'https://www.paypal.com/ncp/payment/5AFGEN89WKKCN'),
                 ('ALU', 'https://secure.actblue.com/donate/alu-emailbutton'), ('TDU', 'https://www.tdu.org/donate')],
        'give_tail': ', or local strike funds.',
        'image_kinds': [],
        'blur_kinds': ['labor'],
        'warn_il': False,
        'colors': ('#000000', '#ffffff', '#000000', '#d40000'),
    },
}
LABELS = {'target': 'Listed company', 'warn': 'Warning', 'support': 'Supportive site'}
PRODUCT_PAGE_SELECTORS = ['#ppd', '#centerCol', '[data-test="product-details"]', '[data-testid="product-title"]']
DIVEST_KINDS = ('divest', 'divest_db')
IL_ITEM = {'name': 'Israeli (.il) website', 'reason': 'The site uses the Israeli country domain.', 'domains': []}


def default_brands(name):
    """An entry absent from brands.json matches its own name, and a grouped entry ("Group: A, B and C") each member."""
    if ':' in name:
        parts = name.split(':', 1)[1].replace(' and ', ', ').split(',')
        return [p.strip() for p in parts if len(p.strip()) > 3]
    return [name] if len(name) > 3 else []


SUFFIX = re.compile(r'\s*(\(\d{4}\)|\b(inc|corp|co|ltd|plc|ag|sa|s\.a\.|spa|nv|se|asa|bm|lp|a/s|ab|oyj|sab de cv|holdings?|hldgs|'
                    r'corporation|company|limited|group))\.?$', re.I)


def legal_base(name):
    """A company's name less its legal suffixes: "Caterpillar Inc" gives "Caterpillar"."""
    while SUFFIX.search(name):
        name = SUFFIX.sub('', name).strip(' ,-')
    return name


def norm(x):
    return x.lower().replace('\u2019', "'").strip()


def dedupe(entries):
    """One company, one row. Repeats inside an entry go (case and apostrophe style ignored). A name or domain an entry shares with an
    entry of a higher rank (boycott, organic, pressure, then the divestment lists) is dropped from the lower one, which records
    `same_as` and keeps AFSC's reason; a lower entry left with neither brands nor domains stays as a listed company."""
    rank = {'boycott': 0, 'organic': 1, 'pressure': 2, 'divest': 3, 'divest_db': 4}
    held_b, held_d = {}, {}
    for e in sorted(entries, key=lambda e: rank.get(e['kind'], 9)):
        for k, held in (('brands', held_b), ('domains', held_d)):
            keep, seen = [], set()
            for x in e.get(k, []):
                n = norm(x)
                if n in seen:
                    continue
                seen.add(n)
                if n in held and held[n] != e['name']:
                    e.setdefault('same_as', [])
                    if held[n] not in e['same_as']:
                        e['same_as'].append(held[n])
                    continue
                keep.append(x)
            e[k] = keep
            for x in keep:
                held.setdefault(norm(x), e['name'])
    return entries


def entries_for(key, cfg, brands):
    out, seen = [], set()
    wd_path = os.path.join(DATA, 'wikidata_brands.json')
    wd = json.load(open(wd_path)) if os.path.exists(wd_path) else {}  # enrich_brands.py: subsidiaries and brands from Wikidata
    domains = json.load(open(os.path.join(DATA, 'company_domains.json'))) if os.path.exists(os.path.join(DATA, 'company_domains.json')) else {}
    for src, _ in cfg['sources']:
        for e in json.load(open(os.path.join(DATA, 'source_%s.json' % src)))['entries']:
            if e['kind'] == 'divest_db' and e['name'] in seen:
                continue  # the shortlist's companies keep their shortlist entry
            seen.add(e['name'])
            b = brands.get(e['name'])
            e = dict(e)
            if e['kind'] in DIVEST_KINDS and not b:
                base = legal_base(e['name'])
                d = domains.get(e['source_url'], {})  # a name-search match ships only once marked confirmed
                e['domains'] = d.get('domains', []) if d.get('method') == 'wikidata ticker' or d.get('confirmed') else []
                e['brands'] = [base] if len(base) >= 4 else []
                e['brands_derived'] = True
            else:
                e['domains'] = b['domains'] if b else []
                e['brands'] = b['brands'] if b else default_brands(e['name'])
            w = wd.get(e['name'])
            if w and b:  # the hand-kept names come first, Wikidata's after them
                b = dict(b, brands=b['brands'] + w['brands'], domains=b['domains'] + w['domains'])
                if b.get('pressure_split'):
                    ps0 = b['pressure_split']
                    b['pressure_split'] = dict(ps0, brands=ps0['brands'] + w['brands'], domains=ps0['domains'] + w['domains'])
                if not b.get('pressure_split'):  # a split company's gaming entry keeps its own names; Wikidata's go to the pressure entry
                    e['domains'], e['brands'] = b['domains'], b['brands']
            e['alternatives'] = (b or {}).get('alternatives', [])
            for k in ('origin', 'origin_pattern'):
                if b and b.get(k):
                    e[k] = b[k]
            if b and b.get('pressure_split'):
                ps = b['pressure_split']
                out.append(dict(e, kind='pressure', name=ps['name'], short=ps['name'], domains=ps['domains'], brands=ps['brands'],
                                alternatives=ps.get('alternatives', []), note='', owner=ps.get('owner', ''),
                                owned_sites=ps.get('owned_sites', {})))
            if b and b.get('short'):
                e['short'] = b['short']
            if b and b.get('note'):
                e['note'] = b['note']
            if b and b.get('boycott_name'):  # the boycott part of a split company (Xbox), worded as the BDS page words it
                e['name'], e['short'], e['description'] = b['boycott_name'], b['boycott_name'], b['boycott_description']
            out.append(e)
    return dedupe(out)


def png(size, colors, kind):
    """A square icon of three stripes and a triangle at the hoist, for BDS; the union icon is ext/img/labor_<size>.png."""
    c = [tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in colors]
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            if kind == 'bds':
                px = c[0] if y < size / 3 else c[1] if y < 2 * size / 3 else c[2]
                if x < (size / 2) * (1 - abs(2 * y / size - 1)):
                    px = c[3]
            else:
                px = c[3] if x + y < size - 1 else c[0]  # unused: the union extension ships ext/img/labor_<size>.png
            row += bytes(px) + b'\xff'
        rows.append(bytes(row))
    raw = zlib.compress(b''.join(rows), 9)
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)) + chunk(b'IDAT', raw) + chunk(b'IEND', b'')


def manifest(key, cfg, browser, version):
    m = {
        'manifest_version': 3,
        'name': cfg['title'],
        'version': version,
        'description': cfg['description'],
        'icons': {str(s): 'icons/%d.png' % s for s in (16, 32, 48, 128)},
        'permissions': ['storage', 'tabs'],
        'host_permissions': ['<all_urls>'],
        'action': {'default_popup': 'popup.html', 'default_title': cfg['title'],
                   'default_icon': {str(s): 'icons/%d.png' % s for s in (16, 32)}},
        'content_scripts': [{'matches': ['http://*/*', 'https://*/*'], 'js': ['match.js', 'content.js'],
                             'css': ['content.css'], 'run_at': 'document_idle'}],
    }
    if browser == 'firefox':
        m['background'] = {'scripts': ['match.js', 'background.js']}
        m['browser_specific_settings'] = {'gecko': {'id': '%s-helper@boycott-ext' % key, 'strict_min_version': '140.0',
                                                    'data_collection_permissions': {'required': ['none']}}}
    else:
        m['background'] = {'service_worker': 'background.js'}
        m['minimum_chrome_version'] = '116'
    return m


def main():
    brands_all = json.load(open(os.path.join(INP, 'brands.json')))
    built = []
    for key, cfg in LISTS.items():
        srcs = [json.load(open(os.path.join(DATA, 'source_%s.json' % s))) for s, _ in cfg['sources']]
        generated = max(s['fetched'] for s in srcs)
        d = dt.date.fromisoformat(generated)
        version = '%d.%d.%d' % (d.year, d.month, d.day)
        orgs = json.load(open(os.path.join(INP, cfg['orgs'])))
        keep = lambda rows: [r for r in rows if orgs.get('include_proposed', True) or not r['status'].startswith('proposed')]
        db = {
            'list': key, 'title': cfg['title'], 'generated': generated,
            'sources': [{'name': n, 'url': s['url'], 'fetched': s['fetched']} for (k, n), s in zip(cfg['sources'], srcs)],
            'entries': entries_for(key, cfg, brands_all.get(key, {})),
            'orgs': {'warn': keep(orgs['warn']), 'support': keep(orgs['support']), 'warn_patterns': orgs.get('warn_patterns', [])},
            'labels': LABELS, 'kind_labels': cfg['kind_labels'],
            'config': {'warn_il': cfg['warn_il'], 'il_item': IL_ITEM, 'banner_kinds': cfg['banner_kinds'], 'red_kinds': cfg['red_kinds'], 'red_image': cfg['red_image'], 'image_kinds': cfg['image_kinds'], 'give': cfg['give'], 'give_tail': cfg['give_tail'],
                       'blur_kinds': cfg['blur_kinds'], 'card_selectors': CARD_SELECTORS,
                       'product_page_selectors': PRODUCT_PAGE_SELECTORS, 'optional_kinds': cfg['optional_kinds'],
                       'gated_kinds': cfg['gated_kinds']},
        }
        n = {'n_divest_db': sum(e['kind'] == 'divest_db' for e in db['entries'])}
        db['config']['options'] = [{'key': k, 'label': label.format(**n)} for k, label in cfg['options']]
        for browser in ('firefox', 'chrome'):
            out = os.path.join(DIST, '%s-%s' % (key, browser))
            shutil.rmtree(out, ignore_errors=True)
            os.makedirs(os.path.join(out, 'icons'))
            for f in EXT_FILES:
                shutil.copy(os.path.join(ROOT, '20_extension', 'code', 'ext', f), out)
            if cfg['red_image']:
                shutil.copy(os.path.join(ROOT, '20_extension', 'code', 'ext', 'img', cfg['red_image']['file']), out)
            for s in (16, 32, 48, 128):
                ico = os.path.join(ROOT, '20_extension', 'code', 'ext', 'img', '%s_%d.png' % (key, s))  # a drawn icon where one exists
                if os.path.exists(ico):
                    shutil.copy(ico, os.path.join(out, 'icons', '%d.png' % s))
                else:
                    open(os.path.join(out, 'icons', '%d.png' % s), 'wb').write(png(s, cfg['colors'], key))
            json.dump(db, open(os.path.join(out, 'db.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
            json.dump(manifest(key, cfg, browser, version), open(os.path.join(out, 'manifest.json'), 'w'), indent=1)
            z = os.path.join(DIST, '%s-%s-%s.%s' % (key, browser, version, 'xpi' if browser == 'firefox' else 'zip'))
            for old in os.listdir(DIST):
                if old.startswith('%s-%s-' % (key, browser)) and old.endswith(('.xpi', '.zip')):
                    os.remove(os.path.join(DIST, old))
            with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
                for dp, _, fs in os.walk(out):
                    for f in sorted(fs):
                        zf.write(os.path.join(dp, f), os.path.relpath(os.path.join(dp, f), out))
            built.append(z)
        print('%s: %d entries, %d warn, %d support, version %s' % (key, len(db['entries']), len(db['orgs']['warn']),
                                                                   len(db['orgs']['support']), version))
    print('\n'.join(built))


if __name__ == '__main__':
    sys.exit(main())
