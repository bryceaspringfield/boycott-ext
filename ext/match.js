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
    // One regular expression per brand term. Short all-caps terms (HP, AXA) and names derived from a company's legal name
    // match case-sensitively; the rest ignore case.
    db.brandRules = [];
    for (const e of db.entries) {
      for (const b of e.brands || []) {
        const esc = b.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const cs = e.brands_derived || (b.length <= 4 && b === b.toUpperCase());
        db.brandRules.push({ re: new RegExp('(^|[^\\p{L}\\p{N}])' + esc + '($|[^\\p{L}\\p{N}])', cs ? 'u' : 'iu'), entry: e, term: b });
      }
    }
    return db;
  }

  // Settings: banner and blur switch both features on or off. Each optional kind (pressure, divest) names the setting which
  // adds its banner and blur; a kind in db.config.gated_kinds (AFSC's full divestment database) is matched only while its setting is on.
  BX.defaults = db => Object.assign({ banner: true, blur: true, search: true, search_hide: false }, ...(db.config.options || []).map(o => ({ [o.key]: false })));
  BX.settings = db => new Promise(res => api.storage.local.get(BX.defaults(db), res));
  BX.kindOn = (kind, db, st) => !(kind in (db.config.gated_kinds || {})) || !!st[db.config.gated_kinds[kind]];
  BX.kindActs = (kind, list, db, st) => db.config[list].includes(kind) || !!st[(db.config.optional_kinds || {})[kind]];

  // The site's standing, in order of precedence: a supportive site, a listed company's own site, a named organization or outlet, any .il site.
  BX.classify = (url, db, st) => {
    let host;
    try { const u = new URL(url); if (!/^https?:$/.test(u.protocol)) return null; host = BX.normHost(u.hostname); } catch (e) { return null; }
    const hit = list => list.find(o => (!o.kind || BX.kindOn(o.kind, db, st)) && (o.domains || []).some(d => BX.hostMatches(host, d)));
    let o = hit(db.orgs.support || []); if (o) return { level: 'support', item: o, host };
    o = hit(db.entries); if (o) return { level: 'target', item: o, host };
    o = hit(db.orgs.warn || []); if (o) return { level: 'warn', item: o, host };
    o = (db.orgs.warn_patterns || []).find(p => new RegExp(p.pattern).test(host)); if (o) return { level: 'warn', item: o, host };
    if (db.config.warn_il && /\.il$/.test(host)) return { level: 'warn', item: db.config.il_item, host };
    return null;
  };

  // The label of a classification: a listed company's label follows its kind (consumer boycott, divestment, ...).
  BX.label = (c, db) => c.level === 'target' ? db.kind_labels[c.item.kind] || db.labels.target : db.labels[c.level];
  // A listed company's banner is red for a kind in red_kinds and yellow ("caution") for the rest; named orgs and .il sites stay orange.
  BX.tone = (c, db) => c.level !== 'target' ? c.level : db.config.red_kinds.includes(c.item.kind) ? 'target' : 'caution';
  // On a site a listed company owns under another name (GitHub, of Microsoft): "GitHub is owned by Microsoft."
  BX.ownedNote = c => { const o = (c.item && c.item.owned_sites) || {}; const d = Object.keys(o).find(d => BX.hostMatches(c.host, d));
    return d ? o[d] + ' is owned by ' + c.item.owner + '.' : ''; };
  BX.wantsBanner = (c, db, st) => c.level === 'warn' || (c.level === 'target' && BX.kindActs(c.item.kind, 'banner_kinds', db, st));

  BX.matchText = (text, db, st) => {
    for (const r of db.brandRules) {
      if (BX.kindOn(r.entry.kind, db, st) && BX.kindActs(r.entry.kind, 'blur_kinds', db, st) && r.re.test(text)) return r;
    }
    return null;
  };

  g.BX = BX;
})(globalThis);
