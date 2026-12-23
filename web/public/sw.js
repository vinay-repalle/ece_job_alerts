// Offline support. Pages and the jobs list try the network first (so they're fresh) and fall back to the
// last copy; built files have a hash in their name, so a cached copy is always the right one.
// Bump the version whenever the app changes, so old files are cleaned up on phones.
// This site shares its address with other apps, so only ever touch our own caches.
const PREFIX = 'ece-jobs-';
const CACHE = `${PREFIX}v2`;
const EXTRA = ['manifest.webmanifest', 'icons/icon-192.png', 'data/jobs.json'];

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    const page = await fetch('./', { cache: 'reload' });
    const html = await page.clone().text();
    await cache.put('./', page);
    const built = [...html.matchAll(/(?:src|href)="(?:\.\/)?(assets\/[^"]+)"/g)].map((m) => m[1]);
    await cache.addAll(built);
    await Promise.allSettled(EXTRA.map((u) => cache.add(u)));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k.startsWith(PREFIX) && k !== CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

async function networkFirst(req, key) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(req, { signal: AbortSignal.timeout(6000) });
    if (res.ok) await cache.put(key, res.clone());
    return res;
  } catch (e) {
    const old = await cache.match(key);
    if (old) return old;
    throw e;
  }
}

async function cacheFirst(req) {
  const cache = await caches.open(CACHE);
  const old = await cache.match(req, { ignoreSearch: true });
  if (old) return old;
  const res = await fetch(req);
  if (res.ok) await cache.put(req, res.clone());
  return res;
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;
  if (req.mode === 'navigate') event.respondWith(networkFirst(req, './'));
  else if (url.pathname.endsWith('/data/jobs.json')) event.respondWith(networkFirst(req, 'data/jobs.json'));
  else event.respondWith(cacheFirst(req));
});
