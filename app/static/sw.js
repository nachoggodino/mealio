/* Cache the application shell only. Never intercept API requests or mutations. */
const DEMO = false;
const PREFIX = 'mealio-shell-';
const CACHE = PREFIX + 'v4-' + (DEMO ? 'demo' : 'server');
const assets = ['/static/app.js','/static/style.css','/static/theme.js','/static/pwa.js',
  '/static/alpine.min.js','/static/manifest.webmanifest','/static/icons/favicon.svg',
  '/static/icons/favicon-32.png','/static/icons/apple-touch-icon.png','/static/icons/icon-192.png',
  '/static/icons/icon-512.png','/static/icons/icon-maskable-512.png',
  ...(DEMO ? ['/static/demo.js','/static/demo.css'] : [])];
self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await cache.addAll(['/', ...assets].map(url => new Request(url, {cache:'reload'})));
    await self.skipWaiting();
  })());
});
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    await Promise.all((await caches.keys()).filter(key => key.startsWith(PREFIX) && key !== CACHE).map(key => caches.delete(key)));
    await self.clients.claim();
  })());
});
function isPage(path) {
  return path === '/' || path === '/3semanas' || /^\/(semana|dia)\/[^/]+\/?$/.test(path);
}
self.addEventListener('fetch', event => {
  const req = event.request, url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;
  const navigation = req.mode === 'navigate' && isPage(url.pathname);
  if (!navigation && !assets.includes(url.pathname)) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    try {
      const response = await fetch(req);
      // Do not store redirects (e.g. login/protection pages), errors or opaque content.
      if (response.ok && !response.redirected && response.type === 'basic') {
        if (!navigation || response.headers.get('content-type')?.includes('text/html')) {
          await cache.put(navigation ? '/' : url.pathname, response.clone()).catch(() => {});
        }
      }
      return response;
    } catch (error) {
      const saved = await cache.match(navigation ? '/' : url.pathname);
      if (saved) return saved;
      throw error;
    }
  })());
});
