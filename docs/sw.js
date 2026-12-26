// 離線用：網站本身（頁面、樣式、程式、清單）先存在手機／電腦上，沒網路也打得開。
// 版本資料由 app.js 存在 localStorage，沒網路時顯示上次讀到的。
const CACHE = "yeephub-site-v20";
const SHELL = ["./", "index.html", "connect.html", "try.html", "try.js", "style.css", "app.js", "apps.json", "favicon.png", "icon-180.png", "icon.svg", "manifest.webmanifest", "covers/index.json"];

self.addEventListener("install", (e) => {
  // 封面照索引全部先存（以後加了軟體不用改這裡），沒網路也看得到整面牆
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL).then(() => c.match("covers/index.json")).then((r) => r.json())
    .then((ix) => c.addAll(Object.keys(ix).map((id) => "covers/" + id + ".svg")))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// 同一個網站的檔案：先上網拿最新的，拿不到就用存著的
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin) return;
  e.respondWith(fetch(e.request).then((r) => {
    const copy = r.clone();
    caches.open(CACHE).then((c) => c.put(e.request, copy));
    return r;
  }).catch(() => caches.match(e.request).then((r) => r || caches.match("index.html"))));
});
