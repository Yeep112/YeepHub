// Yeep Hub 網站：讀 apps.json，首頁一牆封面（一個軟體一張，和桌面版同一組圖），點進去是完整介紹（目前版本、下載、版本紀錄）。
// 沒有帳號、不收集資料。版本資料存在 localStorage（30 分鐘內不重抓；沒網路時顯示上次讀到的）。
// 純函式（normalize*、render*、newer…）在 Node 裡測試：tests/site.test.js。
(function (root) {
  "use strict";

  var CACHE_KEY = "yeephub-site-cache-v1";
  var CACHE_MS = 30 * 60 * 1000;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // 一句話換行時不把「影片」「手機」拆成兩行：CSS 用 keep-all（只在標點換行），詞的後面再放一個可以換行的地方
  var WORDS = /(影片|照片|手機|電腦|軟體|數據|資料|檔案|結果|樣品|實驗|數值|筆記本|帳本|日記|程式|同一頁|自己)(?=[\u4e00-\u9fff])/g;
  function phrase(s) { return esc(s).replace(WORDS, "$1<wbr>"); }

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

  // ---- 封面（v0.67.0 桌面版、v0.68.0 網站）：圖是 docs/covers/<id>.svg，兩邊同一份；放名字那一條的顏色在 covers/index.json ----
  function hex(c) { return /^#[0-9a-fA-F]{6}$/.test(String(c || "")) ? String(c) : ""; }

  // 晚上 6 點到早上 6 點：封面上的太陽換成月亮（和桌面版 covers.is_night 一樣）；沒給時間＝白天
  function isNight(now) {
    var h = now ? new Date(now).getHours() : 12;
    return h < 6 || h >= 18;
  }

  function coverOf(app, covers, now) {
    var id = /^[a-z0-9-]{2,40}$/.test(String(app.id || "")) ? app.id : "", c = (id && (covers || {})[id]) || null;
    var bar = c && c.night && isNight(now) ? c.night : c;
    return { src: c ? "covers/" + id + ".svg" : "", strip: hex(bar && bar.strip) || hex(app.color) || "#404a63", ink: hex(bar && bar.ink) || "#ffffff",
             live: !!(c && c.live) };
  }

  function coverStyle(app, c) { return "--strip:" + c.strip + ";--ink:" + c.ink + (hex(app.color) ? ";--app:" + app.color : ""); }

  function coverArt(app, c) {                     // 還沒有封面的：自己的圖示放在顏色中間
    var icon = c.src ? "" : assetUrl(app.icon);
    return '<span class="art' + (icon ? " plain" : "") + '">' + (c.src ? '<img src="' + esc(c.src) + '" alt="" decoding="async"' + (c.live ? " data-live" : "") +
      ' onerror="this.remove()">' : icon ? '<img src="' + esc(icon) + '" alt="" onerror="this.remove()">' : "") + "</span>";
  }

  // 封面上會變的：今天幾號（Daybook；檔案裡寫的是固定的數字）、晚上的顏色（data-night）
  function liveSvg(text, day, night) {
    var s = String(text).replace(/(<text\b[^>]*data-live="day"[^>]*>)[^<]*(<\/text>)/g, "$1" + Number(day) + "$2");
    return night ? s.replace(/fill="[^"]*" data-night="([^"]*)"/g, 'fill="$1"') : s;
  }

  // 每張封面佔幾欄：大的那一塊旁邊先放，剩下的一排一排，最後一排也剛好排滿（沒有洞）。side：大的旁邊還有幾欄（高兩排）；0＝大的自己一整排
  function spans(n, cols, side) {
    function row(k, w) {
      var out = [];
      for (var i = 0; i < k; i++) out.push(Math.floor(w / k) + (i < w % k ? 1 : 0));
      return out;
    }
    var out = [], first = Math.min(n, side * 2);
    if (side && first) {
      var up = Math.ceil(first / 2);
      out = first >= side * 2 ? row(side, side).concat(row(side, side)) : row(up, side).concat(first - up ? row(first - up, side) : []);
    }
    var rest = n - first;
    while (rest > 0) {
      var k = Math.min(cols, rest);
      if (rest === cols + 1 && cols > 2) k = Math.ceil(rest / 2);        // 不要最後一排只剩孤零零一張
      out = out.concat(row(k, cols));
      rest -= k;
    }
    return out;
  }

  function badgeOf(app, info, now) {
    if (isNewApp(app, now)) return "新加入";
    return isFresh(info, now) ? "剛更新" : "";
  }

  function renderCover(app, info, opts) {
    var c = coverOf(app, opts.covers, opts.now), badge = badgeOf(app, info, opts.now), w = opts.span || [1, 1, 1];
    return '<a class="tile cover" id="app-' + esc(app.id) + '" href="#app/' + esc(app.id) + '" style="' + coverStyle(app, c) + ";--c4:" + w[0] + ";--c3:" + w[1] + ";--c2:" + w[2] + '">' +
      coverArt(app, c) + (badge ? '<span class="flag">' + badge + "</span>" : "") +
      '<span class="name"><b>' + esc(app.name) + "</b>" + (app.unofficial ? "<i>非官方</i>" : "") + "<small>" + phrase(app.plain || app.tagline || "") + "</small></span></a>";
  }

  // ---- 讀版本資料時先佔好位置（skeleton，v0.94.0）：讀完只換字，下面的東西不會往下跳 ----
  function bones(list) { return list.map(function (w) { return '<i class="bone" style="width:' + w + '"></i>'; }).join(""); }

  function newsBones() {
    return '<section class="news loading" aria-busy="true"><h2>' + bones(["9em"]) + '<span class="visually-hidden">正在讀這一版改了什麼</span></h2><p class="note">' + bones(["7em"]) +
      '</p><ul class="said" aria-hidden="true">' + [["70%", "92%"], ["55%", "80%"], ["62%", "88%"]].map(function (w) { return "<li>" + bones(w) + "</li>"; }).join("") + "</ul></section>";
  }

  // 一個軟體的完整介紹：上面是封面橫幅（名字、下載），下面左邊看它長什麼樣子、這版改了什麼，右邊適不適合、怎麼裝
  function renderCard(app, info, opts) {
    opts = opts || {};
    var c = coverOf(app, opts.covers, opts.now), h = [], buttons = [], side = [];
    (app.entries || []).forEach(function (e) {
      var url = e.download === "main_zip" ? zipDownload(app).url : safeUrl(e.url);
      if (url) buttons.push({ label: e.label, url: url, note: e.note });
    });
    if (!(app.entries || []).length && info) buttons = buttons.concat(info.downloads || []);
    if (!(app.entries || []).length && !info && app.published.kind === "tallomi_manifest")
      buttons.push({ label: "前往 Tallomi 網站", url: app.published.website });
    h.push('<article class="page" id="app-' + esc(app.id) + '" style="' + coverStyle(app, c) + '"><div class="banner">' + coverArt(app, c));
    h.push('<div class="bar"><div class="who"><h1>' + esc(app.name) + (app.unofficial ? '<span class="badge">非官方</span>' : "") +
      (isNewApp(app, opts.now) ? '<span class="badge">新加入</span>' : "") + "</h1><p>" + phrase(app.plain || app.tagline || "") + "</p></div>");
    var wait = !info && !!opts.loading;
    if (!buttons.length && !info && app.published.kind === "main_release_json") buttons.push(zipDownload(app));       // 網址本來就知道，不用等版本資料
    if (!buttons.length && wait) h.push('<div class="buttons" aria-hidden="true"><i class="btn bone">Windows 版（0.0 MB）</i><i class="btn bone">Mac 版（0.0 MB）</i></div>');
    if (buttons.length) {
      h.push('<div class="buttons">');
      buttons.forEach(function (b, i) {
        var url = safeUrl(b.url);
        h.push('<a class="btn' + (i ? " secondary" : "") + '" href="' + esc(url) + '" rel="noopener"' +
          (url ? "" : ' aria-disabled="true"') + ">" + esc(b.label) + (b.size ? "（" + esc(fmtBytes(b.size)) + "）" : "") + "</a>");
      });
      h.push("</div>");
    }
    h.push('</div></div><div class="cols"><div>');
    var shot = assetUrl(app.screenshot);
    if (shot) h.push('<img class="shot" src="' + esc(shot) + '"' + shotSrcset(shot, app.screenshot_hd) + ' alt="' +
      esc(app.name) + ' 的畫面" onerror="this.remove()">');
    if (app.description) h.push('<p class="lead">' + esc(app.description) + "</p>");
    if (info) {
      h.push('<section class="news"><h2>v' + esc(info.version) + " 改了什麼" + (isFresh(info, opts.now) ? ' <span class="badge fresh" title="最近 24 小時發佈的">剛更新</span>' : "") + "</h2>");
      if (info.date) h.push('<p class="note">' + esc(info.date) + " 發佈</p>");
      h.push(info.notes.length ? said(info.notes) : '<p class="note">這一版沒有寫說明</p>');
      if (info.history.length) h.push("<details><summary>更早的 " + info.history.length + " 版</summary>" + info.history.map(function (x) {
        return "<h3>v" + esc(x[0]) + (x[1] ? "（" + esc(x[1]) + "）" : "") + "</h3>" + said(x[2]);
      }).join("") + "</details>");
      var pl = pendingLine(opts.pending, info);
      if (pl) h.push('<p class="pending ' + esc((opts.pending.ci || {}).state || "none") + '">' + esc(pl) + "</p>");
      h.push("</section>");
    } else if (wait) h.push(newsBones());
    else {
      h.push('<p class="note">' + esc(opts.error || "還沒讀到版本資料") + "</p>");
    }
    h.push("</div><aside>");
    if (app.disclaimer) side.push('<p class="warn">' + esc(app.disclaimer) + "</p>");
    side.push(renderFit(app), howToInstall(app));
    var notes = buttons.filter(function (b) { return b.note; });
    if (app.published.kind === "tallomi_manifest") notes = [];                       // 「怎麼裝」已經說了
    if (notes.length === 1 && buttons.length === 1) side.push("<section><h3>下載之後</h3><p>" + esc(notes[0].note) + "</p></section>");
    else if (notes.length) side.push('<section><h3>下載的差別</h3><dl>' + notes.map(function (b) { return "<dt>" + esc(b.label) + "</dt><dd>" + esc(b.note) + "</dd>"; }).join("") + "</dl></section>");
    h.push(side.join("") + "</aside></div></article>");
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

  /** 首頁最大的那一塊：這是什麼、一顆下載（v0.52.0；v0.68.0 起和封面排在一起）。手機上不能裝 Yeep Hub：改說哪幾個軟體手機直接能用。 */
  function renderStart(cfg, opts) {
    var hub = (cfg.apps || []).filter(function (a) { return a.role === "hub"; })[0], st = (cfg.hub || {}).start;
    if (!hub || !st || !st.title) return "";
    var phone = !!(opts || {}).phone, url = safeUrl(((hub.entries || [])[0] || {}).url), h = ['<section class="tile intro"><div><h2>' + esc(st.title) + "</h2>"], by = {};
    cfg.apps.forEach(function (a) { by[a.id] = a; });
    h.push("<p>" + esc((phone ? st.phone : st.text) || "") + "</p></div>");
    var b = [];
    if (phone) (st.phone_apps || []).forEach(function (id, i) {
      if (by[id]) b.push('<a class="btn' + (i ? " secondary" : "") + '" href="#app/' + esc(id) + '">' + esc(by[id].name) + "</a>");
    });
    else if (url) b.push('<a class="btn" href="' + esc(url) + '" rel="noopener">下載 ' + esc(hub.name) + "</a>",
      '<a class="btn secondary" href="#app/' + esc(hub.id) + '">Mac、其他裝法</a>');
    if (b.length) h.push('<div class="buttons">' + b.join("") + "</div>");
    h.push("</section>");
    return h.join("");
  }

  /** 封面下面：三步就能開始，旁邊是裝好之後的樣子（電腦才有）。 */
  function renderHow(cfg, opts) {
    var hub = (cfg.apps || []).filter(function (a) { return a.role === "hub"; })[0], st = (cfg.hub || {}).start || {};
    if (!hub || !(st.steps || []).length || (opts || {}).phone) return "";
    var shot = assetUrl(hub.screenshot);
    return '<section class="how"><div><h2>三步就能開始</h2><ol class="steps">' + st.steps.map(function (s) { return "<li><span>" + esc(s) + "</span></li>"; }).join("") + "</ol></div>" +
      (shot ? '<a href="#app/' + esc(hub.id) + '"><img class="shot" src="' + esc(shot) + '"' + shotSrcset(shot, hub.screenshot_hd) + ' alt="' + esc(hub.name) +
        ' 的畫面" loading="lazy" onerror="this.remove()"></a>' : "") + "</section>";
  }

  function isPhone(nav) {
    return /iPhone|iPod|Android.*Mobile/.test(String((nav || {}).userAgent || ""));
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

  var view = {};                 // 這次畫什麼：搜尋的字、分類、封面索引、是不是手機（start 每次畫之前填好）

  /** 整個 #apps 的內容：id 是空的＝首頁，不然是那個軟體的頁面。 */
  function renderPage(cfg, id, infoOf, opts) {
    opts = Object.assign({}, view, opts);
    if (!id) return renderAll(cfg, infoOf, opts);
    var app = (cfg.apps || []).filter(function (a) { return a.id === id; })[0];
    var back = '<p class="back"><a href="#">← 全部軟體</a>　<button type="button" class="link" data-copy-url>複製這頁的網址</button>' +
      '　<button type="button" class="link" data-share-url hidden>分享…</button></p>';
    if (!app) return back + '<p class="note">找不到這個軟體（網址可能打錯了）。</p>';
    return back + renderCard(app, infoOf(app), { now: opts.now, covers: opts.covers, loading: opts.loading,
      error: typeof opts.error === "function" ? opts.error(app) : opts.error,
      pending: opts.pendingOf ? opts.pendingOf(app) : null }) + renderMore(cfg, app, infoOf, opts);
  }

  /** 看完一個軟體，下面接著三張封面（v0.72.0）：同一類的先，不夠再照順序往後補。手機只放兩張。 */
  function renderMore(cfg, app, infoOf, opts) {
    var all = (cfg.apps || []).filter(function (a) { return a.role !== "hub"; }), at = all.indexOf(app);
    var next = all.slice(at + 1).concat(all.slice(0, Math.max(0, at))).filter(function (a) { return a.id !== app.id; });
    var same = next.filter(function (a) { return app.group && a.group === app.group; });
    var three = same.concat(next.filter(function (a) { return same.indexOf(a) < 0; })).slice(0, 3);
    if (!three.length) return "";
    return '<section class="more"><h2>也看看</h2><div class="wall picked">' + three.map(function (a) {
      return renderCover(a, infoOf(a), { covers: opts.covers, now: opts.now });
    }).join("") + "</div></section>";
  }

  // ---- 分組、搜尋（軟體越來越多時用） ----
  function matches(app, q, cfg) {                 // 也找「想做的事」（apps.json 的 hub.wants）：不認得名字的人打「記帳」「蝕刻」也找得到
    q = String(q || "").trim().toLowerCase();
    if (!q) return true;
    var wants = (((cfg || {}).hub || {}).wants || []).filter(function (w) { return w && w.app === app.id; }).map(function (w) { return w.text; });
    return [app.name, app.id, app.plain, app.tagline, app.description].concat(wants).join(" ").toLowerCase().indexOf(q) >= 0;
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

  /** 首頁：最大的那一塊（這是什麼、下載）＋每個軟體一張封面。搜尋、選分類時：每張一樣大，不放介紹。 */
  function renderAll(cfg, infoOf, opts) {
    opts = opts || {};
    var known = {}, picked = !!(String(opts.query || "").trim() || opts.group);
    groupsOf(cfg).forEach(function (g) { g.apps.forEach(function (a) { known[a.id] = g.id; }); });
    var first = opts.phone ? ((cfg.hub || {}).start || {}).phone_apps || [] : [];
    var apps = (cfg.apps || []).filter(function (a) {
      return a.role !== "hub" && (!opts.group || known[a.id] === opts.group) && matches(a, opts.query, cfg);
    });
    apps = apps.filter(function (a) { return first.indexOf(a.id) >= 0; }).concat(apps.filter(function (a) { return first.indexOf(a.id) < 0; }));   // 手機上：手機能用的先
    if (!apps.length) return '<p class="empty">找不到。換個字試試，例如想做的事：「記帳」「量測」「照片」</p>';
    var s4 = spans(apps.length, 4, 2), s3 = spans(apps.length, 3, 1), s2 = spans(apps.length, 2, 0);
    return '<div class="wall' + (picked ? " picked" : "") + '">' + (picked ? "" : renderStart(cfg, opts)) + apps.map(function (a, i) {
      return renderCover(a, infoOf(a), { covers: opts.covers, now: opts.now, span: [s4[i], s3[i], s2[i]] });
    }).join("") + "</div>" + (picked ? "" : renderLately(cfg, infoOf, opts) + renderHow(cfg, opts));
  }

  // ---- 更新說明（v0.79.0）：開頭那句用粗的、細節在下面。和桌面版 sources.lead 同一套規則（tests/lead_cases.json 兩邊都測） ----
  var NOT_A_LEAD = ["修正", "修好", "新功能", "新的", "新增", "改進", "改善", "改變", "優化", "內部", "其他", "另外", "電腦", "手機", "網站", "注意"];
  function kindOnly(head) { return NOT_A_LEAD.indexOf(head.replace(/（[^）]*）/g, "").trim()) >= 0; }     // 「改善（依你的想法）：…」：重點在冒號後面

  function marks(s) {
    var out = [], stack = [];
    for (var i = 0; i < s.length; i++) {
      var ch = s.charAt(i);
      if ("「（(".indexOf(ch) >= 0) stack.push(i);
      else if ("」）)".indexOf(ch) >= 0 && stack.length) {
        var at = stack.pop();
        if (!stack.length && s.charAt(at) === "（" && (i + 1 === s.length || "，。；：".indexOf(s.charAt(i + 1)) >= 0)) out.push([at, "（", i + 1]);
      } else if (!stack.length && "，：。；".indexOf(ch) >= 0) out.push([i, ch, i + 1]);
    }
    return out.sort(function (a, b) { return a[0] - b[0]; });
  }

  function half(c) { return /(時|時候|後|的話)$/.test(c) || /^(如果|因為|雖然)/.test(c); }

  function lead(text, most) {
    var s = String(text == null ? "" : text).trim(), m = marks(s), end = s.length, i;
    most = most || 44;
    for (i = 0; i < m.length; i++) if (m[i][1] === "。" || m[i][1] === "；") { end = m[i][0]; break; }
    for (i = 0; i < m.length && m[i][0] <= end; i++) {
      var at = m[i][0], ch = m[i][1], e = m[i][2];
      if (ch === "：" && at >= 3 && at <= most && !kindOnly(s.slice(0, at))) return [s.slice(0, at), s.slice(e).trim()];
      if (ch === "（" && at >= 8 && at <= most) return [s.slice(0, at), (e === s.length ? s.slice(at + 1, -1) : s.slice(at)).trim()];
    }
    if (end > most) {
      var commas = m.filter(function (x) { return x[1] === "，" && x[0] < end; }).map(function (x) { return x[0]; });
      var good = commas.filter(function (p, k) { return p >= 8 && !half(s.slice(k ? commas[k - 1] + 1 : 0, p)); });
      var near = good.filter(function (p) { return p <= most; });
      if (!near.length) near = good.slice(0, 1);
      if (near.length) { var cut = near[near.length - 1]; return [s.slice(0, cut), s.slice(cut + 1).trim()]; }
    }
    return [s.slice(0, end), s.slice(end + 1).trim()];
  }

  /** 縮成一小段（和桌面版 sources.brief 同一套）：只留第一句、拿掉括號裡的補充；冒號前面自己就說完了的只留前面，不停在半句話。 */
  function brief(text, most) {
    var s = String(text == null ? "" : text).trim(), m = marks(s), i;
    most = most || 30;
    for (i = 0; i < m.length; i++) if (m[i][1] === "。" || m[i][1] === "；") { s = s.slice(0, m[i][0]); break; }
    m = marks(s);
    for (i = m.length - 1; i >= 0; i--) if (m[i][1] === "（" && m[i][0] >= 2) s = s.slice(0, m[i][0]) + s.slice(m[i][2]);
    m = marks(s).filter(function (x) { return x[1] === "："; });
    if (!m.length || m[0][0] >= s.length - 1) return s.length <= most ? s : join(s, most);
    var head = s.slice(0, m[0][0]), tail = s.slice(m[0][0] + 1).trim();
    if (head.length > 5 && NOT_A_LEAD.indexOf(head) < 0) return head.length <= most ? head : join(head, most);
    return head + "：" + (tail.length + head.length < most ? tail : join(tail, Math.max(8, most - head.length - 1)));
  }

  function join(text, room) {
    var out = "", was = 0, at = marks(text).filter(function (x) { return x[1] === "，"; }).map(function (x) { return x[0]; }).concat([text.length]);
    for (var i = 0; i < at.length && at[i] <= room; i++) {
      if (!half(text.slice(was, at[i]).replace(/^，+|，+$/g, "")) || at[i] === text.length) out = text.slice(0, at[i]);
      was = at[i];
    }
    if (out) return out;
    var cut = text.slice(0, room).lastIndexOf("、");
    return text.slice(0, cut >= Math.max(8, was + 2) ? cut : room) + "…";
  }

  /** 最近多了什麼（v0.82.0）：三十天內更新過的，新的在前三個，各寫一句；點了看那一頁。不到兩個就不放。 */
  function renderLately(cfg, infoOf, opts) {
    var now = opts.now || Date.now();
    var rows = (cfg.apps || []).filter(function (a) { return a.role !== "hub"; }).map(function (a) { return { app: a, info: infoOf(a) }; }).filter(function (r) {
      var at = r.info && (r.info.notes || []).length ? Date.parse(r.info.date) : NaN;
      return at > now - 30 * 86400000 && at < now + 86400000;
    }).sort(function (a, b) { return Date.parse(b.info.date) - Date.parse(a.info.date); }).slice(0, 3);
    if (rows.length < 2 && opts.loading) return '<section class="lately loading" aria-busy="true"><h2>最近多了什麼</h2><div aria-hidden="true">' +
      new Array(4).join('<a><span class="art bone"></span><span>' + bones(["8em"]) + "</span><p>" + bones(["88%"]) + "</p></a>") + "</div></section>";
    if (rows.length < 2) return "";
    return '<section class="lately"><h2>最近多了什麼</h2><div>' + rows.map(function (r) {
      var c = coverOf(r.app, opts.covers, now);
      return '<a href="#app/' + esc(r.app.id) + '" style="' + coverStyle(r.app, c) + '">' + coverArt(r.app, c) + "<span><b>" + esc(r.app.name) + "</b><small>" +
        esc(String(r.info.date).slice(5).replace("-", "/")) + "</small></span><p>" + phrase(brief(r.info.notes[0], 36)) + "</p></a>";
    }).join("") + "</div></section>";
  }

  function said(items) {
    return '<ul class="said">' + (items || []).map(function (n) {
      var p = lead(n);
      return "<li><b>" + esc(p[0]) + "</b>" + (p[1] ? "<span>" + esc(p[1]) + "</span>" : "") + "</li>";
    }).join("") + "</ul>";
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
    items: [{ label: "樣品", value: "18 片" }, { label: "上次備份", value: "3 天前", tone: "warn" }],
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

  // 封面上的今天幾號：讀一次那個小檔、換掉數字
  var liveText = {};
  function liveCovers(box) {
    var imgs = box.querySelectorAll ? box.querySelectorAll("img[data-live]") : [];
    Array.prototype.forEach.call(imgs, function (img) {
      var src = img.getAttribute("src");
      if (!/^covers\/[a-z0-9-]+\.svg$/.test(src)) return;
      (liveText[src] ? Promise.resolve(liveText[src]) : getText(src)).then(function (text) {
        if (!text) return;
        liveText[src] = text;
        img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(liveSvg(text, new Date().getDate(), isNight(Date.now())));
      }).catch(function () { /* 沒網路就留著檔案裡的數字 */ });
    });
  }

  var MANY = 12;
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
    return Promise.all([getJson("apps.json"), getJson("shots/sizes.json").catch(function () { return {}; }),
      getJson("covers/index.json").catch(function () { return {}; })]).then(function (got) {
      var cfg = got[0], sizes = got[1] || {}, covers = got[2] || {}, phone = isPhone(root.navigator);
      cfg.apps.forEach(function (a) { if (Array.isArray(sizes[a.id])) a.screenshot_hd = sizes[a.id]; });
      doc.getElementById("hub-name").textContent = cfg.hub.name;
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
        var some = one ? [] : apps.filter(function (a) { return a.role !== "hub"; });
        var gs = some.length > MANY ? [{ id: "", label: "全部", apps: some }].concat(groupsOf({ hub: cfg.hub, apps: some })) : [];   // 分類：軟體多了才需要（和桌面版一樣）
        view = { query: state.query, group: state.group, covers: covers, phone: phone, now: Date.now(), loading: loading };          // 首頁或一個軟體的頁面都走 renderPage
        appsBox.innerHTML = renderPage(cfg, one, infoOf, { error: errorText, pendingOf: pendingOf });
        liveCovers(appsBox);
        if (chips) {
          chips.innerHTML = gs.map(function (g) {
            return '<button type="button" class="chip" data-group="' + esc(g.id) + '" aria-pressed="' +
              (state.group === g.id) + '">' + esc(g.label) + " " + g.apps.length + "</button>";
          }).join("");
        }
        var it = apps.filter(function (a) { return a.id === one; })[0];
        doc.title = (it ? it.name + "・" : "") + cfg.hub.name;
        var sh = appsBox.querySelector ? appsBox.querySelector("[data-share-url]") : null;
        if (sh && root.navigator && root.navigator.share) sh.hidden = false;      // 手機才有分享選單
      }
      var search = doc.getElementById("search"), chipBox = doc.getElementById("chips");
      if (search && !search._bound) {
        search._bound = true;
        search.addEventListener("input", function () {
          state.query = search.value;
          if (appFromHash(root.location && root.location.hash)) root.location.hash = "";      // 在某個軟體的頁面上打字：回首頁找
          else draw();
        });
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
        if (!force && c && now - c.at < CACHE_MS) {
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

  var api = { esc: esc, phrase: phrase, lead: lead, brief: brief, safeUrl: safeUrl, assetUrl: assetUrl, groupsOf: groupsOf, renderAll: renderAll, matches: matches, newer: newer, parseVersion: parseVersion, cleanNotes: cleanNotes,
              normalizeReleaseJson: normalizeReleaseJson, normalizeReleases: normalizeReleases,
              normalizeTallomi: normalizeTallomi, sources: sources, renderCard: renderCard, statusText: statusText,
              fmtBytes: fmtBytes, start: start, yeepJsonExample: yeepJsonExample, renderConnect: renderConnect,
              startConnect: startConnect, UPDATE_EXAMPLE: UPDATE_EXAMPLE, shotSrcset: shotSrcset, pendingSource: pendingSource,
              pendingVersion: pendingVersion, summarizeRuns: summarizeRuns, pendingLine: pendingLine, isFresh: isFresh, isNewApp: isNewApp, appFromHash: appFromHash, renderPage: renderPage, howToInstall: howToInstall, renderStart: renderStart, renderHow: renderHow, isPhone: isPhone, renderFit: renderFit,
              coverOf: coverOf, isNight: isNight, liveSvg: liveSvg, spans: spans, renderCover: renderCover, CACHE_MS: CACHE_MS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.YeepSite = api;
})(typeof window !== "undefined" ? window : this);
