// 雲端 CI 用：用 Chromium 打開網站（GitHub 的資料用假的），手機 390 寬、電腦 1200 寬各截一張，
// 檢查沒有東西超出畫面（不能左右捲）、每張卡片都出來了。需要 playwright（CI 才裝）。
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const DOCS = path.join(__dirname, "..", "docs");
const OUT = process.argv[2] || "site-shots";
const APP_COUNT = JSON.parse(fs.readFileSync(path.join(DOCS, "apps.json"), "utf8")).apps.length;   // 清單裡有幾個軟體就該有幾張卡片（v0.43.0：不寫死）
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
                ".png": "image/png" };
const rel = (v) => JSON.stringify({ version: v, date: "2026-12-13", notes: ["這一版改了一個很長的地方，讓手機上也要能換行，不會超出畫面" + "很長".repeat(10)],
                                     history: [{ version: "0.9.0", date: "2026-12-01", notes: ["舊的"] }] });
const releases = JSON.stringify([{ tag_name: "v1.5.4", published_at: "2026-12-01T00:00:00Z", body: "- 修好",
  assets: [{ name: "Inspectr-windows.zip", browser_download_url: "https://example.com/w.zip", size: 2000000 },
           { name: "Inspectr-macos.zip", browser_download_url: "https://example.com/m.zip", size: 3000000 },
           { name: "NotebookLauncher-windows.zip", browser_download_url: "https://example.com/n.zip", size: 2000000 }] }]);

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch();
  const problems = [];
  for (const [label, width, height] of [["phone", 390, 844], ["desktop", 1200, 900]]) {
    const page = await browser.newPage({ viewport: { width, height } });
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.host === "site.test") {
        const file = path.join(DOCS, url.pathname === "/" ? "index.html" : url.pathname.slice(1));
        if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: "" });
        return route.fulfill({ status: 200, contentType: TYPES[path.extname(file)] || "text/plain", body: fs.readFileSync(file) });
      }
      if (url.host === "api.github.com") return route.fulfill({ status: 200, contentType: "application/json", body: releases });
      if (url.host === "raw.githubusercontent.com") {
        if (url.pathname.endsWith("manifest.json"))
          return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ version: "1.81.23", released: "2026-12-13", notes: ["修"] }) });
        if (url.pathname.endsWith("release.json"))
          return route.fulfill({ status: 200, contentType: "application/json", body: rel("1.0.0") });
        return route.fulfill({ status: 404, body: "" });          // 圖示：顯示字母代替
      }
      return route.abort();
    });
    await page.goto("http://site.test/");
    await page.waitForFunction(() => document.querySelectorAll(".card .version").length >= 6, null, { timeout: 15000 });
    await page.click("#app-lowtempanalysis summary");             // 整列都能點開版本紀錄
    const open = await page.$eval("#app-lowtempanalysis details", (d) => d.open);
    if (!open) problems.push(label + ": 版本紀錄點不開");
    const sizes = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, w: window.innerWidth,
                                               cards: document.querySelectorAll(".card").length }));
    if (sizes.sw > sizes.w + 1) problems.push(`${label}: 內容比畫面寬（${sizes.sw} > ${sizes.w}），要左右捲`);
    if (sizes.cards !== APP_COUNT) problems.push(`${label}: 有 ${sizes.cards} 張卡片，清單裡是 ${APP_COUNT} 個軟體`);
    await page.screenshot({ path: path.join(OUT, `site-${label}.png`), fullPage: true });
    await page.fill("#search", "magpie");                           // 搜尋：只剩 Magpie
    const left = await page.$$eval(".card", (cs) => cs.map((c) => c.id));
    if (left.join() !== "app-magpie") problems.push(`${label}: 搜尋 magpie 剩下 ${left.join()}`);
    await page.fill("#search", "");
    await page.click('.chip[data-group="lab"]');                    // 分類：只剩量測與分析
    const lab = await page.$$eval(".group-title", (hs) => hs.length);
    if (lab !== 1) problems.push(`${label}: 點分類後應該只剩一組（${lab}）`);
    await page.close();
  }
  await browser.close();
  for (const p of problems) console.log("✗ " + p);
  console.log(problems.length ? `網站檢查：${problems.length} 個問題` : "網站檢查：全部通過");
  process.exit(problems.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
