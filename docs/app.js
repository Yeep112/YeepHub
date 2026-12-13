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

  function fmtBytes(n) {
    if (!n) return "";
    if (n >= 1048576) return (n / 1048576).toFixed(1) + " MB";
    return Math.max(1, Math.round(n / 1024)) + " KB";
  }

  // ---- 畫卡片（回傳 HTML 字串；所有文字都先 esc） ----
  function renderCard(app, info, opts) {
    opts = opts || {};
    var h = [];
    h.push('<article class="card" id="app-' + esc(app.id) + '">');
    var icon = safeUrl(app.icon);
    h.push('<div class="card-head">' + (icon ? '<img class="icon" src="' + esc(icon) + '" alt="" loading="lazy">'
      : '<div class="icon" aria-hidden="true">' + esc(app.name.charAt(0)) + "</div>"));
    h.push("<div><h2>" + esc(app.name) + (app.unofficial ? '<span class="badge">非官方</span>' : "") + "</h2>");
    h.push('<p class="note">' + esc(app.tagline || "") + "</p></div></div>");
    var shot = safeUrl(app.screenshot) || (app.screenshot && /^[\w\-\/]+\.(png|jpg|webp)$/.test(app.screenshot) ? app.screenshot : "");
    if (shot) h.push('<img class="shot" src="' + esc(shot) + '" alt="' + esc(app.name) + ' 的畫面" loading="lazy">');
    if (app.description) h.push("<p>" + esc(app.description) + "</p>");
    if (app.requires) h.push('<p class="warn">需要：' + esc(app.requires) + "</p>");
    if (info) {
      h.push('<p class="version">最新版 v' + esc(info.version) + (info.date ? "（" + esc(info.date) + "）" : "") + "</p>");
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
      buttons.forEach(function (b) { if (b.note) h.push('<p class="note">' + esc(b.label) + "：" + esc(b.note) + "</p>"); });
    }
    if (app.disclaimer) h.push('<p class="warn">' + esc(app.disclaimer) + "</p>");
    if (info && (info.notes.length || info.history.length)) {
      h.push("<details><summary>這一版改了什麼、版本紀錄</summary>");
      if (info.notes.length) h.push("<h3>v" + esc(info.version) + "</h3>" + list(info.notes));
      info.history.forEach(function (x) {
        h.push("<h3>v" + esc(x[0]) + (x[1] ? "（" + esc(x[1]) + "）" : "") + "</h3>" + list(x[2]));
      });
      h.push("</details>");
    }
    h.push("</article>");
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

  function start(force) {
    var doc = root.document;
    var appsBox = doc.getElementById("apps"), status = doc.getElementById("status");
    var reload = doc.getElementById("reload");
    if (reload && !reload._bound) {
      reload._bound = true;
      reload.addEventListener("click", function () { start(true); });
    }
    status.textContent = "讀取中…";
    return getJson("apps.json").then(function (cfg) {
      doc.getElementById("hub-name").textContent = cfg.hub.name;
      doc.getElementById("tagline").textContent = cfg.hub.tagline || "";
      doc.title = cfg.hub.name;
      var cache = loadCache(), now = Date.now(), meta = { offline: false, oldest: 0, failed: [] };
      var apps = cfg.apps;
      appsBox.innerHTML = apps.map(function (a) {
        var c = cache[a.id];
        return renderCard(a, c && c.info, { error: "讀取中…" });
      }).join("");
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
        }).catch(function (e) {
          if (root.navigator && root.navigator.onLine === false) meta.offline = true;
          if (c) meta.oldest = meta.oldest ? Math.min(meta.oldest, c.at) : c.at;
          else meta.failed.push(a.name);
        });
      })).then(function () {
        saveCache(cache);
        appsBox.innerHTML = apps.map(function (a) {
          var c = cache[a.id];
          return renderCard(a, c && c.info, { error: a.id === "yeephub" ? "還沒發佈第一版" : "讀不到版本資料（GitHub 暫時連不上）" });
        }).join("");
        status.textContent = statusText(meta);
      });
    }).catch(function (e) {
      status.textContent = "讀不到軟體清單（" + e.message + "）。有網路後按下面的「重新讀取」。";
    });
  }

  var api = { esc: esc, safeUrl: safeUrl, newer: newer, parseVersion: parseVersion, cleanNotes: cleanNotes,
              normalizeReleaseJson: normalizeReleaseJson, normalizeReleases: normalizeReleases,
              normalizeTallomi: normalizeTallomi, sources: sources, renderCard: renderCard, statusText: statusText,
              fmtBytes: fmtBytes, start: start };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.YeepSite = api;
})(typeof window !== "undefined" ? window : this);
