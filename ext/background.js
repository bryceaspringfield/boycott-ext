// Sets the toolbar badge for each tab from its address: "!" on a listed or named site, a checkmark on a supportive one.
if (typeof importScripts === 'function' && typeof BX === 'undefined') importScripts('match.js');

const BADGE = {
  target: { text: '!', color: '#b00020' },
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
  const b = BADGE[c.level];
  a.setBadgeText({ tabId, text: b.text });
  a.setBadgeBackgroundColor({ tabId, color: b.color });
  if (a.setBadgeTextColor) a.setBadgeTextColor({ tabId, color: '#ffffff' });
  a.setTitle({ tabId, title: db.title + ': ' + c.item.name + ' (' + BX.label(c, db) + ')' });
}

BX.api.tabs.onUpdated.addListener((tabId, info, tab) => {
  if (info.url || info.status === 'loading') update(tabId, info.url || tab.url);
});
BX.api.tabs.onActivated.addListener(({ tabId }) => BX.api.tabs.get(tabId, t => t && update(tabId, t.url)));
const updateAll = () => BX.api.tabs.query({}, ts => ts.forEach(t => update(t.id, t.url)));
BX.api.runtime.onInstalled.addListener(updateAll);
BX.api.storage.onChanged.addListener(updateAll);

let raw = null;
BX.api.runtime.onMessage.addListener((msg, sender, reply) => {
  if (!msg || msg.type !== 'bx-db') return;
  (raw || (raw = BX.rawDb())).then(reply);
  return true;
});
