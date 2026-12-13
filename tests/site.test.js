// 網站的純函式測試（Node 內建的 test runner，不用裝任何套件）：node --test tests/
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const S = require("../docs/app.js");

const cfg = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "docs", "apps.json"), "utf8"));
const app = (id) => cfg.apps.find((a) => a.id === id);

test("escape everything that comes from GitHub", () => {
  const info = S.normalizeReleaseJson(app("magictool"), { version: "1.0.0", notes: ["<img src=x onerror=alert(1)>"] });
  const html = S.renderCard(app("magictool"), info);
  assert.ok(!html.includes("<img src=x"));
  assert.ok(html.includes("&lt;img src=x"));
  assert.strictEqual(S.safeUrl("javascript:alert(1)"), "");
  assert.strictEqual(S.safeUrl("https://a.b/c"), "https://a.b/c");
});

test("versions compare as numbers", () => {
  assert.ok(S.newer("1.10.0", "1.9.9"));
  assert.ok(!S.newer("1.0.0", "1.0.0"));
});

test("release.json with history", () => {
  const info = S.normalizeReleaseJson(app("lowtempanalysis"), {
    version: "2.51.0", date: "2026-12-12", notes: ["- 新"], history: [{ version: "2.50.0", date: "2026-12-10", notes: ["舊"] }],
  });
  assert.strictEqual(info.version, "2.51.0");
  assert.deepStrictEqual(info.notes, ["新"]);
  assert.strictEqual(info.history[0][0], "2.50.0");
  assert.ok(info.downloads[0].url.includes("Yeep112/LowTempAnalysis/archive/refs/heads/main.zip"));
  const html = S.renderCard(app("lowtempanalysis"), info);
  assert.ok(html.includes("<details>"), "version history is a whole-row toggle");
  assert.ok(html.includes("v2.50.0"));
});

test("github releases: windows and mac buttons", () => {
  const info = S.normalizeReleases(app("inspectr"), [
    { tag_name: "v1.5.4", published_at: "2026-12-01T00:00:00Z", body: "- 修好",
      assets: [{ name: "Inspectr-windows.zip", browser_download_url: "https://x/w.zip", size: 2000000 },
               { name: "Inspectr-macos.zip", browser_download_url: "https://x/m.zip", size: 3000000 }] },
    { tag_name: "v1.5.3", published_at: "2026-11-01T00:00:00Z", body: "舊", assets: [] },
  ]);
  assert.strictEqual(info.version, "1.5.4");
  assert.deepStrictEqual(info.downloads.map((d) => d.label), ["Windows 版", "Mac 版"]);
  const html = S.renderCard(app("inspectr"), info);
  assert.ok(html.includes("非官方"));
  assert.ok(html.includes("plottr"));
  assert.strictEqual(S.normalizeReleases(app("inspectr"), []), null);
});

test("magpie: two entries and the disclaimer", () => {
  const info = S.normalizeReleaseJson(app("magpie"), { version: "0.5.2", notes: [] });
  const html = S.renderCard(app("magpie"), info);
  assert.ok(html.includes("iPhone 捷徑"));
  assert.ok(html.includes("電腦版"));
  assert.ok(html.includes("https://www.icloud.com/shortcuts/"));
  assert.ok(html.includes("Yeep112/Magpie/archive/refs/heads/main.zip"));
  assert.ok(html.includes("著作權"));
});

test("tallomi links to its own website, even before data loads", () => {
  const html = S.renderCard(app("tallomi"), null, { error: "讀取中…" });
  assert.ok(html.includes(app("tallomi").published.website));
  const info = S.normalizeTallomi(app("tallomi"), { version: "1.81.23", released: "2026-12-13", notes: ["修"] });
  assert.ok(S.renderCard(app("tallomi"), info).includes("v1.81.23"));
});

test("every app has a data source and renders", () => {
  for (const a of cfg.apps) {
    assert.ok(S.sources(a), a.id);
    assert.ok(S.renderCard(a, null).includes(a.name));
  }
});

test("status line", () => {
  assert.ok(S.statusText({ offline: true, oldest: Date.now(), failed: [] }).includes("沒有網路"));
  assert.ok(S.statusText({ offline: false, oldest: 0, failed: ["Magpie"] }).includes("讀不到：Magpie"));
});

test("no account system, no tracking", () => {
  const html = fs.readFileSync(path.join(__dirname, "..", "docs", "index.html"), "utf8");
  const js = fs.readFileSync(path.join(__dirname, "..", "docs", "app.js"), "utf8");
  for (const bad of ["google-analytics", "gtag(", "password", "login"]) {
    assert.ok(!html.includes(bad) && !js.includes(bad), bad);
  }
});
