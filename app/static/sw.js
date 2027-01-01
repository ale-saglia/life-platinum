'use strict';
// The server replaces this placeholder. New content changes this file, which
// makes the browser install a new worker with its own cache.
const publicVersion = '__PUBLIC_VERSION__';
const versioned = name => '/static/' + name + '?v=' + publicVersion;
importScripts(versioned('i18n.js'),versioned('sync.js'));
const {cacheName} = Locale;
const shell = '/offline';
const assets = [shell, ...['i18n.js','app.css','app.js','sync.js','offline.js','local-view.js'].map(versioned),
  '/static/mark.svg', '/static/range.svg',
  '/static/icon-192.png', '/static/icon-512.png', '/static/manifest.webmanifest'];

self.addEventListener('install', event => event.waitUntil((async () => {
  const cache = await caches.open(cacheName);
  await cache.addAll(assets.map(path => new Request(path,{credentials:'omit',cache:'reload'})));
  const state = await LifeSync.current().catch(() => null);
  if (state) await Locale.catalog(state.board.language || 'it');
  // Keep every language this device could already show offline.
  for (const key of await caches.keys()) {
    if (!key.startsWith('life-public-')) continue;
    for (const {url} of await (await caches.open(key)).keys()) {
      const lang = new URL(url).pathname.match(/^\/static\/locales\/(\w+)\.json$/)?.[1];
      if (lang) await Locale.catalog(lang);
    }
  }
  await self.skipWaiting();
})()));

self.addEventListener('activate', event => event.waitUntil((async () => {
  // Only public caches are replaced. Snapshots and pending edits live in IndexedDB.
  const keys = await caches.keys();
  await Promise.all(keys.filter(k => k.startsWith('life-public-') && k !== cacheName).map(k => caches.delete(k)));
  await self.clients.claim();
})()));

async function openShell() {
  const cache = await caches.open(cacheName);
  return (await cache.match(shell)) || caches.match(shell);
}

async function navigate(request) {
  const controller = new AbortController();
  const local = await LifeSync.current().catch(() => null);
  const url = new URL(request.url);
  const allowWait = url.searchParams.has('online') || url.pathname === '/login';
  // The local copy has no editor, so give the server more time before explaining that.
  const editor = /\/(new|edit)$/.test(url.pathname);
  // Only the local page can show pending work.
  if (!allowWait && !editor && local?.queue.length && url.pathname !== '/settings') {
    const cached = await openShell();
    if (cached) return cached;
  }
  const timer = setTimeout(() => controller.abort(), !local || allowWait ? 90000 : editor ? 5000 : 450);
  try {
    const response = await fetch(request, {signal:controller.signal});
    if (response.status < 500 && (!local || response.headers.has('X-Life-Platinum'))) return response;
  } catch {
    // Network failure, timeout or unreachable host.
  } finally { clearTimeout(timer); }
  return (await openShell()) || Response.error();
}

self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  const key = url.pathname === shell ? shell : url.pathname + url.search;
  if (assets.includes(key)) {
    event.respondWith(caches.open(cacheName).then(async cache => (await cache.match(key)) || fetch(request)));
  } else if (request.mode === 'navigate' && /^\/(?:$|collections(?:\/|$)|achievements(?:\/|$)|history$|settings$|login$)/.test(url.pathname)) {
    event.respondWith(navigate(request));
  }
});

self.addEventListener('sync', event => {
  if (event.tag !== 'life-replay') return;
  event.waitUntil((async () => {
    const account = await LifeSync.active();
    if (account && (await LifeSync.sync(account)).offline) throw Error('Server offline');
  })());
});
