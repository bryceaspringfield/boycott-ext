// The popup: the current site's standing, its source and alternatives, and the two settings.
(async () => {
  const db = await BX.loadDb();
  const $ = id => document.getElementById(id);
  $('title').textContent = db.title;
  $('date').textContent = db.generated;
  const st = await BX.settings(db);
  const [join, ...funds] = db.config.give || [];
  const g = $('give'), a = ([t, u]) => { const e = document.createElement('a'); e.href = u; e.target = '_blank'; e.rel = 'noopener'; e.textContent = t; return e; };
  if (join) {
    g.append(a(join), '. Donate: ');
    funds.forEach((f, i) => { if (i) g.append(', '); g.append(a(f)); });
    g.append(db.config.give_tail || '.');
  }
  for (const o of db.config.options || []) {
    const l = document.createElement('label'), i = document.createElement('input');
    i.type = 'checkbox'; i.id = o.key; l.append(i, ' ' + o.label); $('options').append(l);
  }
  for (const k of Object.keys(st)) { $(k).checked = st[k]; $(k).onchange = () => BX.api.storage.local.set({ [k]: $(k).checked }); }
  const [tab] = await new Promise(r => BX.api.tabs.query({ active: true, currentWindow: true }, r));
  const c = tab && BX.classify(tab.url, db, st);
  const s = $('status');
  if (!c) { s.textContent = 'This site is on none of the lists.'; s.className = 'none'; return; }
  const it = c.item;
  s.className = c.level;
  const add = (tag, text) => { const e = document.createElement(tag); e.textContent = text; s.append(e); return e; };
  add('div', BX.label(c, db)).className = 'lvl';
  add('div', it.name).className = 'name';
  if (BX.ownedNote(c)) add('div', BX.ownedNote(c));
  for (const k of ['location', 'category', 'reason', 'note']) if (it[k]) add('div', it[k]);
  if (it.description) add('div', it.description.slice(0, 280) + (it.description.length > 280 ? '…' : '')).className = 'desc';
  if (it.source_url) { const a = add('a', 'Source' + (it.source_date ? ', ' + it.source_date : '')); a.href = it.source_url; a.target = '_blank'; }
  if ((it.alternatives || []).length) {
    add('div', 'Alternatives:').className = 'lvl';
    const ul = add('ul', '');
    for (const x of it.alternatives) {
      const li = document.createElement('li');
      if (x.url) { const a = document.createElement('a'); a.href = x.url; a.target = '_blank'; a.textContent = x.name; li.append(a); } else li.textContent = x.name;
      if (x.note) li.append(' ' + x.note);
      ul.append(li);
    }
  }
})();
