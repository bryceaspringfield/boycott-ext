#!/usr/bin/env python3
"""Load each built extension in headless Chromium and Firefox and check badges, banners, and blurs on local test pages.

    python3 -I 20_extension/code/test_ext.py OUTDIR

A local HTTP proxy answers every host, so a test visits www.sodastream.com or a .il address without leaving the node.
Prints one table row per check and exits 1 when a check fails.
"""
import asyncio
import json
import os
import socket
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
PORT = 8765
# Playwright's Firefox needs GLIBCXX_3.4.26, newer than Rocky 8's /lib64/libstdc++.so.6; a folder linking a newer copy goes first.
STDCXX = '/home/baspring/.cache/local_llm/stdcxx'

CARDS = {
    'bds': ['HP DeskJet 2755e Wireless Printer', 'Brother HL-L2350DW Laser Printer', 'SodaStream Terra Sparkling Water Maker',
            'Medjool Dates 1 lb, Product of Israel', 'Boat motor, 25 hp outboard', 'Coca-Cola Classic, 12 pack',
            'Gaza Cola, 24 cans', 'Puma Suede Classic sneakers', 'Google Pixel 9 Pro', 'Canon PIXMA TS3520 printer',
            'Caterpillar Inc. 320 excavator scale model', 'Microsoft Surface Laptop 7'],
    'labor': ['Vuse Alto Power Unit', 'Hilton Long Beach, 701 W Ocean Blvd', 'Hilton Boston Back Bay', 'T-Mobile prepaid SIM kit',
              'Juul starter kit', 'Nabisco Oreo Chocolate Sandwich Cookies. Made in Mexico', 'Nabisco Ritz Crackers',
              'Nabisco Wheat Thins. Made in USA'],
}
EXPECT_BLUR = {'bds': {0, 2, 3, 5}, 'labor': {0, 1, 3, 5, 6}}
# Chrome only: the popup options turned on, then the shop page and sites again.
OPTIONS = {'bds': {'pressure': True, 'divest': True, 'divest_db': True}, 'labor': {}}
EXPECT_BLUR_OPT = {'bds': {0, 2, 3, 5, 8, 9, 10, 11}, 'labor': {0, 1, 3, 5, 6}}
SITES_OPT = {'bds': [('github.com', '!', True), ('www.google.com', '!', True)], 'labor': []}
# host, expected badge, expected banner
SITES = {
    'bds': [('www.sodastream.com', '!', True), ('www.gov.il', '!', True), ('news.example.co.il', '!', True),
            ('www.democracynow.org', '✓', False), ('www.google.com', '!', False), ('www.example.com', '', False),
            ('www.adl.org', '!', True), ('cookcountydems.org', '!', True), ('www.gopro.com', '', False), ('www.jvpaction.org', '✓', False), ('investor.chevron.com', '!', True),
            ('github.com', '!', False), ('www.microsoft.com', '!', False), ('www.xbox.com', '!', True)],
    'labor': [('www.t-mobile.com', '!', True), ('www.example.com', '', False), ('www.gov.il', '', False)],
}

# host, expected banner class: red for priority boycott targets, yellow (caution) for pressure targets, orange (warn) for .il sites
TONES = {'www.sodastream.com': 'bx-target', 'www.gov.il': 'bx-warn', 'github.com': 'bx-caution', 'www.t-mobile.com': 'bx-target'}

# Search results: the result's class, for a boycott target, a supportive site, and an unlisted site.
SEARCH_EXPECT = ['bx-res bx-res-target', 'bx-res bx-res-support', '']

# Banners showing the BDS graphic: priority, organic, and pressure targets (github.com is a Microsoft site).
IMAGE_HOSTS = {'www.sodastream.com', 'github.com'}


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        host = (self.headers.get('Host') or '').split(':')[0]
        path = self.path.split(host, 1)[-1] if '://' in self.path else self.path
        if path.startswith('/search'):  # a results page in Google's markup: a boycott target, a supportive site, an unlisted site
            body = ''.join('<div class="MjjYud" id="r%d"><div class="g"><a href="%s"><h3>Result %d</h3></a></div></div>' % (i, u, i)
                           for i, u in enumerate(['http://www.sodastream.com/x', 'https://www.democracynow.org/', 'http://www.example.com/']))
        elif path.startswith('/shop'):
            lst = path.split('/')[-1]
            body = '<h1>Shop</h1>' + ''.join('<div class="product-card" id="c%d" style="width:300px;height:110px;border:1px solid #999;margin:6px">'
                                             '<h3>%s</h3><p>$19.99</p></div>' % (i, t) for i, t in enumerate(CARDS[lst]))
        else:
            body = '<h1>%s</h1><p>Test page.</p>' % host
        b = ('<!doctype html><html><head><meta charset="utf-8"><title>%s</title></head><body>%s</body></html>' % (host, body)).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


