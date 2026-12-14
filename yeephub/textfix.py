"""每個文字輸入框：點進去（或用 Tab 走進去）時游標放在文字最後，不全選、不跑到最前面（使用者的固定規則）。
install(root) 一次套到整個程式的 Entry / ttk.Entry / Text。"""
from __future__ import annotations


def _to_end(widget):
    try:
        if widget.winfo_class() == "Text":
            widget.tag_remove("sel", "1.0", "end")
            widget.mark_set("insert", "end-1c")
            widget.see("insert")
        else:
            widget.selection_clear()
            widget.icursor("end")
            widget.xview_moveto(1.0)
    except Exception:  # noqa: BLE001 — 元件已經關掉之類，不重要
        pass


def _on_focus(event):
    w = event.widget
    try:
        # 排在主視窗上（不是輸入框自己）：小視窗馬上關掉時，排好的這次不會變成「invalid command name」（v0.8.0）
        w.nametowidget(".").after_idle(_to_end, w)
    except Exception:  # noqa: BLE001
        pass


def install(root):
    for cls in ("Entry", "TEntry", "Text", "TCombobox"):
        root.bind_class(cls, "<FocusIn>", _on_focus, add="+")
