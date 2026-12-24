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

test("icons and screenshots: only simple relative paths", () => {
  assert.strictEqual(S.assetUrl("icons/magpie.png"), "icons/magpie.png");
  assert.strictEqual(S.assetUrl("shots/magictool.png"), "shots/magictool.png");
  assert.strictEqual(S.assetUrl("../secret.png"), "");
  assert.strictEqual(S.assetUrl("icons/a.png\" onerror=x"), "");
  assert.strictEqual(S.assetUrl("javascript:alert(1)"), "");
  const html = S.renderCard(app("magpie"), null);
  assert.ok(html.includes('src="icons/magpie.png"'));
});

test("groups and search, also with many apps", () => {
  const many = JSON.parse(JSON.stringify(cfg));
  for (let i = 0; i < 40; i++) {
    const a = JSON.parse(JSON.stringify(app("magpie")));
    a.id = "dummy" + i; a.name = "假軟體 " + i; a.group = i % 3 ? "lab" : "nope";
    many.apps.push(a);
  }
  const groups = S.groupsOf(many);
  assert.strictEqual(groups.reduce((n, g) => n + g.apps.length, 0), many.apps.length, "every app is in one group");
  assert.strictEqual(groups[groups.length - 1].label, "其他", "unknown groups go last");
  const all = S.renderAll(many, () => null, {});
  assert.strictEqual((all.match(/<article/g) || []).length, many.apps.length);
  const one = S.renderAll(many, () => null, { query: "magpie" });
  assert.ok(one.includes("app-magpie"));
  assert.ok(!one.includes("app-magictool"));
  assert.ok(S.renderAll(many, () => null, { query: "zzz找不到" }).includes("沒有符合的軟體"));
  const lab = S.renderAll(many, () => null, { group: "lab" });
  assert.ok(!lab.includes("app-dummy0"));
  assert.ok(lab.includes("app-dummy1"));
});

test("card color comes only from a plain hex value", () => {
  const a = JSON.parse(JSON.stringify(app("magpie")));
  a.color = "red;background:url(x)";
  assert.ok(!S.renderCard(a, null).includes("url(x)"));
  a.color = "#12abEF";
  assert.ok(S.renderCard(a, null).includes("--app:#12abEF"));
});

test("group names come from apps.json", () => {
  const labels = S.groupsOf(cfg).map((g) => g.label);
  assert.ok(labels.includes("量測與分析"), labels.join());
  assert.ok(!labels.some((l) => l === undefined || l === "undefined"));
});

test("connect page: yeep.json examples match the repo's own and are escaped", () => {
  const mine = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "yeep.json"), "utf8"));
  assert.deepStrictEqual(S.yeepJsonExample(app("yeephub")), mine);
  cfg.apps.forEach((a) => {
    const ex = S.yeepJsonExample(a);
    assert.strictEqual(ex.yeep, 1);
    assert.ok(ex.id && ex.name && ex.launch.length, a.id);
  });
  const evil = JSON.parse(JSON.stringify(cfg));
  evil.apps[0].name = "<script>alert(1)</script>";
  const html = S.renderConnect(evil);
  assert.ok(!html.includes("<script>alert"));
  assert.ok(html.includes("&lt;script&gt;"));
  assert.ok(html.includes("yeep.json"));
});

test("high-resolution screenshots: srcset only from sizes.json widths", () => {
  assert.strictEqual(S.shotSrcset("shots/magpie.png", null), "");
  assert.strictEqual(S.shotSrcset("shots/magpie.png", [123]), "");          // 不認得的寬度不放
  const s = S.shotSrcset("shots/magpie.png", [480, 1280, "960"]);
  assert.ok(s.includes("shots/magpie.png 640w"));
  assert.ok(s.includes("shots/magpie-w480.webp 480w"));                  // 手機也用 WebP
  assert.ok(s.includes("shots/magpie-w960.webp 960w"));                   // 大張是 WebP（v0.9.0）
  assert.ok(s.includes("shots/magpie-w1280.webp 1280w"));
  assert.ok(s.includes('sizes="'));
  const card = S.renderCard(Object.assign({}, app("magpie"), { screenshot_hd: [960] }), null);
  assert.ok(card.includes('srcset="shots/magpie.png 640w, shots/magpie-w960.webp 960w"'));
  assert.ok(!S.renderCard(app("magpie"), null).includes("srcset"));       // 沒有高解析度版：照舊一張
});

