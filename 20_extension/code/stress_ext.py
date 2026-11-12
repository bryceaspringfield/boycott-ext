#!/usr/bin/env python3
"""Stress test of the boycott extensions' matching in headless Chromium, on the shipped db.json of each list.

    python3 -I 20_extension/code/stress_ext.py          prints one line a check and a summary

Checks: (1) every listed domain, and a subdomain of it, classifies as listed (recall); (2) none of 200 popular sites unrelated to a
list classifies (false positives); (3) 20,000 product-card texts match in under 2 s and a 200,000-character text in under 1 s (a
brand pattern must not backtrack); (4) 100,000 host classifications run in under 5 s.
"""
import json, os, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, '20_extension', 'output')
POPULAR = """wikipedia.org nytimes.com bbc.com cnn.com theguardian.com washingtonpost.com reddit.com twitter.com x.com facebook.com instagram.com
tiktok.com netflix.com spotify.com apple.com icloud.com adobe.com salesforce.com oracle.com ibm.com cisco.com nvidia.com amd.com qualcomm.com
samsung.com sony.com lg.com panasonic.com lenovo.com asus.com acer.com logitech.com canon.com nikon.com bose.com sonos.com
walmart.com target.com costco.com homedepot.com lowes.com bestbuy.com ikea.com etsy.com ebay.com wayfair.com chewy.com kroger.com
aldi.com lidl.com tesco.com sainsburys.co.uk asda.com waitrose.com morrisons.com ocado.com
nike.com adidas.com puma.com newbalance.com underarmour.com hm.com zara.com uniqlo.com gap.com levi.com patagonia.com
mcdonalds-fan.example kfc.com subway.com starbucks.com dunkindonuts.com chipotle.com tacobell.com wendys.com panerabread.com
pepsi.com nestle.com unilever.com kraft.com generalmills.com kelloggs.com danone.com mars.com hersheys.com
toyota.com honda.com ford.com gm.com tesla.com bmw.com mercedes-benz.com volkswagen.com volvo.com
bankofamerica.com chase.com wellsfargo.com citi.com paypal.com stripe.com venmo.com visa.com mastercard.com
github.com gitlab.com bitbucket.org stackoverflow.com npmjs.com pypi.org docker.com kubernetes.io python.org rust-lang.org golang.org mozilla.org
firefox.com wordpress.com wordpress.org squarespace.com shopify.com godaddy.com cloudflare.com fastly.com vercel.com netlify.com heroku.com digitalocean.com
zoom.us slack.com notion.so dropbox.com box.com trello.com asana.com atlassian.com figma.com canva.com
coursera.org edx.org khanacademy.org duolingo.com udemy.com mit.edu harvard.edu stanford.edu
protonmail.com proton.me duckduckgo.com brave.com signal.org telegram.org whatsapp.com
imdb-fan.example rottentomatoes.com goodreads.com yelp.com tripadvisor.com lonelyplanet.com kayak-fan.example
irs.gov usa.gov nih.gov cdc.gov nasa.gov un.org who.int europa.eu
bookshop.org gazacola.com fairbnb.coop libreoffice.org codeberg.org ubuntu.org linuxmint.com archlinux.org debian.org
dsausa.org uaw.org ueunion.org tdu.org aflcio.org seiu.org teamsters.org""".split()
# a popular site the lists name on purpose: host -> reason
FPS_ALLOWED = {'ibm.com': 'AFSC divestment shortlist', 'github.com': 'owned by Microsoft, a pressure target', 'npmjs.com': 'owned by GitHub, so by Microsoft',
               'goodreads.com': 'owned by Amazon, a pressure target', 'un.org': 'named supportive organization', 'dsausa.org': 'named supportive organization',
               'target.com': 'on the AFL-CIO boycott list', 'starbucks.com': 'on the AFL-CIO boycott list', 'aflcio.org': 'named supportive organization'}