async def search_state(page):
    await page.goto('http://www.google.com/search?q=test')
    await page.wait_for_timeout(1500)
    return await page.evaluate("[0, 1, 2].map(i => document.getElementById('r' + i).className.replace('MjjYud', '').trim())")


async def page_state(page):
    return await page.evaluate('''() => ({
        banner: !!document.querySelector('.bx-banner'),
        img: !!(document.querySelector('.bx-img') || {}).naturalWidth,
        tone: (document.querySelector('.bx-banner') || {className: ''}).className.replace('bx-banner', '').trim(),
        blurred: [...document.querySelectorAll('.bx-blurred')].map(e => +e.id.slice(1)).filter(n => !isNaN(n)).sort((a,b)=>a-b),
        })''')


rows = []


def check(browser, lst, what, got, want):
    ok = got == want
    rows.append((browser, lst, what, json.dumps(got, ensure_ascii=False), json.dumps(want, ensure_ascii=False), 'ok' if ok else 'FAIL'))


async def run_chrome(pw, lst):
    ext = os.path.join(ROOT, '20_extension', 'output', '%s-chrome' % lst)
    ctx = await pw.chromium.launch_persistent_context(
        tempfile.mkdtemp(prefix='bxc_'), headless=True, channel='chromium',
        proxy={'server': 'http://127.0.0.1:%d' % PORT},
        args=['--disable-extensions-except=' + ext, '--load-extension=' + ext])
    sw = ctx.service_workers[0] if ctx.service_workers else await ctx.wait_for_event('serviceworker', timeout=20000)
    page = await ctx.new_page()
    async def sites(lst_sites, tag):
        for host, badge, banner in lst_sites:
            await page.goto('http://%s/' % host)
            await page.wait_for_timeout(1200)
            st = await page_state(page)
            b = await sw.evaluate('''async (h) => { const [t] = await chrome.tabs.query({url: 'http://' + h + '/*'});
                                       return t ? chrome.action.getBadgeText({tabId: t.id}) : 'no tab'; }''', host)
            check('chrome', lst, host + ' badge' + tag, b, badge)
            check('chrome', lst, host + ' banner' + tag, st['banner'], banner)
            if banner and host in TONES:
                check('chrome', lst, host + ' banner color' + tag, st['tone'], TONES[host])
                check('chrome', lst, host + ' banner image' + tag, st['img'], host in IMAGE_HOSTS)

    await sites(SITES[lst], '')
    await page.goto('http://shop.example.com/shop/' + lst)
    await page.wait_for_timeout(1500)
    st = await page_state(page)
    check('chrome', lst, 'shop blur', st['blurred'], sorted(EXPECT_BLUR[lst]))
    if lst == 'bds':
        check('chrome', lst, 'search results', await search_state(page), SEARCH_EXPECT)
        await sw.evaluate('() => chrome.storage.local.set({search_hide: true})')
        check('chrome', lst, 'search results hidden', (await search_state(page))[0], 'bx-res bx-res-target bx-res-hidden')
        await sw.evaluate('() => chrome.storage.local.set({search_hide: false})')
    await sw.evaluate('(o) => chrome.storage.local.set(o)', OPTIONS[lst])
    await sites(SITES_OPT[lst], ' (options on)')
    await page.goto('http://shop.example.com/shop/' + lst)
    await page.wait_for_timeout(1500)
    st = await page_state(page)
    check('chrome', lst, 'shop blur (options on)', st['blurred'], sorted(EXPECT_BLUR_OPT[lst]))
    await page.screenshot(path=os.path.join(OUT, 'shop_%s_chrome_options.png' % lst), full_page=True)
    await sw.evaluate('() => chrome.storage.local.clear()')
    await page.screenshot(path=os.path.join(OUT, 'shop_%s_chrome.png' % lst), full_page=True)
    await page.goto('http://www.sodastream.com/' if lst == 'bds' else 'http://www.t-mobile.com/')
    await page.wait_for_timeout(1000)
    await page.screenshot(path=os.path.join(OUT, 'banner_%s_chrome.png' % lst))
    ext_id = sw.url.split('/')[2]
    await page.goto('chrome-extension://%s/list.html' % ext_id)
    await page.wait_for_timeout(800)
    check('chrome', lst, 'list page rows > 10', await page.evaluate("document.querySelectorAll('tr').length > 10"), True)
    await page.goto('chrome-extension://%s/popup.html' % ext_id)
    await page.wait_for_timeout(800)
    check('chrome', lst, 'popup title', await page.evaluate("document.getElementById('title').textContent.length > 0"), True)
    check('chrome', lst, 'popup join and donate links', await page.evaluate("document.querySelectorAll('#give a').length"), 3 if lst == 'bds' else 7)
    check('chrome', lst, 'popup options', await page.evaluate("document.querySelectorAll('input[type=checkbox]').length"),
          4 + len(OPTIONS[lst]))
    await page.screenshot(path=os.path.join(OUT, 'popup_%s_chrome.png' % lst))
    await ctx.close()


