// Yeep Hub 網站：讀 apps.json，每個軟體一張卡片（說明、目前版本、下載、版本紀錄）。
// 沒有帳號、不收集資料。版本資料存在 localStorage（30 分鐘內不重抓；沒網路時顯示上次讀到的）。
// 純函式（normalize*、render*、newer…）在 Node 裡測試：tests/site.test.js。
(function (root) {
  "use strict";

  var CACHE_KEY = "yeephub-site-cache-v1";
  var FRESH_MS = 30 * 60 * 1000;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // 只允許 https 連結（清單和 GitHub 回來的網址都過這一關）
  function safeUrl(u) {
    return /^https:\/\/[^\s"'<>]+$/.test(String(u || "")) ? String(u) : "";
  }

  // 網站自己的圖（icons/xxx.png、shots/xxx.png）：只收簡單的相對路徑，不收 .. 或其他網址
  function assetUrl(u) {
    u = String(u || "");
    if (/^(icons|shots)\/[\w\-]+\.(png|jpg|webp)$/.test(u)) return u;
    return safeUrl(u);
  }

  function parseVersion(v) {
    var n = (String(v || "").match(/\d+/g) || []).slice(0, 3).map(Number);
    while (n.length < 3) n.push(0);
    return n;
  }

  function newer(a, b) {
    var x = parseVersion(a), y = parseVersion(b);
    for (var i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i];
    return false;
  }

  function cleanNotes(lines, limit) {
    var out = [];
    (lines || []).forEach(function (l) {
      l = String(l).replace(/^[\s\-*•#]+/, "").trim();
      if (l) out.push(l);
    });
    return out.slice(0, limit || 20);
  }

  // ---- 各種發佈方式 → 同一種格式 {version, date, notes, history[[v,d,notes]], downloads[{label,url,note}]} ----
  function normalizeReleaseJson(app, rel) {
    var hist = (rel.history || []).filter(function (h) { return h.version !== rel.version; })
      .slice(0, 20).map(function (h) { return [String(h.version || "?"), h.date || "", cleanNotes(h.notes, 12)]; });
    return {
      version: String(rel.version || ""), date: rel.date || "", notes: cleanNotes(rel.notes),
      history: hist, downloads: [zipDownload(app)]
    };
  }

  function zipDownload(app) {
    return { label: "下載", url: "https://github.com/" + app.repo + "/archive/refs/heads/main.zip",
             note: app.install && app.install.how_to ? app.install.how_to : "" };
  }

  function normalizeReleases(app, releases) {
    var rels = (releases || []).filter(function (r) { return !r.draft && !r.prerelease; });
    if (!rels.length) return null;
    var top = rels[0], assets = (app.published && app.published.assets) || {};
    var downloads = [];
    [["windows", "Windows 版"], ["mac", "Mac 版"]].forEach(function (p) {
      var want = assets[p[0]];
      var a = (top.assets || []).filter(function (x) { return x.name === want; })[0];
      if (a) downloads.push({ label: p[1], url: a.browser_download_url, size: a.size });
    });
    return {
      version: String(top.tag_name || "").replace(/^[vV]/, ""), date: String(top.published_at || "").slice(0, 10),
      released_at: String(top.published_at || ""),
      notes: cleanNotes(String(top.body || "").split(/\r?\n/)),
      history: rels.slice(1, 10).map(function (r) {
        return [String(r.tag_name || "").replace(/^[vV]/, ""), String(r.published_at || "").slice(0, 10),
                cleanNotes(String(r.body || "").split(/\r?\n/), 8)];
      }),
      downloads: downloads
    };
  }

  function normalizeTallomi(app, man) {
    return {
      version: String(man.version || ""), date: man.released || "", notes: cleanNotes(man.notes), history: [],
      downloads: [{ label: "前往 Tallomi 網站", url: app.published.website, note: "下載、安裝和更新都在 Tallomi 的網站" }]
    };
  }

  function sources(app) {
    var kind = app.published.kind;
    if (kind === "main_release_json")
      return { url: "https://raw.githubusercontent.com/" + app.repo + "/main/release.json", fn: normalizeReleaseJson };
    if (kind === "github_release")
      return { url: "https://api.github.com/repos/" + app.repo + "/releases?per_page=10", fn: normalizeReleases };
    if (kind === "tallomi_manifest")
      return { url: "https://raw.githubusercontent.com/" + app.repo + "/main/" + (app.published.manifest || "manifest.json"),
               fn: normalizeTallomi };
    return null;
  }

  // ---- 待收的版本（v0.16.0）：Claude 推到 pending、還沒收的版本，手機上看得到回去要收什麼 ----
  // 只看公開的 GitHub 資料（pending 分支上的版本檔、雲端測試結果）；Tallomi 不顯示（它的 pending 是更新包，帳本的事不放網站）
  function pendingSource(app) {
    var p = (app.owner || {}).pending || {};
    if (p.kind !== "branch" || !p.version_from || !p.version_from.file || !app.repo) return null;
    return { url: "https://raw.githubusercontent.com/" + app.repo + "/pending/" + p.version_from.file,
             runs: "https://api.github.com/repos/" + app.repo + "/commits/pending/check-runs?per_page=100",
             from: p.version_from };
  }

  function pendingVersion(app, text) {
    var src = pendingSource(app);
    if (!src || text == null) return "";
    var from = src.from;
    if (from.json) {
      try { return String(JSON.parse(text)[from.json] || ""); } catch (e) { return ""; }
    }
    if (from.regex) {
      var m;
      try { m = new RegExp(from.regex, "m").exec(String(text)); } catch (e) { return ""; }
      return m && m[1] ? String(m[1]) : "";
    }
    return "";
  }

  // GitHub check-runs → {state: success／running／failure／none, text}（和 Yeep Hub 的 net.summarize_runs 同一套）
  function summarizeRuns(data) {
    var runs = (data && data.check_runs) || [];
    if (!runs.length) return { state: "none", text: "還沒有雲端測試紀錄" };
    var bad = runs.filter(function (r) {
      return r.status === "completed" && ["success", "skipped", "neutral"].indexOf(r.conclusion) < 0;
    });
    if (bad.length) return { state: "failure", text: "雲端測試沒有通過" };
    if (runs.some(function (r) { return r.status !== "completed"; })) return { state: "running", text: "雲端測試還在跑" };
    return { state: "success", text: "雲端測試通過" };
  }

  // 卡片上那一行；沒有待收（沒有、或和已發佈的一樣）→ ""
  function pendingLine(pending, info) {
    if (!pending || !pending.version) return "";
    if (info && info.version && !newer(pending.version, info.version)) return "";
    var ci = pending.ci || {};
    var tail = ci.state === "success" ? "（測試通過，可以收）" : ci.text ? "（" + ci.text + "）" : "";
    return "下一版準備中：v" + pending.version + tail;          // v0.52.0：路過的人也看得懂，不寫 pending
  }

  function fmtBytes(n) {
    if (!n) return "";
    if (n >= 1048576) return (n / 1048576).toFixed(1) + " MB";
    return Math.max(1, Math.round(n / 1024)) + " KB";
  }

  // ---- 畫卡片（回傳 HTML 字串；所有文字都先 esc） ----
  // 高解析度截圖（v0.8.0）：shots/sizes.json 說有哪幾種寬度（shots/x-w960.png…），瀏覽器依卡片寬度和螢幕縮放挑
  var HD_WIDTHS = [480, 800, 960, 1280];
  var WEBP_WIDTHS = [480, 800, 960, 1280];   // 網站一律用 WebP（v0.9.0；tools/shots_from_log.py 的 WEBP_WIDTHS）
  function shotSrcset(shot, widths) {
    if (!widths || !widths.length || !/\.png$/.test(shot)) return "";
    var stem = shot.slice(0, -4), parts = [shot + " 640w"];
    widths.forEach(function (w) {
      w = Number(w);
      if (HD_WIDTHS.indexOf(w) >= 0)
        parts.push(stem + "-w" + w + (WEBP_WIDTHS.indexOf(w) >= 0 ? ".webp " : ".png ") + w + "w");
    });
    if (parts.length < 2) return "";
    return ' srcset="' + esc(parts.join(", ")) + '" sizes="(max-width: 420px) 94vw, (max-width: 760px) 46vw, 360px"';
  }

  // 最近 24 小時發佈的版本標 🆕（v0.22.0）：有完整時間（Release 的 published_at）就照時間；
  // 只有日期的（release.json 的 date）算今天和昨天（看不出幾點發佈的）
  var FRESH_MS = 24 * 3600 * 1000;
  function isFresh(info, now) {
    if (!info) return false;
    now = now || Date.now();
    var at = Date.parse(info.released_at || "");
    if (!isNaN(at)) return now - at >= -3600000 && now - at < FRESH_MS;
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(info.date || ""));
    if (!m) return false;
    var day = new Date(+m[1], +m[2] - 1, +m[3]).getTime();
    return now - day >= -3600000 && now - day < 2 * FRESH_MS;
  }

  // 兩週內加進清單的軟體（v0.44.0；apps.json 的 added，和桌面版一樣）
  var NEW_APP_DAYS = 14;
  function isNewApp(app, now) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String((app || {}).added || ""));
    if (!m) return false;
    var age = (now || Date.now()) - new Date(+m[1], +m[2] - 1, +m[3]).getTime();
    return age >= -86400000 && age < NEW_APP_DAYS * 86400000;
  }

  function renderCard(app, info, opts) {
    opts = opts || {};
    var h = [];
    var color = /^#[0-9a-fA-F]{6}$/.test(app.color || "") ? app.color : "";
    h.push('<article class="card" id="app-' + esc(app.id) + '"' + (color ? ' style="--app:' + color + '"' : "") + ">");
    var icon = assetUrl(app.icon);
    h.push('<div class="card-head">' + (icon ? '<img class="icon" src="' + esc(icon) + '" alt="" loading="lazy">'
      : '<div class="icon" aria-hidden="true">' + esc(app.name.charAt(0)) + "</div>"));
    h.push("<div><h2>" + esc(app.name) + (app.unofficial ? '<span class="badge">非官方</span>' : "") +
      (isNewApp(app, opts.now) ? '<span class="badge new">新加入</span>' : "") + "</h2>");
    h.push('<p class="note">' + esc(app.plain || app.tagline || "") + "</p></div></div>");
    var shot = assetUrl(app.screenshot);
    if (shot) h.push('<img class="shot" src="' + esc(shot) + '"' + shotSrcset(shot, app.screenshot_hd) + ' alt="' +
      esc(app.name) + ' 的畫面" loading="lazy" onerror="this.remove()">');
    if (app.description) h.push("<p>" + esc(app.description) + "</p>");
    if (app.requires) h.push('<p class="warn">需要：' + esc(app.requires) + "</p>");
    if (info) {
      h.push('<p class="version">最新版 v' + esc(info.version) + (info.date ? "（" + esc(info.date) + "）" : "") +
        (isFresh(info, opts.now) ? ' <span class="fresh" title="最近 24 小時發佈的">🆕</span>' : "") + "</p>");
      var pl = pendingLine(opts.pending, info);
      if (pl) h.push('<p class="pending ' + esc((opts.pending.ci || {}).state || "none") + '">' + esc(pl) + "</p>");
    } else {
      h.push('<p class="note">' + esc(opts.error || "還沒讀到版本資料") + "</p>");
    }
    var buttons = [];
    (app.entries || []).forEach(function (e) {
      var url = e.download === "main_zip" ? zipDownload(app).url : safeUrl(e.url);
      if (url) buttons.push({ label: e.label, url: url, note: e.note });
    });
    if (!(app.entries || []).length && info) buttons = buttons.concat(info.downloads || []);
    if (!(app.entries || []).length && !info && app.published.kind === "tallomi_manifest")
      buttons.push({ label: "前往 Tallomi 網站", url: app.published.website });
    if (buttons.length) {
      h.push('<div class="buttons">');
      buttons.forEach(function (b, i) {
        var url = safeUrl(b.url);
        h.push('<a class="btn' + (i ? " secondary" : "") + '" href="' + esc(url) + '" rel="noopener"' +
          (url ? "" : ' aria-disabled="true"') + ">" + esc(b.label) + (b.size ? "（" + esc(fmtBytes(b.size)) + "）" : "") + "</a>");
      });
      h.push("</div>");
      // 首頁只寫第一顆按鈕的說明（v0.52.0）：四顆各一段，卡片變得很長；其他的在軟體自己的頁面
      (opts.page ? buttons : buttons.slice(0, 1)).forEach(function (b) { if (b.note) h.push('<p class="note">' + esc(b.label) + "：" + esc(b.note) + "</p>"); });
    }
    if (app.disclaimer) h.push('<p class="warn">' + esc(app.disclaimer) + "</p>");
    if (opts.page) h.push(renderFit(app) + howToInstall(app));
    if (info && (info.notes.length || info.history.length)) {
      // 軟體自己的頁面（v0.34.0）：直接攤開，只放最近三版
      h.push(opts.page ? "<details open><summary>最近三版改了什麼</summary>" : "<details><summary>這一版改了什麼、版本紀錄</summary>");
      if (info.notes.length) h.push("<h3>v" + esc(info.version) + "</h3>" + list(info.notes));
      (opts.page ? info.history.slice(0, 2) : info.history).forEach(function (x) {
        h.push("<h3>v" + esc(x[0]) + (x[1] ? "（" + esc(x[1]) + "）" : "") + "</h3>" + list(x[2]));
      });
      h.push("</details>");
    }
    if (!opts.page) h.push('<p class="more"><a href="#app/' + esc(app.id) + '">' + esc(app.name) + " 的頁面（可以把網址傳給別人）</a></p>");
    h.push("</article>");
    return h.join("");
  }

  // ---- 每個軟體一頁（v0.34.0）：網址是 …/#app/<id>，可以直接傳給同事；資料和首頁同一份（離線也看得到上次的） ----
  function appFromHash(hash) {
    var m = /^#app\/([A-Za-z0-9_-]{1,40})$/.exec(String(hash || ""));
    return m ? m[1] : "";
  }

  /** 適合誰、不適合誰（apps.json 的 fit）：不適合的先講清楚，才不會裝了才發現。 */
  function renderFit(app) {
    var f = app.fit || {};
    if (!(f.yes || []).length && !(f.no || []).length) return "";
    function part(title, items) { return (items || []).length ? "<div><h3>" + title + "</h3>" + list(items) + "</div>" : ""; }
    return '<section class="fit">' + part("適合", f.yes) + part("不適合", f.no) + "</section>";
  }

  /** 第一次來的人（v0.52.0）：一句話說這是什麼、三步、一顆下載。以前「下載 Yeep Hub」在最底下，要捲過七張卡片。
      手機上不能裝 Yeep Hub：改說哪幾個軟體手機直接能用。 */
  function renderStart(cfg, opts) {
    var hub = (cfg.apps || []).filter(function (a) { return a.role === "hub"; })[0], st = (cfg.hub || {}).start;
    if (!hub || !st || !st.title) return "";
    var phone = !!(opts || {}).phone, first = (hub.entries || [])[0] || {}, url = safeUrl(first.url), h = ['<section class="start"><div>'];
    h.push("<h2>" + esc(st.title) + "</h2>");
    if (phone) {
      var by = {};
      cfg.apps.forEach(function (a) { by[a.id] = a; });
      h.push("<p>" + esc(st.phone || "") + "</p></div><div class=\"buttons\">");
      (st.phone_apps || []).forEach(function (id) {
        if (by[id]) h.push('<a class="btn" href="#app/' + esc(id) + '">' + esc(by[id].name) + "</a>");
      });
      h.push("</div></section>");
      return h.join("");
    }
    h.push("<p>" + esc(st.text || "") + "</p><ol>" + (st.steps || []).map(function (s) { return "<li>" + esc(s) + "</li>"; }).join("") + "</ol></div>");
    if (url) h.push('<div class="buttons"><a class="btn big" href="' + esc(url) + '" rel="noopener">下載 ' + esc(hub.name) + "</a>" +
      '<a class="btn secondary" href="#app/' + esc(hub.id) + '">Mac、其他裝法</a></div>');
    h.push("</section>");
    return h.join("");
  }

  function isPhone(nav) {
    return /iPhone|iPod|Android.*Mobile/.test(String((nav || {}).userAgent || ""));
  }

  /** 首頁最上面「我想…」（apps.json 的 hub.wants）：新來的人不認得名字，從想做的事找。 */
  function renderWants(cfg) {
    var by = {};
    (cfg.apps || []).forEach(function (a) { by[a.id] = a; });
    var items = ((cfg.hub || {}).wants || []).filter(function (w) { return w && w.text && by[w.app]; });
    if (!items.length) return "";
    return '<section class="wants"><h2>我想…</h2><div>' + items.map(function (w) {
      var a = by[w.app], color = /^#[0-9a-fA-F]{6}$/.test(a.color || "") ? a.color : "";
      return '<a href="#app/' + esc(a.id) + '"' + (color ? ' style="--app:' + color + '"' : "") + "><b>" + esc(w.text) + "</b><span>" + esc(a.name) + "</span></a>";
    }).join("") + "</div></section>";
  }

  function howToInstall(app) {
    var kind = (app.published || {}).kind, h = ['<section class="howto"><h3>怎麼裝</h3><ol>'];
    if (app.id === "yeephub") {
      h.push("<li>按上面的下載，解壓縮到你想放的資料夾。</li><li>雙擊資料夾裡的 YeepHub 打開。</li>" +
        "<li>之後有新版，Yeep Hub 自己會通知你。</li>");
    } else if (kind === "tallomi_manifest") {
      h.push("<li>按上面的按鈕到 Tallomi 網站，照那裡的說明安裝（電腦版和手機版都在那裡）。</li>");
    } else if (Array.isArray(app.howto) && app.howto.length) {       // 軟體自己的裝法（apps.json 的 howto，v0.45.0）
      app.howto.forEach(function (s) { h.push("<li>" + esc(s) + "</li>"); });
    } else {
      h.push("<li>最省事：先裝 <a href=\"#app/yeephub\">Yeep Hub</a>（Windows 免安裝版裡面已經有 Python 和分析要用的套件），在裡面找到「" + esc(app.name) + "」按「安裝」；之後有新版會通知你，按一下就更新。</li>" +
        "<li>不裝 Yeep Hub 也可以：按上面的下載，解壓縮後照資料夾裡的說明打開。</li>");
    }
    if (app.requires) h.push("<li>需要：" + esc(app.requires) + "</li>");
    h.push("</ol></section>");
    return h.join("");
  }

  function renderPage(cfg, id, infoOf, opts) {
    opts = opts || {};
    var app = (cfg.apps || []).filter(function (a) { return a.id === id; })[0];
    var back = '<p class="back"><a href="#">← 全部軟體</a>　<button type="button" class="link" data-copy-url>複製這頁的網址</button>' +
      '　<button type="button" class="link" data-share-url hidden>分享…</button></p>';
    if (!app) return back + '<p class="note">找不到這個軟體（網址可能打錯了）。</p>';
    return back + renderCard(app, infoOf(app), { page: true, now: opts.now,
      error: typeof opts.error === "function" ? opts.error(app) : opts.error,
      pending: opts.pendingOf ? opts.pendingOf(app) : null });
  }

  // ---- 分組、搜尋（軟體越來越多時用） ----
  function matches(app, q) {
    q = String(q || "").trim().toLowerCase();
    if (!q) return true;
    return [app.name, app.id, app.plain, app.tagline, app.description].join(" ").toLowerCase().indexOf(q) >= 0;
  }

  function groupsOf(cfg) {
    var defs = ((cfg.hub && cfg.hub.groups) || []).slice(), ids = {}, out = [];
    defs.forEach(function (g) { ids[g.id] = true; out.push({ id: g.id, label: g.name || g.label || g.id, apps: [] }); });
    var other = { id: "", label: "其他", apps: [] };
    cfg.apps.forEach(function (a) {
      var g = ids[a.group] ? out.filter(function (x) { return x.id === a.group; })[0] : other;
      g.apps.push(a);
    });
    if (other.apps.length) out.push(other);
    return out.filter(function (g) { return g.apps.length; });
  }

  function renderAll(cfg, infoOf, opts) {
    opts = opts || {};
    var h = [], shown = 0;
    groupsOf(cfg).forEach(function (g) {
      if (opts.group && opts.group !== g.id) return;
      var apps = g.apps.filter(function (a) { return matches(a, opts.query); });
      if (!apps.length) return;
      shown += apps.length;
      h.push('<section class="group"><h2 class="group-title">' + esc(g.label) + '<span class="count">' + apps.length +
        "</span></h2><div class=\"grid\">");
      apps.forEach(function (a) {
        h.push(renderCard(a, infoOf(a), { error: opts.error && opts.error(a), pending: opts.pendingOf && opts.pendingOf(a) }));
      });
      h.push("</div></section>");
    });
    if (!shown) h.push('<p class="empty">沒有符合的軟體</p>');
    return h.join("");
  }

  function list(items) {
    return "<ul>" + (items || []).map(function (n) { return "<li>" + esc(n) + "</li>"; }).join("") + "</ul>";
  }

  function statusText(meta) {
    // meta: {offline: bool, oldest: ms, failed: [名字]}
    var parts = [];
    if (meta.offline) parts.push("沒有網路：顯示上次存下來的資料" + (meta.oldest ? "（" + fmtTime(meta.oldest) + "）" : ""));
    else if (meta.oldest) parts.push(fmtTime(meta.oldest) + " 讀取的版本資料");
    if (meta.failed && meta.failed.length) parts.push("讀不到：" + meta.failed.join("、"));
    return parts.join("　");
  }

  function fmtTime(ms) {
    var d = new Date(ms);
    function p(n) { return (n < 10 ? "0" : "") + n; }
    return (d.getMonth() + 1) + "/" + d.getDate() + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }

  // ---- 瀏覽器裡才會跑的部分 ----
  function loadCache() {
    try { return JSON.parse(root.localStorage.getItem(CACHE_KEY) || "{}") || {}; } catch (e) { return {}; }
  }

  function saveCache(c) {
    try { root.localStorage.setItem(CACHE_KEY, JSON.stringify(c)); } catch (e) { /* 存不了就算了 */ }
  }

  function getJson(url) {
    return root.fetch(url, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  function getText(url) {
    return root.fetch(url, { cache: "no-cache" }).then(function (r) {
      if (r.status === 404) return null;              // 沒有 pending 分支：沒有待收的
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.text();
    });
  }

  // 待收的版本：讀 pending 上的版本檔；比已發佈的新才去問雲端測試（GitHub API 一小時 60 次，能省就省）
  function loadPending(app, info) {
    var src = pendingSource(app);
    if (!src) return Promise.resolve(null);
    return getText(src.url).then(function (text) {
      var v = pendingVersion(app, text);
      if (!v || (info && info.version && !newer(v, info.version))) return null;
      return getJson(src.runs).then(summarizeRuns, function () { return { state: "none", text: "" }; })
        .then(function (ci) { return { version: v, ci: ci }; });
    }).catch(function () { return null; });
  }

  // ---- 「接上 Yeep Hub」說明頁（v0.8.0；connect.html）----
  // 跟 Python 的 localapps.example() 一樣：apps.json 的一個軟體 → yeep.json 的樣子
  function yeepJsonExample(app) {
    var out = { yeep: 1, id: app.id, name: app.name };
    ["tagline", "plain", "color", "group", "repo"].forEach(function (k) { if (app[k]) out[k] = app[k]; });
    out.launch = ((app.install || {}).launch || []).slice();
    var probes = (app.install || {}).version_probe || [];
    if (probes.length) {
      var v = {};
      ["file", "json", "regex"].forEach(function (k) { if (probes[0][k] != null) v[k] = probes[0][k]; });
      out.version = v;
    }
    return out;
  }

  var UPDATE_EXAMPLE = { yeep: 1, id: "sample-tool", name: "樣品工具", launch: ["run.bat"], repo: "Owner/Repo",
    version: { file: "release.json", json: "version" },
    release: { windows: "Tool-windows.zip", mac: "Tool-macos.zip" }, keep: ["settings.json", "data"] };
  var STATUS_EXAMPLE = { updated: "2026-12-14T09:30:00",
    items: [{ label: "本月支出", value: "NT$12,340" }, { label: "預算剩", value: "32%", tone: "warn" }],
    line: "最近一次分析：P038_RT.db（1D）", context: { sample: "P038" } };
  var PLUGIN_EXAMPLE = { yeep_plugin: 1, name: "實驗室連結", "for": ["magictool"],
    actions: [{ label: "儀器預約", url: "https://example.com/booking" },
              { label: "量測資料夾（{sample}）", open: "D:\\Data\\{sample}" }] };

  function code(obj) {
    return '<pre class="code"><code>' + esc(JSON.stringify(obj, null, 2)) + "</code></pre>";
  }

  function renderConnect(cfg) {
    var apps = (cfg.apps || []).map(function (a) {
      return "<details><summary>" + esc(a.name) + "</summary><p class=\"note\">放在 " + esc(a.repo) +
        " 的最上層，檔名 yeep.json：</p>" + code(yeepJsonExample(a)) + "</details>";
    }).join("");
    return [
      "<section class=\"card\"><h2>三種接法（都不用改 Yeep Hub）</h2>",
      "<ul><li><b>yeep.json</b>：放在軟體資料夾最上層，Yeep Hub 就認得它（自己寫的程式也可以加一張卡片）。</li>",
      "<li><b>即時數據</b>：軟體把幾個數字寫進 <code>%LOCALAPPDATA%\\Yeep\\status\\&lt;id&gt;.json</code>，卡片上就看得到（離線也可以）。</li>",
      "<li><b>外掛</b>：一個 JSON 幫卡片加按鈕（網址、資料夾、文件）。</li></ul>",
      "<p class=\"note\">這三種都只能「宣告」：按鈕只能打開 https 網址、資料夾、文件，不能執行程式、不能刪檔。</p></section>",
      "<section class=\"card\"><h2>yeep.json</h2><p class=\"note\">一定要有 yeep、id、name、launch；路徑都相對於那個資料夾。" +
        "加進 Yeep Hub：「⋯」→「加入既有資料夾」，或放在已經裝好的軟體旁邊（打開時會自動找到）。</p>",
      code({ yeep: 1, id: "sample-tool", name: "樣品工具", tagline: "一句話說明", icon: "icon.png", launch: ["run.bat"],
             version: { file: "release.json", json: "version" },
             actions: [{ label: "使用說明", open: "docs/說明.pdf" }] }),
      "</section>",
      "<section class=\"card\"><h2>讓 Yeep Hub 幫它更新（可省略）</h2><p class=\"note\">yeep.json 再多寫這幾樣，" +
        "使用者就可以在卡片上按「允許從 GitHub 更新…」：</p>",
      code(UPDATE_EXAMPLE),
      "<ul><li><b>repo、version</b>：一定要有。Release 的 tag 就是版本號（<code>v1.2.0</code>），要和 zip 裡 version 指的那個檔一樣。</li>",
      "<li><b>release</b>：每個系統在 GitHub Release 裡的 zip 檔名。只看最新的正式 Release（草稿、pre-release 不算）。</li>",
      "<li><b>keep</b>：更新時不動的檔案、資料夾（使用者的設定和資料）。<b>沒寫進來的，只要 zip 裡有同名的檔就會被蓋掉。</b></li></ul>",
      "<p class=\"note\">下載後會比對 GitHub 給的 SHA-256，不一樣就不裝；上一版留著可以還原；不會自動更新，一定是使用者按「更新」。" +
        "有 .git 的資料夾（開發資料夾）不更新。Mac 的 .app 裡的 yeep.json 還不支援。</p></section>",
      "<section class=\"card\"><h2>即時數據</h2><p class=\"note\">最多 6 個 items；tone 可以是 good、warn、bad、info；" +
        "context 給外掛按鈕的 {sample} 用。7 天沒更新的會標「舊資料」。</p>", code(STATUS_EXAMPLE), "</section>",
      "<section class=\"card\"><h2>外掛</h2><p class=\"note\">放在 Yeep Hub 資料夾的 plugins\\。open 要寫完整路徑；" +
        "{sample} 會換成那個軟體現在選的樣品（沒有就問你一次、記住）。</p>", code(PLUGIN_EXAMPLE), "</section>",
      "<section class=\"card\"><h2>每個軟體的 yeep.json</h2>", apps, "</section>"
    ].join("");
  }

  function startConnect() {
    var doc = root.document;
    var box = doc.getElementById("connect");
    return getJson("apps.json").then(function (cfg) {
      box.innerHTML = renderConnect(cfg);
    }).catch(function (e) {
      box.innerHTML = "<p class=\"note\">讀不到軟體清單（" + esc(e.message) + "）。有網路後重新整理。</p>";
    });
  }

  function start(force) {
    var doc = root.document;
    var appsBox = doc.getElementById("apps"), status = doc.getElementById("status");
    var reload = doc.getElementById("reload");
    if (reload && !reload._bound) {
      reload._bound = true;
      reload.addEventListener("click", function () { start(true); });
    }
    status.textContent = "讀取中…";
    var state = root._yeepState || (root._yeepState = { query: "", group: "" });
    return Promise.all([getJson("apps.json"), getJson("shots/sizes.json").catch(function () { return {}; })]).then(function (got) {
      var cfg = got[0], sizes = got[1] || {};
      cfg.apps.forEach(function (a) { if (Array.isArray(sizes[a.id])) a.screenshot_hd = sizes[a.id]; });
      doc.getElementById("hub-name").textContent = cfg.hub.name;
      doc.getElementById("tagline").textContent = cfg.hub.tagline || "";
      doc.title = cfg.hub.name;
      var cache = loadCache(), now = Date.now(), meta = { offline: false, oldest: 0, failed: [] };
      var apps = cfg.apps, loading = true;
      function errorText(a) {
        if (loading) return "讀取中…";
        return a.id === "yeephub" ? "還沒發佈第一版" : "讀不到版本資料（GitHub 暫時連不上）";
      }
      function draw() {
        var one = appFromHash(root.location && root.location.hash);
        var infoOf = function (a) { return cache[a.id] && cache[a.id].info; };
        var pendingOf = function (a) { return cache[a.id] && cache[a.id].pending; };
        var chips = doc.getElementById("chips");
        if (one) {                                   // 一個軟體的頁面
          appsBox.innerHTML = renderPage(cfg, one, infoOf, { error: errorText, pendingOf: pendingOf });
          if (chips) chips.innerHTML = "";
          var it = cfg.apps.filter(function (a) { return a.id === one; })[0];
          doc.title = (it ? it.name + "・" : "") + cfg.hub.name;
          var sh = appsBox.querySelector ? appsBox.querySelector("[data-share-url]") : null;
          if (sh && root.navigator && root.navigator.share) sh.hidden = false;      // 手機才有分享選單
          return;
        }
        doc.title = cfg.hub.name;
        appsBox.innerHTML = (state.query || state.group ? "" : renderStart(cfg, { phone: isPhone(root.navigator) }) + renderWants(cfg)) + renderAll(cfg, infoOf,
          { query: state.query, group: state.group, error: errorText, pendingOf: pendingOf });
        if (chips) {
          var gs = [{ id: "", label: "全部", apps: apps }].concat(groupsOf(cfg));
          chips.innerHTML = gs.map(function (g) {
            return '<button type="button" class="chip" data-group="' + esc(g.id) + '" aria-pressed="' +
              (state.group === g.id) + '">' + esc(g.label) + " " + g.apps.length + "</button>";
          }).join("");
        }
      }
      var search = doc.getElementById("search"), chipBox = doc.getElementById("chips");
      if (search && !search._bound) {
        search._bound = true;
        search.addEventListener("input", function () { state.query = search.value; draw(); });
      }
      if (chipBox && !chipBox._bound) {
        chipBox._bound = true;
        chipBox.addEventListener("click", function (e) {
          var b = e.target.closest ? e.target.closest("button[data-group]") : null;
          if (b) { state.group = b.getAttribute("data-group"); draw(); }
        });
      }
      if (!appsBox._shareBound) {                 // 複製網址、手機的分享選單（v0.35.0）
        appsBox._shareBound = true;
        appsBox.addEventListener("click", function (e) {
          var t = e.target, nav = root.navigator || {}, url = String(root.location.href);
          if (!t || !t.hasAttribute) return;
          if (t.hasAttribute("data-copy-url")) {
            var ok = function () { t.textContent = "已複製 ✓"; };
            if (nav.clipboard && nav.clipboard.writeText) nav.clipboard.writeText(url).then(ok, function () { root.prompt && root.prompt("複製這個網址：", url); });
            else if (root.prompt) root.prompt("複製這個網址：", url);
          } else if (t.hasAttribute("data-share-url") && nav.share) {
            nav.share({ title: doc.title, url: url }).catch(function () {});
          }
        });
      }
      root._yeepDraw = draw;
      if (root.addEventListener && !root._yeepHashBound) {
        root._yeepHashBound = true;
        root.addEventListener("hashchange", function () {
          if (root._yeepDraw) root._yeepDraw();
          if (root.scrollTo) root.scrollTo(0, 0);
        });
      }
      draw();
      return Promise.all(apps.map(function (a) {
        var src = sources(a), c = cache[a.id];
        if (!src) return null;
        if (!force && c && now - c.at < FRESH_MS) {
          meta.oldest = meta.oldest ? Math.min(meta.oldest, c.at) : c.at;
          return null;
        }
        return getJson(src.url).then(function (data) {
          var info = src.fn(a, data);
          cache[a.id] = { at: Date.now(), info: info };
          meta.oldest = meta.oldest ? Math.min(meta.oldest, Date.now()) : Date.now();
          return loadPending(a, info).then(function (p) { if (p) cache[a.id].pending = p; });
        }).catch(function (e) {
          if (root.navigator && root.navigator.onLine === false) meta.offline = true;
          if (c) meta.oldest = meta.oldest ? Math.min(meta.oldest, c.at) : c.at;
          else meta.failed.push(a.name);
        });
      })).then(function () {
        saveCache(cache);
        loading = false;
        draw();
        status.textContent = statusText(meta);
      });
    }).catch(function (e) {
      status.textContent = "讀不到軟體清單（" + e.message + "）。有網路後按下面的「重新讀取」。";
    });
  }

  var api = { esc: esc, safeUrl: safeUrl, assetUrl: assetUrl, groupsOf: groupsOf, renderAll: renderAll, matches: matches, newer: newer, parseVersion: parseVersion, cleanNotes: cleanNotes,
              normalizeReleaseJson: normalizeReleaseJson, normalizeReleases: normalizeReleases,
              normalizeTallomi: normalizeTallomi, sources: sources, renderCard: renderCard, statusText: statusText,
              fmtBytes: fmtBytes, start: start, yeepJsonExample: yeepJsonExample, renderConnect: renderConnect,
              startConnect: startConnect, UPDATE_EXAMPLE: UPDATE_EXAMPLE, shotSrcset: shotSrcset, pendingSource: pendingSource,
              pendingVersion: pendingVersion, summarizeRuns: summarizeRuns, pendingLine: pendingLine, isFresh: isFresh, isNewApp: isNewApp, appFromHash: appFromHash, renderPage: renderPage, howToInstall: howToInstall, renderWants: renderWants, renderStart: renderStart, isPhone: isPhone, renderFit: renderFit };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.YeepSite = api;
})(typeof window !== "undefined" ? window : this);
