// 雲端 CI 用：用 Chromium 打開網站（GitHub 的資料用假的），手機 390 寬、平板 900 寬、電腦 1280 寬各截一張，
// 檢查：沒有東西超出畫面（不能左右捲）、每個軟體都有一張封面、封面剛好排滿沒有洞、名字沒有被切掉、
// 點封面進得去、搜尋和分類有用；再假裝有 47 個軟體量一次。需要 playwright（CI 才裝）。
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const DOCS = path.join(__dirname, "..", "docs");
const OUT = process.argv[2] || "site-shots";
const APPS = JSON.parse(fs.readFileSync(path.join(DOCS, "apps.json"), "utf8"));                      // 清單裡有幾個軟體就該有幾張（v0.43.0：不寫死）
const MANY = JSON.parse(JSON.stringify(APPS)), REAL = APPS.apps.filter((a) => a.role !== "hub");
for (let i = 0; i < 40; i++) {
  const from = REAL[i % REAL.length];
  MANY.apps.push(Object.assign({}, from, { id: "fake" + i, name: i % 7 ? "假軟體 " + i : "名字很長的假軟體 Example Suite " + i, color: ["#7a3f8f", "#0b8", "#24418e"][i % 3] }));
}
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
                ".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml" };
const rel = (v) => JSON.stringify({ version: v, date: "2026-12-13", notes: ["這一版改了一個很長的地方，讓手機上也要能換行，不會超出畫面" + "很長".repeat(10)],
                                     history: [{ version: "0.9.0", date: "2026-12-01", notes: ["舊的"] }] });
const releases = JSON.stringify([{ tag_name: "v1.5.4", published_at: "2026-12-01T00:00:00Z", body: "- 修好",
  assets: [{ name: "Inspectr-windows.zip", browser_download_url: "https://example.com/w.zip", size: 2000000 },
           { name: "Inspectr-macos.zip", browser_download_url: "https://example.com/m.zip", size: 3000000 },
           { name: "NotebookLauncher-windows.zip", browser_download_url: "https://example.com/n.zip", size: 2000000 }] }]);

