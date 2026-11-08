// Matching shared by the background, content, popup, and list scripts. Every match runs locally on the shipped db.json.
(function (g) {
  const api = g.chrome || g.browser;  // chrome.* takes callbacks in both browsers
  const BX = { api };
  let dbPromise = null;

  // Extension pages read db.json directly; a content script asks the background for it, since a page could detect a file
  // listed as web-accessible.
  BX.rawDb = () => fetch(api.runtime.getURL('db.json')).then(r => r.json());
  BX.loadDb = () => dbPromise || (dbPromise = (api.tabs ? BX.rawDb() :
    new Promise(res => api.runtime.sendMessage({ type: 'bx-db' }, res))).then(prepare));

  BX.normHost = h => (h || '').toLowerCase().replace(/^www\./, '').replace(/\.$/, '');
  BX.hostMatches = (host, d) => host === d || host.endsWith('.' + d);

  function prepare(db) {
    // One regular expression per brand term: short all-caps terms (HP, AXA) match case-sensitively, the rest ignore case.
    db.brandRules = [];
    for (const e of db.entries) {
      if (!db.config.blur_kinds.includes(e.kind)) continue;
      for (const b of e.brands || []) {
        const esc = b.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const cs = b.length <= 4 && b === b.toUpperCase();
        db.brandRules.push({ re: new RegExp('(^|[^\\p{L}\\p{N}])' + esc + '($|[^\\p{L}\\p{N}])', cs ? 'u' : 'iu'), entry: e, term: b });
      }
    }
    return db;
  }

  // The site's standing, in order of precedence: a supportive site, a listed company's own site, a named organization or outlet, any .il site.
  BX.classify = (url, db) => {
    let host;
    try { const u = new URL(url); if (!/^https?:$/.test(u.protocol)) return null; host = BX.normHost(u.hostname); } catch (e) { return null; }
    const hit = list => list.find(o => (o.domains || []).some(d => BX.hostMatches(host, d)));
    let o = hit(db.orgs.support || []); if (o) return { level: 'support', item: o, host };
    o = hit(db.entries); if (o) return { level: 'target', item: o, host };
    o = hit(db.orgs.warn || []); if (o) return { level: 'warn', item: o, host };
    if (db.config.warn_il && /\.il$/.test(host)) return { level: 'warn', item: db.config.il_item, host };
    return null;
  };

  // The label of a classification: a listed company's label follows its kind (consumer boycott, divestment, ...).
  BX.label = (c, db) => c.level === 'target' ? db.kind_labels[c.item.kind] || db.labels.target : db.labels[c.level];
  BX.wantsBanner = (c, db) => c.level === 'warn' || (c.level === 'target' && db.config.banner_kinds.includes(c.item.kind));

  BX.matchText = (text, db) => {
    for (const r of db.brandRules) if (r.re.test(text)) return r;
    return null;
  };

  BX.settings = () => new Promise(res => api.storage.local.get({ banner: true, blur: true }, res));

  g.BX = BX;
})(globalThis);
