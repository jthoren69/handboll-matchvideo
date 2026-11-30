// Offline: alla appens filer hämtas vid installation och serveras därefter ur cachen.
// FILER och VERSION fylls i av tools/bygg_app.py.

const VERSION = /*VERSION*/'utveckling';
const FILER = /*FILER*/[];
const CACHE = `handbollstaggar-${VERSION}`;

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILER.map((f) => new Request(f, { cache: 'reload' })))));
});

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    for (const namn of await caches.keys()) {
      if (namn.startsWith('handbollstaggar-') && namn !== CACHE) await caches.delete(namn);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('message', (e) => { if (e.data === 'aktivera') self.skipWaiting(); });

self.addEventListener('fetch', (e) => {
  const adress = new URL(e.request.url);
  if (!FILER.length || e.request.method !== 'GET' || adress.origin !== location.origin) return;
  // Anrop med ?tid= mäter klockavvikelsen och ska alltid gå till nätet.
  if (adress.searchParams.has('tid')) return;
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const sida = e.request.mode === 'navigate' ? './index.html' : e.request;
    return (await cache.match(sida, { ignoreSearch: true })) || fetch(e.request);
  })());
});