async def rdp_install(port, path):
    """Install a temporary add-on through Firefox's remote debugging protocol (length-prefixed JSON packets)."""
    r, w = await asyncio.open_connection('127.0.0.1', port)

    async def recv():
        n = b''
        while not n.endswith(b':'):
            n += await r.readexactly(1)
        return json.loads(await r.readexactly(int(n[:-1])))

    def send(o):
        d = json.dumps(o).encode()
        w.write(str(len(d)).encode() + b':' + d)

    await recv()
    send({'to': 'root', 'type': 'getRoot'})
    root = await recv()
    send({'to': root['addonsActor'], 'type': 'installTemporaryAddon', 'addonPath': path})
    res = await recv()
    w.close()
    return res


async def run_firefox(pw, lst):
    ext = os.path.join(ROOT, '20_extension', 'output', '%s-firefox' % lst)
    s = socket.socket(); s.bind(('127.0.0.1', 0)); dport = s.getsockname()[1]; s.close()
    ctx = await pw.firefox.launch_persistent_context(
        tempfile.mkdtemp(prefix='bxf_'), headless=True, proxy={'server': 'http://127.0.0.1:%d' % PORT},
        args=['-start-debugger-server', str(dport)],
        env=dict(os.environ, LD_LIBRARY_PATH=STDCXX + ':' + os.environ.get('LD_LIBRARY_PATH', '')),
        firefox_user_prefs={'devtools.debugger.remote-enabled': True, 'devtools.debugger.prompt-connection': False,
                            'devtools.chrome.enabled': True, 'extensions.manifestV3.enabled': True,
                            'network.proxy.allow_hijacking_localhost': True,
                            'network.stricttransportsecurity.preloadlist': False, 'dom.security.https_first': False})
    res = None
    for _ in range(20):
        try:
            res = await rdp_install(dport, ext); break
        except OSError:
            await asyncio.sleep(0.5)
    check('firefox', lst, 'install', 'addon' in (res or {}), True)
    page = await ctx.new_page()
    for host, badge, banner in SITES[lst]:
        await page.goto('http://%s/' % host)
        await page.wait_for_timeout(1500)
        st = await page_state(page)
        check('firefox', lst, host + ' banner', st['banner'], banner)
        if banner and host in TONES:
            check('firefox', lst, host + ' banner color', st['tone'], TONES[host])
            check('firefox', lst, host + ' banner image', st['img'], host in IMAGE_HOSTS)
    if lst == 'bds':
        check('firefox', lst, 'search results', await search_state(page), SEARCH_EXPECT)
    await page.goto('http://shop.example.com/shop/' + lst)
    await page.wait_for_timeout(2000)
    st = await page_state(page)
    check('firefox', lst, 'shop blur', st['blurred'], sorted(EXPECT_BLUR[lst]))
    await page.screenshot(path=os.path.join(OUT, 'shop_%s_firefox.png' % lst), full_page=True)
    await ctx.close()


async def main():
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    srv.handle_error = lambda *a: None  # Firefox's own background HTTPS requests hit the proxy and drop
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    async with async_playwright() as pw:
        for lst in ('bds', 'labor'):
            for fn in [f for f in (run_chrome, run_firefox) if os.environ.get('BX_ONLY', f.__name__[4:]) == f.__name__[4:]]:
                try:
                    await fn(pw, lst)
                except Exception as e:
                    rows.append((fn.__name__[4:], lst, 'run', repr(e)[-1500:], '', 'FAIL'))
    for r in rows:
        print('\t'.join(r))
    bad = sum(r[-1] == 'FAIL' for r in rows)
    print('%d checks, %d failed' % (len(rows), bad))
    sys.exit(1 if bad else 0)


asyncio.run(main())
