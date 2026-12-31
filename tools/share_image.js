// 網站的預覽圖 docs/share.png（把網址貼到 LINE、Slack 時跳出來的那張，1200×630）：和首頁同一組封面。
//   NODE_PATH=$(npm root -g) node tools/share_image.js
// 封面改了、多了軟體再跑一次。要 playwright（只有 Claude 做圖時跑，Yeep Hub 和網站本身不用）；不連網，封面直接讀 docs/covers。
"use strict";
const fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
const docs = path.join(__dirname, "..", "docs");
const cfg = JSON.parse(fs.readFileSync(path.join(docs, "apps.json"), "utf8"));
const index = JSON.parse(fs.readFileSync(path.join(docs, "covers", "index.json"), "utf8"));
const day = "15";                                     // 日曆的日期：固定一天，每次做出來都一樣

function cover(id) {
  const svg = fs.readFileSync(path.join(docs, "covers", id + ".svg"), "utf8").replace(/(data-live="day"[^>]*>)[^<]*/, "$1" + day);
  return '<div class="tile" style="background:' + index[id].strip + '"><img alt="" src="data:image/svg+xml;base64,' + Buffer.from(svg).toString("base64") + '"></div>';
}

(async () => {
  const ids = cfg.apps.filter((a) => a.role !== "hub" && index[a.id]).map((a) => a.id).slice(0, 7).concat(["yeephub"]);
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: 1200, height: 630 } });
  await pg.setContent(`<style>
    * { box-sizing: border-box; margin: 0; } body { width: 1200px; height: 630px; overflow: hidden; background: #fff; font-family: "Noto Sans TC", "Noto Sans CJK TC", "Microsoft JhengHei", sans-serif; }
    .wall { display: grid; grid-template-columns: repeat(4, 1fr); grid-template-rows: repeat(3, 1fr); gap: 14px; width: 1236px; height: 660px; margin: -15px -18px; }
    .tile { border-radius: 30px; overflow: hidden; } .tile img { width: 100%; height: 100%; display: block; }
    .intro { grid-column: span 2; grid-row: span 2; padding: 0 56px; background: #14213d; color: #fff; display: flex; flex-direction: column; justify-content: center; }
    h1 { font-size: 104px; font-weight: 900; letter-spacing: -1px; line-height: 1.1; } p { margin-top: 22px; font-size: 35px; font-weight: 700; line-height: 1.45; color: #dfe6f5; }
  </style><div class="wall"><div class="tile intro"><h1>Yeep Hub</h1><p>用到的小軟體，都在這面牆上。<br>點一下就打開，有新版告訴你。</p></div>${ids.map(cover).join("")}</div>`);
  await pg.waitForTimeout(300);
  await pg.screenshot({ path: path.join(docs, "share.png") });
  await b.close();
  console.log("docs/share.png", fs.statSync(path.join(docs, "share.png")).size, "bytes");
})();