test("pending versions show on the card (not Tallomi), from public GitHub data", () => {
  const byId = Object.fromEntries(cfg.apps.map((a) => [a.id, a]));
  const site = S;
  assert.equal(site.pendingSource(byId.tallomi), null);
  for (const a of cfg.apps.filter((x) => x.id !== "tallomi")) {
    const src = site.pendingSource(a);
    assert.ok(src.url.startsWith("https://raw.githubusercontent.com/" + a.repo + "/pending/"), a.id);
    assert.ok(src.runs.startsWith("https://api.github.com/repos/" + a.repo + "/commits/pending/check-runs"), a.id);
  }
  assert.equal(site.pendingVersion(byId.yeephub, '{"version": "0.16.0"}'), "0.16.0");
  assert.equal(site.pendingVersion(byId.yeephub, "not json"), "");
  assert.equal(site.pendingVersion(byId.magpie, '__version__ = "0.5.4"\n'), "0.5.4");
  assert.equal(site.pendingVersion(byId.inspectr, 'x = 1\nVERSION = "1.5.7"\n'), "1.5.7");
  assert.equal(site.pendingVersion(byId.inspectr, null), "");
  const run = (status, conclusion) => ({ status, conclusion });
  assert.equal(site.summarizeRuns({ check_runs: [run("completed", "success"), run("completed", "skipped")] }).state, "success");
  assert.equal(site.summarizeRuns({ check_runs: [run("completed", "success"), run("in_progress", null)] }).state, "running");
  assert.equal(site.summarizeRuns({ check_runs: [run("completed", "failure"), run("in_progress", null)] }).state, "failure");
  assert.equal(site.summarizeRuns({ check_runs: [] }).state, "none");
  const info = { version: "0.15.0", date: "", notes: [], history: [], downloads: [] };
  assert.equal(site.pendingLine({ version: "0.16.0", ci: { state: "success" } }, info), "下一版準備中：v0.16.0（測試通過，可以收）");
  assert.equal(site.pendingLine({ version: "0.16.0", ci: { state: "running", text: "雲端測試還在跑" } }, info),
    "下一版準備中：v0.16.0（雲端測試還在跑）");
  assert.equal(site.pendingLine({ version: "0.15.0", ci: { state: "success" } }, info), "");     // 已經發佈了
  assert.equal(site.pendingLine(null, info), "");
  const html = site.renderCard(byId.yeephub, info, { pending: { version: "0.16.0<b>", ci: { state: "x\"y" } } });
  assert.ok(!html.includes("<b>") && !html.includes('x"y'));
  assert.ok(html.includes("下一版準備中：v0.16.0&lt;b&gt;"));
});

test("🆕 for versions published in the last 24 hours (v0.22.0)", () => {
  const now = Date.parse("2026-12-16T12:00:00Z");
  assert.equal(S.isFresh({ released_at: "2026-12-16T01:00:00Z", date: "2026-12-16" }, now), true);
  assert.equal(S.isFresh({ released_at: "2026-12-15T11:00:00Z", date: "2026-12-15" }, now), false);   // 25 小時前
  assert.equal(S.isFresh({ date: "2026-12-16" }, now), true);           // 只有日期：今天、昨天算
  assert.equal(S.isFresh({ date: "2026-12-10" }, now), false);
  assert.equal(S.isFresh({ date: "" }, now), false);
  assert.equal(S.isFresh(null, now), false);
  const rel = S.normalizeReleases({ published: { assets: {} } },
    [{ tag_name: "v1.6.0", published_at: "2026-12-16T03:00:00Z", body: "x", assets: [] }]);
  assert.equal(rel.released_at, "2026-12-16T03:00:00Z");
  const app = cfg.apps.find((a) => a.id === "magpie");
  const html = S.renderCard(app, { version: "0.6.0", date: "2026-12-16", notes: [], history: [], downloads: [] }, { now });
  assert.ok(html.includes("🆕"));
  const old = S.renderCard(app, { version: "0.5.0", date: "2026-11-01", notes: [], history: [], downloads: [] }, { now });
  assert.ok(!old.includes("🆕"));
});

test("每個軟體一頁：#app/<id>（v0.34.0）", () => {
  assert.equal(S.appFromHash("#app/magictool"), "magictool");
  assert.equal(S.appFromHash("#app/"), "");
  assert.equal(S.appFromHash("#app/<script>"), "");
  assert.equal(S.appFromHash(""), "");
  const hist = [["0.3.0", "2026-12-01", ["c"]], ["0.2.0", "2026-11-01", ["b"]], ["0.1.0", "2026-10-01", ["最舊的"]]];
  const info = { version: "0.4.0", date: "2026-12-20", notes: ["新的"], history: hist, downloads: [] };
  const html = S.renderPage(cfg, "magpie", () => info, {});
  assert.ok(html.includes("← 全部軟體"));
  assert.ok(html.includes("data-copy-url") && html.includes("data-share-url hidden"));   // v0.35.0：複製網址、手機的分享
  assert.ok(html.includes("怎麼裝"));
  assert.ok(html.includes("<details open>"));
  assert.ok(html.includes("v0.2.0") && !html.includes("最舊的"));        // 只放最近三版
  assert.ok(!html.includes("#app/magpie"));                               // 自己的頁面上不再放「這個軟體的頁面」
  const app = cfg.apps.find((a) => a.id === "magpie");
  const card = S.renderCard(app, info, {});
  assert.ok(card.includes('href="#app/magpie"'));
  assert.ok(card.includes("最舊的"));                                      // 首頁的卡片照舊有全部紀錄
  assert.ok(S.renderPage(cfg, "nope", () => null, {}).includes("找不到這個軟體"));
  assert.ok(S.howToInstall(cfg.apps.find((a) => a.id === "tallomi")).includes("Tallomi 網站"));
  assert.ok(!S.renderPage(cfg, "tallomi", () => null, {}).includes("待收"));
});

