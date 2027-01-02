/* 샤시랩 — 오프라인 캐시 서비스 워커
   신호가 약한 곳에서도 페이지와 아이콘이 열리도록 합니다. */
const VERSION = 'v2.50.40';
const CACHE = 'chassisnotes-' + VERSION;

const CORE = [
  '/',
  '/index.html',
  '/parts.html',
  '/pin.html',
  '/manifest.json',
  '/data/recalls.json',
  '/assets/icon-192.png',
  '/assets/icon-512.png',
  '/assets/apple-touch-icon.png',
  '/assets/parts/tebs-e-modulator.svg',
  '/assets/parts/air-spring-bag.svg',
  '/assets/parts/height-sensor.svg',
  '/assets/parts/gladhand.svg',
  '/assets/parts/iso7638-cable.svg',
  '/assets/parts/led-marker.svg',
  '/assets/parts/wheel-speed-sensor.svg',
  '/assets/parts/lacv-valve.svg',
  '/assets/parts/brake-chamber.svg',
  '/assets/parts/kingpin-landing.svg',
  '/assets/chassis-topview.webp'
];

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await Promise.all(CORE.map(async (url) => {
      try {
        const res = await fetch(new Request(url, { cache: 'reload' }));
        if (res && (res.ok || res.type === 'opaque')) await cache.put(url, res);
      } catch (e) { /* 한 파일이 실패해도 설치는 계속 */ }
    }));
    self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter((k) => k.startsWith('chassisnotes-') && k !== CACHE)
      .map((k) => caches.delete(k)));
    self.clients.claim();
  })());
});

self.addEventListener('message', (event) => {
  if (event.data === 'SKIP_WAITING') self.skipWaiting();
});

async function networkFirstHtml(request) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(request);
    if (res && res.ok) {
      const url = new URL(request.url);
      /* 방문한 주소 그대로 캐시한다. 가이드·소개 페이지가 앱 첫 화면(/index.html)을 덮어쓰지 않게. */
      cache.put(request, res.clone());
      if (url.origin === self.location.origin && (url.pathname === '/' || url.pathname === '/index.html')) {
        cache.put('/index.html', res.clone());
      }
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

async function networkFirstJson(request) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(new Request(request, { cache: 'no-cache' }));
    if (res && res.ok) cache.put(request, res.clone());
    return res;
  } catch (e) {
    const cached = await cache.match(request, { ignoreSearch: true });
    if (cached) return cached;
    throw e;
  }
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);

  if (req.mode === 'navigate') {
    event.respondWith(networkFirstHtml(req));
    return;
  }

  /* 리콜 데이터는 수집이 갱신하므로 네트워크를 먼저 보고, 끊겼을 때만 캐시를 쓴다. */
  if (url.origin === self.location.origin && url.pathname.indexOf('/data/') === 0) {
    event.respondWith(networkFirstJson(req).catch(() => cacheFirst(req)));
    return;
  }

  if (url.origin === self.location.origin) {
    event.respondWith(cacheFirst(req).catch(() => caches.match('/index.html')));
  }
});