// 在網頁裡量：回傳問題（空的＝都好）
const measure = () => {
  const out = [], doc = document.documentElement;
  if (doc.scrollWidth > window.innerWidth + 1) out.push(`內容比畫面寬（${doc.scrollWidth} > ${window.innerWidth}），要左右捲`);
  const wall = document.querySelector(".wall");
  if (wall) {
    const w = wall.getBoundingClientRect(), tiles = [...wall.children].map((e) => e.getBoundingClientRect());
    const gap = parseFloat(getComputedStyle(wall).columnGap), area = tiles.reduce((s, r) => s + (r.width + gap) * (r.height + gap), 0);
    const whole = (w.width + gap) * (w.height + gap);
    if (!wall.classList.contains("picked") && Math.abs(area - whole) > whole * 0.01) out.push(`封面沒有排滿（${Math.round(area / whole * 100)}%）`);
    for (const e of wall.querySelectorAll(".name b, .name i, .flag, .intro h2, .btn")) {
      const r = e.getBoundingClientRect(), t = e.closest(".tile").getBoundingClientRect();
      if (r.left < t.left || r.right > t.right + 0.5 || r.top < t.top || r.bottom > t.bottom + 0.5) out.push(`「${e.textContent}」超出封面`);
    }
    for (const e of wall.querySelectorAll(".art")) if (e.offsetParent && e.getBoundingClientRect().height < 70) out.push(`${e.closest(".tile").id} 的圖太矮（${Math.round(e.getBoundingClientRect().height)}）`);
  }
  return out;
};

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch();
  const problems = [];
  const open = async (width, height, cfg, dark, slow, hash) => {
    const page = await browser.newPage({ viewport: { width, height }, colorScheme: dark ? "dark" : "light",
      userAgent: width < 500 ? "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148" : undefined });
    if (slow) await page.addInitScript(() => { window.__jump = 0; new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__jump += e.value; }).observe({ type: "layout-shift", buffered: true }); });
    page.on("pageerror", (e) => problems.push(`${width} 寬：網頁出錯 ${e.message}`));
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.host === "site.test") {
        if (url.pathname === "/apps.json") return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(cfg) });
        const file = path.join(DOCS, url.pathname === "/" ? "index.html" : url.pathname.slice(1));
        if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: "" });
        return route.fulfill({ status: 200, contentType: TYPES[path.extname(file)] || "text/plain", body: fs.readFileSync(file) });
      }
      if (url.protocol === "data:") return route.continue();
      if (slow) await new Promise((ok) => setTimeout(ok, slow));
      if (url.host === "api.github.com") return route.fulfill({ status: 200, contentType: "application/json", body: releases });
      if (url.host === "raw.githubusercontent.com") {
        if (url.pathname.endsWith("manifest.json"))
          return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ version: "1.81.23", released: "2026-12-13", notes: ["修"] }) });
        if (url.pathname.endsWith("release.json"))
          return route.fulfill({ status: 200, contentType: "application/json", body: rel("1.0.0") });
        return route.fulfill({ status: 404, body: "" });
      }
      return route.abort();
    });
    await page.goto("http://site.test/" + (hash || ""));
    if (hash) return page;
    await page.waitForFunction((n) => document.querySelectorAll(".cover").length === n, cfg.apps.length - 1, { timeout: 15000 });
    await page.waitForFunction(() => [...document.images].every((i) => i.complete || i.loading === "lazy"), null, { timeout: 15000 });
    return page;
  };
  for (const [label, width, height, dark] of [["phone", 390, 844], ["tablet", 900, 1000], ["desktop", 1280, 900], ["dark", 1280, 900, true]]) {
    const page = await open(width, height, APPS, dark), look = async (where) => { for (const p of await page.evaluate(measure)) problems.push(`${label} ${where}：${p}`); };
    await look("首頁");
    await page.screenshot({ path: path.join(OUT, `site-${label}.png`), fullPage: true });
    await page.click("#app-lowtempanalysis");                       // 點封面：進到那個軟體的頁面
    await page.waitForSelector(".page#app-lowtempanalysis .news");
    await page.click(".page details summary");                      // 整列都能點開以前的版本
    if (!await page.$eval(".page details", (d) => d.open)) problems.push(label + "：以前的版本點不開");
    await look("軟體的頁面");
    await page.screenshot({ path: path.join(OUT, `site-${label}-app.png`), fullPage: true });
    await page.fill("#search", "magpie");                           // 在軟體的頁面上直接找：回到首頁，只剩 Magpie
    await page.waitForFunction(() => document.querySelectorAll(".cover").length === 1);
    const left = await page.$$eval(".cover", (cs) => cs.map((c) => c.id));
    if (left.join() !== "app-magpie") problems.push(`${label}：搜尋 magpie 剩下 ${left.join()}`);
    await look("搜尋");
    await page.fill("#search", "zz找不到");
    if (!(await page.textContent("#apps")).includes("找不到")) problems.push(label + "：搜尋不到的時候要說找不到");
    await page.close();
  }
  for (const [label, width, height] of [["phone", 390, 844], ["desktop", 1280, 900]]) {                  // 47 個軟體
    const page = await open(width, height, MANY);
    for (const p of await page.evaluate(measure)) problems.push(`${label} 47 個軟體：${p}`);
    await page.screenshot({ path: path.join(OUT, `site-${label}-many.png`), fullPage: true });
    const all = await page.$$eval(".cover", (cs) => cs.length);
    await page.click('.chip[data-group="lab"]');                    // 軟體多了才出現的分類：只剩量測與分析
    const lab = await page.$$eval(".cover", (cs) => cs.length);
    if (!(lab > 3 && lab < all)) problems.push(`${label}：點分類後應該變少（${all} → ${lab}）`);
    await page.close();
  }
  for (const [label, width, height] of [["phone", 390, 844], ["desktop", 1280, 900]]) for (const hash of ["", "#app/lowtempanalysis", "#app/inspectr"]) {      // GitHub 慢半秒：讀完時頁面不能跳（v0.94.0）
    const page = await open(width, height, APPS, false, 500, hash);
    await page.waitForFunction(() => /讀取的版本資料/.test(document.getElementById("status").textContent), null, { timeout: 15000 });
    await page.waitForTimeout(200);
    const jump = await page.evaluate(() => window.__jump);
    if (jump > 0.02) problems.push(`${label} ${hash || "首頁"}：讀完資料時頁面會跳（${jump.toFixed(3)}）`);
    if (await page.$(".bone")) problems.push(`${label} ${hash || "首頁"}：讀完了還在閃灰色的條子`);
    await page.evaluate(() => window.scrollTo(0, 600));              // 往下捲：搜尋一直在上面，點得到
    await page.waitForTimeout(100);
    const top = await page.evaluate(() => { const r = document.getElementById("search").getBoundingClientRect(); return [r.top, (document.elementFromPoint(r.left + 30, r.top + 8) || {}).id]; });
    if (!(top[0] >= 0 && top[0] < 60 && top[1] === "search")) problems.push(`${label}：往下捲之後搜尋不見了（${top}）`);
    await page.close();
  }
  await browser.close();
  for (const p of problems) console.log("✗ " + p);
  console.log(problems.length ? `網站檢查：${problems.length} 個問題` : "網站檢查：全部通過");
  process.exit(problems.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