def main():
    fails, total = [], 0
    def check(name, ok, detail=''):
        nonlocal total
        total += 1
        print(('PASS' if ok else 'FAIL') + '\t' + name + '\t' + str(detail)[:300], flush=True)
        if not ok: fails.append(name)
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, channel='chromium', args=['--no-sandbox'])
        for key in ('bds', 'labor'):
            d = os.path.join(OUT, key + '-chrome')
            db = open(os.path.join(d, 'db.json')).read()
            page = b.new_page(); page.set_content('<html></html>')
            page.evaluate("(t) => { window.__db = URL.createObjectURL(new Blob([t])); window.chrome = {tabs: {}, runtime: {getURL: () => window.__db}, storage: {local: {get: (d, cb) => cb(d)}}}; }", db)
            page.add_script_tag(content=open(os.path.join(d, 'match.js')).read())
            page.evaluate("async () => { window.DB = await BX.loadDb(); }")
            st = {}
            allOn = "(() => { const db = DB; const st = BX.defaults(db); for (const k of Object.keys(st)) st[k] = true; return st; })()"
            # (1) recall
            miss = page.evaluate("""() => { const db = DB, st = (""" + allOn + """); const miss = [];
              const lists = [...db.entries, ...(db.orgs.warn || []), ...(db.orgs.support || [])];
              for (const e of lists) for (const d of e.domains || []) for (const h of [d, 'sub.' + d]) {
                const c = BX.classify('https://' + h + '/x', db, st);
                if (!c) miss.push(h + ' (' + e.name + ')'); }
              return miss; }""")
            check(key + ': every listed domain and a subdomain classify', not miss, miss[:8])
            # (2) false positives
            fps = page.evaluate("""(hosts) => { const db = DB, st = BX.defaults(db); const out = [];
              for (const h of hosts) { const c = BX.classify('https://www.' + h + '/', db, st); if (c) out.push(h + ' -> ' + c.level + ':' + c.item.name); }
              return out; }""", POPULAR)
            fps = [f for f in fps if f.split(' ')[0] not in FPS_ALLOWED]
            check(key + ': popular unrelated sites not flagged at the default settings (%d tested)' % len(POPULAR), not fps, fps)
            allfps = page.evaluate("""(hosts) => { const db = DB, st = (""" + allOn + """); const out = [];
              for (const h of hosts) { const c = BX.classify('https://www.' + h + '/', db, st); if (c) out.push(h + ' -> ' + c.item.kind + ':' + c.item.name); }
              return out; }""", POPULAR)
            print('INFO\t' + key + ': flagged with every option on (AFSC divestment database), for review\t' + '; '.join(allfps), flush=True)
            # (3) text matching speed and backtracking
            t = page.evaluate("""() => { const db = DB, st = (""" + allOn + """); const words = ['laptop','Surface','shoes','Intel Core','cola','pizza','bag','phone','Dell XPS','charger','kettle','HP printer'];
              const cards = []; for (let i = 0; i < 20000; i++) cards.push(words[i % 12] + ' ' + words[(i * 7) % 12] + ' model ' + i + ' black, free shipping');
              let t0 = performance.now(); let n = 0; for (const c of cards) if (BX.matchText(c, db, st)) n++; const t1 = performance.now() - t0;
              const long = ('word ' .repeat(40000)); t0 = performance.now(); BX.matchText(long, db, st); const t2 = performance.now() - t0;
              const nasty = 'a'.repeat(100000) + '-' + 'HP'.repeat(50000); t0 = performance.now(); BX.matchText(nasty, db, st); const t3 = performance.now() - t0;
              return [t1, n, t2, t3]; }""")
            check(key + ': 20,000 card texts in under 2 s', t[0] < 2000, '%.0f ms, %d matched' % (t[0], t[1]))
            check(key + ': a 200,000-character text in under 1 s', t[2] < 1000, '%.0f ms' % t[2])
            check(key + ': a repetitive 200,000-character text in under 1 s', t[3] < 1000, '%.0f ms' % t[3])
            # (4) host classification speed
            t = page.evaluate("""() => { const db = DB, st = (""" + allOn + """); const t0 = performance.now();
              for (let i = 0; i < 100000; i++) BX.classify('https://shop' + (i % 977) + '.example' + i + '.com/p?q=' + i, db, st);
              return performance.now() - t0; }""")
            check(key + ': 100,000 host classifications in under 5 s', t < 5000, '%.0f ms' % t)
            page.close()
        b.close()
    print('SUMMARY\t%d of %d passed' % (total - len(fails), total))
    return 1 if fails else 0

if __name__ == '__main__':
    sys.exit(main())
