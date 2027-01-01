const cacheName = 'life-public-v1';
const offline = '/static/offline.html';
self.addEventListener('install', e => e.waitUntil(caches.open(cacheName).then(cache => cache.add(offline))));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(keys => Promise.all(
  keys.filter(k => k.startsWith('life-public-') && k !== cacheName).map(k => caches.delete(k))
))));
self.addEventListener('fetch', e => {
  if (e.request.mode === 'navigate' && e.request.method === 'GET') {
    e.respondWith(fetch(e.request).catch(() => caches.match(offline)));
  }
});
