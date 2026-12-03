/* 부산샤시 자가진단 — 오프라인 캐시 서비스 워커
   야드·부두처럼 신호가 약한 곳에서도 페이지와 아이콘이 열리도록 합니다. */
const VERSION = 'v1.0.6';
const CACHE = 'busanchassis-' + VERSION;
const FONT_CACHE = 'busanchassis-font-' + VERSION;

const CORE = [
  '/',
  '/index.html',
  '/manifest.json',
  '/assets/icon-192.png',
  '/assets/icon-512.png',
  '/assets/apple-touch-icon.png',
  '/assets/ebook-cover.jpg'
];

const FONT_CSS = 'https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css';

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await Promise.all(CORE.map(async (url) => {
      try {
        const res = await fetch(new Request(url, { cache: 'reload' }));
        if (res && (res.ok || res.type === 'opaque')) await cache.put(url, res);
      } catch (e) { /* 한 파일이 실패해도 설치는 계속 */ }
    }));
    try {
      const fr = await fetch(FONT_CSS, { mode: 'no-cors' });
      const fc = await caches.open(FONT_CACHE);
      await fc.put(FONT_CSS, fr);
    } catch (e) {}
    self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter((k) => k.startsWith('busanchassis-') && k !== CACHE && k !== FONT_CACHE)
      .map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('message', (event) => {
  if (event.data === 'SKIP_WAITING') self.skipWaiting();
});

function isFont(url) {
  return url.hostname === 'cdn.jsdelivr.net' || /\.(woff2?|ttf|otf)$/i.test(url.pathname);
}

async function networkFirstHtml(request) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(request);
    if (res && res.ok) {
      const copy = res.clone();
      cache.put('/index.html', copy);
    }
    return res;
  } catch (e) {
    const cached = (await cache.match(request)) || (await cache.match('/index.html')) || (await cache.match('/'));
    if (cached) return cached;
    throw e;
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(request, { ignoreSearch: true });
  if (hit) return hit;
  const res = await fetch(request);
  if (res && (res.ok || res.type === 'opaque')) cache.put(request, res.clone());
  return res;
}

async function fontFirst(request) {
  const cache = await caches.open(FONT_CACHE);
  const hit = await cache.match(request);
  if (hit) return hit;
  const res = await fetch(request);
  try { if (res && (res.ok || res.type === 'opaque')) cache.put(request, res.clone()); } catch (e) {}
  return res;
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);

  if (req.mode === 'navigate') {
    event.respondWith(networkFirstHtml(req));
    return;
  }

  if (url.origin === self.location.origin) {
    event.respondWith(cacheFirst(req).catch(() => caches.match('/index.html')));
    return;
  }

  if (isFont(url)) {
    event.respondWith(fontFirst(req).catch(async () => {
      const cache = await caches.open(FONT_CACHE);
      return (await cache.match(req)) || Response.error();
    }));
  }
});
