// On each page: a banner on a listed or named site, and a blur over product cards naming a listed brand. Nothing leaves the browser.
(async () => {
  const db = await BX.loadDb();
  const st = await BX.settings(db);
  const c = BX.classify(location.href, db, st);

  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
  const link = (href, text) => { const a = el('a', null, text); a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a; };

  if (st.banner && c && BX.wantsBanner(c, db, st) && window.top === window) {
    const bar = el('div', 'bx-banner bx-' + BX.tone(c, db));
    const it = c.item;
    const ri = db.config.red_image;
    if (ri && c.level === 'target' && db.config.image_kinds.includes(it.kind)) {
      const im = el('img', 'bx-img');
      im.alt = ri.alt; im.title = ri.alt + '. Click to enlarge.';
      im.onclick = () => im.classList.toggle('bx-big');
      BX.api.runtime.sendMessage({ type: 'bx-img' }, u => { if (u) im.src = u; });
      bar.append(im);
    }
    bar.append(el('strong', null, BX.label(c, db) + ': ' + it.name + '. '));
    if (BX.ownedNote(c)) bar.append(el('span', null, BX.ownedNote(c) + ' '));
    if (it.reason || it.note) bar.append(el('span', null, (it.reason || it.note) + ' '));
    if (it.source_url) bar.append(link(it.source_url, 'Source' + (it.source_date ? ' (' + it.source_date + ')' : '')));
    if ((it.alternatives || []).length) {
      bar.append(el('span', null, ' Alternatives: '));
      it.alternatives.forEach((x, i) => { if (i) bar.append(', '); bar.append(x.url ? link(x.url, x.name) : x.name); });
    }
    const x = el('button', 'bx-close', '×');
    x.title = 'Hide on this page';
    x.onclick = () => bar.remove();
    bar.append(x);
    document.documentElement.append(bar);
  }

  // Search results (Google, Bing, DuckDuckGo, Brave, Startpage, Ecosia, Yahoo, Kagi, Qwant): a result linking to a site which
  // gets a banner is crossed out and labeled, or hidden when the user asks; a supportive site gets a label.
  const SEARCH = /(^|\.)(google\.[a-z.]+|bing\.com|duckduckgo\.com|search\.brave\.com|startpage\.com|ecosia\.org|search\.yahoo\.com|kagi\.com|qwant\.com)$/;
  const RESULTS = ['div.MjjYud', 'div.g', 'li.b_algo', 'li[data-layout="organic"]', 'article[data-testid="result"]', '.snippet[data-type="web"]',
    '.w-gl__result', '[data-test-id="mainline-result-web"]', 'div.algo', '.search-result', '[data-testid="webResult"]'].join(',');
  const resolve = a => {  // the result's own address, read from a search engine's redirect link where it uses one
    try {
      const u = new URL(a.href);
      if (!/^https?:$/.test(u.protocol)) return null;
      if (!SEARCH.test(u.hostname)) return u.href;
      const q = u.searchParams.get('q') || u.searchParams.get('url') || u.searchParams.get('uddg');
      if (q && /^https?:\/\//.test(q)) return q;
      const b = u.searchParams.get('u');  // Bing: "a1" and the address in base64url
      if (b && b.startsWith('a1')) return atob(b.slice(2).replace(/-/g, '+').replace(/_/g, '/'));
      const ru = u.pathname.match(/\/RU=([^/]+)/);  // Yahoo
      if (ru) return decodeURIComponent(ru[1]);
    } catch (e) {}
    return null;
  };
  function markResults() {
    for (const res of document.querySelectorAll(RESULTS)) {
      if (res.closest('.bx-res') || res.querySelector('.bx-res')) continue;
      let url = null;
      for (const a of res.querySelectorAll('a[href]')) if ((url = resolve(a))) break;
      if (!url) continue;
      const c = BX.classify(url, db, st);
      if (!c || (c.level === 'target' && !BX.wantsBanner(c, db, st))) continue;
      const tone = c.level === 'support' ? 'support' : BX.tone(c, db);
      res.classList.add('bx-res', 'bx-res-' + tone);
      if (tone !== 'support' && st.search_hide) { res.classList.add('bx-res-hidden'); continue; }
      const lab = el('div', 'bx-res-label bx-' + tone, (tone === 'support' ? '✓ ' : '') + BX.label(c, db) + (c.item.name && tone !== 'support' ? ': ' + c.item.name : '') + (BX.ownedNote(c) ? '. ' + BX.ownedNote(c) : ''));
      if (c.item.source_url) { lab.append(' '); lab.append(link(c.item.source_url, 'Source')); }
      res.prepend(lab);
    }
  }
  if (st.search && SEARCH.test(location.hostname)) {
    let rt = null;
    new MutationObserver(() => { clearTimeout(rt); rt = setTimeout(markResults, 300); }).observe(document.documentElement, { childList: true, subtree: true });
    markResults();
  }

  if (!st.blur || !db.brandRules.length) return;
  const SEL = db.config.card_selectors.join(',');
  const seen = new WeakSet();

  const PRODUCT_PAGE = db.config.product_page_selectors.join(',');
  function origin(text, country) {
    const c = country.toLowerCase();
    const re = (pat) => new RegExp(pat.replace(/COUNTRY/g, c), 'i');
    if (re('(made|manufactured|produced|product|produce|assembled) (in|of) COUNTRY|hecho en COUNTRY|country of origin\\W{0,4}COUNTRY|origin\\W{0,4}COUNTRY').test(text)) return 'match';
    if (/(made|manufactured|produced|product) (in|of) (the )?(usa|u\.s\.a?\.?|united states|canada)|country of origin\W{0,4}(usa|u\.s\.|united states|canada)/i.test(text)) return 'other';
    return 'unknown';
  }
  function blur(card, r, o) {
    card.classList.add('bx-blurred');
    if (getComputedStyle(card).position === 'static') card.style.position = 'relative';
    const ov = el('div', 'bx-overlay');
    ov.append(el('div', 'bx-ov-title' + (db.config.red_kinds.includes(r.entry.kind) ? '' : ' bx-ov-caution'), db.kind_labels[r.entry.kind]));
    const nm = r.entry.short || r.entry.name;
    ov.append(el('div', 'bx-ov-name', nm + (nm.toLowerCase().includes(r.term.toLowerCase()) ? '' : ' (' + r.term + ')')));
    if (r.entry.note) ov.append(el('div', 'bx-ov-note', o === 'match' ? 'The page states it was made in ' + r.entry.origin + '.' : 'The page does not say where it was made. ' + r.entry.note));
    const row = el('div', 'bx-ov-row');
    if (r.entry.source_url) row.append(link(r.entry.source_url, 'Source'));
    const alt = (r.entry.alternatives || [])[0];
    if (alt) { row.append(' · Try '); row.append(alt.url ? link(alt.url, alt.name) : alt.name); }
    const show = el('button', 'bx-show', 'Show');
    show.onclick = e => { e.preventDefault(); e.stopPropagation(); card.classList.remove('bx-blurred'); ov.remove(); };
    row.append(' ', show);
    ov.append(row);
    card.append(ov);
  }

  function scan() {
    for (const card of document.querySelectorAll(SEL)) {
      if (seen.has(card)) continue;
      const text = (card.innerText || '').slice(0, 500);
      if (!text.trim()) continue;
      seen.add(card);
      if (card.closest('.bx-blurred')) continue;
      const r = BX.matchText(text, db, st);
      if (!r) continue;
      if (!r.entry.origin) { blur(card, r); continue; }
      // An entry limited to one country of manufacture: blur when the card (or, on a product page, the page) states that
      // country or states none (the boycott is the default, 2026-11-09); skip only when it states another country.
      const o = origin(card.matches(PRODUCT_PAGE) ? document.body.innerText : text, r.entry.origin_pattern || r.entry.origin);
      if (o !== 'other') blur(card, r, o);
    }
  }

  let t = null;
  new MutationObserver(() => { clearTimeout(t); t = setTimeout(scan, 400); }).observe(document.documentElement, { childList: true, subtree: true });
  scan();
})();
