// The full list page: every entry with its category, brands, domains, source link, and source date.
(async () => {
  const db = await BX.loadDb();
  const $ = id => document.getElementById(id);
  $('title').textContent = db.title;
  document.title = db.title;
  $('meta').textContent = 'Lists as of ' + db.generated + '. Sources: ' + db.sources.map(s => s.name + ' (' + s.fetched + ')').join(', ') + '.';
  const st = await BX.settings(db);
  const groups = Object.keys(db.kind_labels).filter(k => BX.kindOn(k, db, st)).map(k => [db.kind_labels[k], db.entries.filter(e => e.kind === k)]).filter(g => g[1].length);
  if ((db.orgs.warn || []).length) groups.push([db.labels.warn, db.orgs.warn]);
  if ((db.orgs.support || []).length) groups.push([db.labels.support, db.orgs.support]);
  function render(q) {
    q = (q || '').toLowerCase();
    const out = $('out'); out.textContent = '';
    for (const [label, rows] of groups) {
      const hit = rows.filter(r => !q || JSON.stringify([r.name, r.brands, r.domains, r.category]).toLowerCase().includes(q));
      const h = document.createElement('h2'); h.textContent = label + ' (' + hit.length + ')'; out.append(h);
      const t = document.createElement('table');
      t.innerHTML = '<tr><th>Name</th><th>Details</th><th>Brands and domains</th><th>Source</th></tr>';
      for (const r of hit) {
        const tr = t.insertRow();
        tr.insertCell().textContent = r.name;
        tr.insertCell().textContent = [r.location, r.category, r.reason, r.description, r.note].filter(Boolean).join('; ');
        tr.insertCell().textContent = [...(r.brands || []), ...(r.domains || [])].join(', ') + (r.same_as ? ((r.brands || []).length + (r.domains || []).length ? '; ' : '') + 'Also listed as ' + r.same_as.join(', ') : '');
        const td = tr.insertCell();
        if (r.source_url) { const a = document.createElement('a'); a.href = r.source_url; a.target = '_blank'; a.textContent = r.source_date || 'link'; td.append(a); }
      }
      out.append(t);
    }
  }
  $('q').oninput = e => render(e.target.value);
  render('');
})();