test("newly added apps get a badge for two weeks", () => {
  const day = (n) => new Date(2036, 2, 10 + n, 12).getTime();
  const app = { id: "x", name: "X", repo: "A/B", published: { kind: "main_release_json" }, added: "2036-03-10" };
  assert.ok(S.isNewApp(app, day(0)));
  assert.ok(S.isNewApp(app, day(13)));
  assert.ok(!S.isNewApp(app, day(14)));
  assert.ok(!S.isNewApp({ id: "x" }, day(0)));
  assert.ok(!S.isNewApp({ added: "<b>" }, day(0)));
  assert.ok(S.renderCard(app, null, { now: day(1) }).includes("新加入"));
  assert.ok(!S.renderCard(app, null, { now: day(30) }).includes("新加入"));
});

test("connect page shows how to allow updates", () => {
  const html = S.renderConnect({ apps: [] });
  for (const must of ["release", "keep", "Tool-windows.zip", "SHA-256", "允許從 GitHub 更新"]) assert.ok(html.includes(must), must);
  const doc = require("fs").readFileSync(require("path").join(__dirname, "..", "docs", "integration.md"), "utf8");
  for (const k of ["release", "keep"]) {      // 和 docs/integration.md 的範例一樣
    assert.ok(doc.includes(`"${k}": ` + JSON.stringify(S.UPDATE_EXAMPLE[k]).replace(/":"/g, '": "').replace(/","/g, '", "')), k);
  }
});

test("「我想…」：從想做的事找軟體，每一個都連得到", () => {
  const html = S.renderWants(cfg);
  assert.ok(cfg.hub.wants.length >= 4);
  for (const w of cfg.hub.wants) { assert.ok(app(w.app), w.app); assert.ok(html.includes('href="#app/' + w.app + '"') && html.includes(w.text)); }
  assert.ok(!html.includes("magpie"));                                      // 存社群影片的不和實驗室工具一起推
  assert.strictEqual(S.renderWants({ apps: cfg.apps, hub: {} }), "");
  assert.ok(!S.renderWants({ apps: cfg.apps, hub: { wants: [{ text: "<b>x", app: "daybook" }, { text: "沒有", app: "nope" }] } }).includes("<b>x</b>"));
});

test("第一次來的人：最上面就有這是什麼、三步、下載；手機上改說哪幾個直接能用（v0.52.0）", () => {
  const html = S.renderStart(cfg, {});
  assert.ok(html.includes("下載 " + cfg.hub.name) && html.includes(app("yeephub").entries[0].url));
  assert.equal((html.match(/<li>/g) || []).length, 3);
  for (const word of ["pending", "Python", "GitHub", "repo"]) assert.ok(!html.includes(word), word);
  const phone = S.renderStart(cfg, { phone: true });
  assert.ok(!phone.includes(".zip"));                                       // 手機下載了也不能裝
  for (const id of cfg.hub.start.phone_apps) assert.ok(app(id) && phone.includes("#app/" + id));
  assert.equal(S.isPhone({ userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)" }), true);
  assert.equal(S.isPhone({ userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64)" }), false);
  assert.equal(S.renderStart({ apps: cfg.apps, hub: {} }, {}), "");
  assert.ok(!S.renderStart({ apps: cfg.apps, hub: { start: { title: "<b>x", steps: ["<i>"] } } }, {}).match(/<b>x|<i>/));
});

test("適合誰、不適合誰、自己的裝法只在軟體自己的頁面", () => {
  const page = S.renderPage(cfg, "daybook", () => null, {});
  assert.ok(page.includes("不適合") && page.includes("正式實驗紀錄本") && page.includes("不用先裝 Python") && page.includes("仍要執行"));
  assert.ok(!S.renderCard(app("daybook"), null).includes("正式實驗紀錄本"));
  assert.strictEqual(S.renderFit(app("tallomi")), "");
  assert.ok(S.howToInstall(app("magictool")).includes("#app/yeephub"));
});

test("「試兩週」的回饋：只組成一段字，不送出去", () => {
  const T = require("../docs/try.js");
  assert.strictEqual(T.feedback({}), "");
  assert.strictEqual(T.feedback({ "f-app": " Daybook ", "f-bad": "找不到\n匯出" }), "試用兩週的回饋\n用了：Daybook\n卡在：找不到\n匯出");
  const src = fs.readFileSync(path.join(__dirname, "..", "docs", "try.js"), "utf8") + fs.readFileSync(path.join(__dirname, "..", "docs", "try.html"), "utf8");
  assert.ok(!/fetch\(|XMLHttpRequest|sendBeacon|<form/.test(src));
});

test("實驗室的軟體都寫了適合誰、不適合誰", () => {
  for (const id of ["magictool", "lowtempanalysis", "daybook", "inspectr", "notebook"]) {
    const f = app(id).fit;
    assert.ok(f && f.yes.length && f.no.length, id);
  }
});
