'use strict';
importScripts('/static/sync.js');
const cacheName = 'life-public-v2';
const shell = '/offline';
const assets = [shell, '/static/offline.html', '/static/app.css', '/static/app.js',
  '/static/sync.js', '/static/offline.js', '/static/local-view.js', '/static/mark.svg', '/static/range.svg',
  '/static/icon-192.png', '/static/icon-512.png', '/static/manifest.webmanifest'];

self.addEventListener('install', event => event.waitUntil((async () => {
  const cache = await caches.open(cacheName);
  await cache.addAll(assets.map(path => new Request(path,{credentials:'omit',cache:'reload'})));
  await self.skipWaiting();
})()));

self.addEventListener('activate', event => event.waitUntil((async () => {
  const keys = await caches.keys();
  await Promise.all(keys.filter(k => k.startsWith('life-public-') && k !== cacheName).map(k => caches.delete(k)));
  await self.clients.claim();
})()));

async function navigate(request) {
  const controller = new AbortController();
  const local = await LifeSync.current().catch(() => null);
  const url = new URL(request.url);
  const allowWait = url.searchParams.has('online') || url.pathname === '/login';
  // Pending items can still have local IDs that do not exist on the server.
  if (!allowWait && local?.queue.length && url.pathname !== '/settings') {
    const cached = await caches.match(shell);
    if (cached) return cached;
  }
  const timer = setTimeout(() => controller.abort(), local && !allowWait ? 450 : 90000);
  try {
    const response = await fetch(request, {signal:controller.signal});
    if (response.status < 500 && (!local || response.headers.has('X-Life-Platinum'))) return response;
  } catch {
    // Network failure, timeout or unreachable host.
  } finally { clearTimeout(timer); }
  const cache = await caches.open(cacheName);
  return (await cache.match(shell)) || cache.match('/static/offline.html');
}

self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (assets.includes(url.pathname) && (!url.search || url.pathname === shell)) {
    event.respondWith(caches.open(cacheName).then(async cache => (await cache.match(url.pathname)) || fetch(request)));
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
