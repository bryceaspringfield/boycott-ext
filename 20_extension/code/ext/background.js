// Sets the toolbar badge for each tab from its address: "!" on a listed or named site, a checkmark on a supportive one.
if (typeof importScripts === 'function' && typeof BX === 'undefined') importScripts('match.js');

const BADGE = {
  target: { text: '!', color: '#b00020' },
  caution: { text: '!', color: '#f6c343', dark: true },  // pressure and divestment targets, yellow as their banners
  warn: { text: '!', color: '#c25e00' },
  support: { text: '✓', color: '#1b7f3b' },
};

async function update(tabId, url) {
  if (!url) return;
  const db = await BX.loadDb();
  const c = BX.classify(url, db, await BX.settings(db));
  const a = BX.api.action;
  if (!c) {
    a.setBadgeText({ tabId, text: '' });
    a.setTitle({ tabId, title: db.title });
    return;
  }
  const b = BADGE[c.level === 'target' ? BX.tone(c, db) : c.level];
  a.setBadgeText({ tabId, text: b.text });
  a.setBadgeBackgroundColor({ tabId, color: b.color });
  if (a.setBadgeTextColor) a.setBadgeTextColor({ tabId, color: b.dark ? '#1a1a1a' : '#ffffff' });
  a.setTitle({ tabId, title: db.title + ': ' + c.item.name + ' (' + BX.label(c, db) + ')' });
}

BX.api.tabs.onUpdated.addListener((tabId, info, tab) => {
  if (info.url || info.status === 'loading') update(tabId, info.url || tab.url);
});
BX.api.tabs.onActivated.addListener(({ tabId }) => BX.api.tabs.get(tabId, t => t && update(tabId, t.url)));
const updateAll = () => BX.api.tabs.query({}, ts => ts.forEach(t => update(t.id, t.url)));
BX.api.runtime.onInstalled.addListener(updateAll);
BX.api.storage.onChanged.addListener(updateAll);

let raw = null, img = null;
const imgUrl = () => BX.rawDb().then(db => db.config.red_image ? fetch(BX.api.runtime.getURL(db.config.red_image.file))
  .then(r => r.arrayBuffer()).then(b => { const u = new Uint8Array(b); let s = '';
    for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode.apply(null, u.subarray(i, i + 32768));
    return 'data:image/png;base64,' + btoa(s); }) : null);
BX.api.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg && msg.type === 'bx-db') { (raw || (raw = BX.rawDb())).then(reply); return true; }
  // The banner's image goes to the page as a data URL, since a file listed as web-accessible lets any page detect the extension.
  if (msg && msg.type === 'bx-img') { (img || (img = imgUrl())).then(reply); return true; }
});
