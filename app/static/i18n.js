'use strict';
// Shared by the service worker and the page. Only public, versioned resources
// belong here. Load catalogs on demand, including before switching offline.
const Locale = (() => {
  // The server derives this version from the content of every public resource.
  const cacheName = 'life-public-' + (self.document ? document.documentElement.dataset.version : publicVersion);
  async function catalog(lang) {
    if (!/^[a-z]{2,3}$/.test(lang)) throw new TypeError('Invalid language');
    const path = '/static/locales/' + lang + '.json';
    const cache = self.caches && await caches.open(cacheName).catch(() => null);
    const saved = await cache?.match(path);
    if (saved) return saved.json();
    const response = await fetch(path,{credentials:'omit',cache:'reload'});
    if (!response.ok) throw new TypeError('Catalog unavailable');
    const data = await response.clone().json();
    if (cache) await cache.put(path,response);
    return data;
  }

  // Only process the public shell, before any user data enters the DOM.
  function fill(root, strings) {
    const translate = text => text.replace(/\[\[(\w+)\]\]/g, (_, key) => strings[key]);
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (node.nodeType === Node.TEXT_NODE) node.data = translate(node.data);
      else if (node.tagName === 'TEMPLATE') fill(node.content,strings);
      else for (const attr of node.attributes) {
        if (attr.value.includes('[[')) attr.value = translate(attr.value);
      }
    }
  }

  async function initialize() {
    const html = document.documentElement;
    if (!document.body.hasAttribute('data-shell')) return catalog(html.lang);
    const state = await LifeSync.current().catch(() => null);
    const supported = html.dataset.languages.split(' ');
    const browser = navigator.languages.map(tag => tag.split('-')[0]).find(code => supported.includes(code));
    // Snapshots from 0.2 used Italian exclusively.
    const lang = state ? state.board.language || 'it' : browser || 'en';
    const strings = await catalog(lang);
    html.lang = lang;
    fill(document.body,strings);
    document.body.hidden = false;
    return strings;
  }

  const number = value => value.toLocaleString(document.documentElement.lang,{useGrouping:'always'});
  const day = value => new Date(value+'T00:00:00Z').toLocaleDateString(document.documentElement.lang,
    {timeZone:'UTC',year:'numeric',month:'2-digit',day:'2-digit'});
  return {cacheName,catalog,initialize,number,day};
})();
