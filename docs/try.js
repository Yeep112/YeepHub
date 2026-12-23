/* 「試兩週」的回饋：在這一頁組成一段字，由使用者自己複製去貼；不送到任何地方、不存。 */
(function (root) {
  "use strict";
  var FIELDS = [["f-app", "用了"], ["f-times", "第二週自己打開"], ["f-good", "幫到我的一次"], ["f-bad", "卡在"], ["f-stop", "停下來的原因"]];

  /** 填的內容（id → 字）→ 要貼的那一段；都沒填 → ""。 */
  function feedback(values) {
    var rows = FIELDS.map(function (f) { var v = String(values[f[0]] || "").trim(); return v ? f[1] + "：" + v : ""; }).filter(Boolean);
    return rows.length ? "試用兩週的回饋\n" + rows.join("\n") : "";
  }

  function start(doc) {
    var said = doc.getElementById("f-said");
    doc.getElementById("f-copy").addEventListener("click", function () {
      var v = {}, text;
      FIELDS.forEach(function (f) { v[f[0]] = doc.getElementById(f[0]).value; });
      text = feedback(v);
      if (!text) { said.textContent = "先填一格再複製"; return; }
      function byHand() { root.prompt("複製這一段：", text); }
      if (root.navigator.clipboard && root.navigator.clipboard.writeText) root.navigator.clipboard.writeText(text).then(function () { said.textContent = "已複製，貼給找你試用的人就好"; }, byHand);
      else byHand();
    });
    doc.addEventListener("focusin", function (e) {             // 點進去時游標放在文字最後
      var el = e.target;
      if (el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && el.type === "text")) root.setTimeout(function () { el.setSelectionRange(el.value.length, el.value.length); }, 0);
    });
  }

  if (typeof module !== "undefined" && module.exports) module.exports = { feedback: feedback };
  else start(root.document);
})(typeof window !== "undefined" ? window : this);
