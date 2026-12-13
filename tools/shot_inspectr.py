"""拍 Inspectr（plottr）的截圖：用合成的 qcodes 資料庫，選好日期和一筆量測，讓畫面有資料。

    python tools/shot_inspectr.py 輸出.png [寬x高]

由 tools/capture_shots.py 呼叫（要裝 plottr、qcodes、PyQt5）。不讀任何真實資料：資料庫建在暫存資料夾，用完就刪。
直接用 Qt 把視窗畫成圖（widget.grab），不用點螢幕，所以在沒有螢幕的電腦（QT_QPA_PLATFORM=offscreen）也能拍。
"""
import os
import shutil
import sys
import tempfile
import time


def make_db(path):
    import numpy as np
    from qcodes.dataset import (Measurement, initialise_or_create_database_at,
                                load_or_create_experiment)
    from qcodes.parameters import Parameter

    initialise_or_create_database_at(path)
    exp = load_or_create_experiment("NbSe2 junction", sample_name="demo-sample-A")
    vg = Parameter("gate", label="Gate voltage", unit="V", set_cmd=None, get_cmd=None)
    vb = Parameter("bias", label="Bias voltage", unit="mV", set_cmd=None, get_cmd=None)
    t = Parameter("T", label="Temperature", unit="K", set_cmd=None, get_cmd=None)
    i = Parameter("I", label="Current", unit="nA", set_cmd=None, get_cmd=None)
    r = Parameter("R", label="Resistance", unit="Ohm", set_cmd=None, get_cmd=None)

    def run(name, setpoints, meas_param, points):
        m = Measurement(exp=exp, name=name)
        for p in setpoints:
            m.register_parameter(p)
        m.register_parameter(meas_param, setpoints=setpoints)
        with m.run() as ds:
            for row in points:
                ds.add_result(*zip(list(setpoints) + [meas_param], row))

    b = np.linspace(-2, 2, 81)
    run("IV sweep", (vb,), i, [(x, 40 * np.tanh(2 * x) + 3 * x) for x in b])
    run("R vs T", (t,), r, [(x, 120 / (1 + np.exp(-(x - 7.1) * 4))) for x in np.linspace(2, 12, 101)])
    run("gate sweep", (vg,), r, [(x, 900 / (1 + (x - 0.4) ** 2 * 4)) for x in np.linspace(-3, 3, 121)])
    pts = [(g, x, 40 * np.tanh(2 * x) * (1 + 0.2 * g)) for g in np.linspace(-1, 1, 21) for x in b[::2]]
    run("bias-gate map", (vg, vb), i, pts)
    run("IV sweep (field 50 mT)", (vb,), i, [(x, 30 * np.tanh(1.5 * x) + 3 * x) for x in b])


def shoot(out, size=(1280, 800)):
    work = tempfile.mkdtemp(prefix="yeephub-inspectr-")
    try:
        db = os.path.join(work, "demo.db")
        make_db(db)
        from plottr import QtWidgets
        from plottr.apps.inspectr import QCodesDBInspector

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        win = QCodesDBInspector(dbPath=db)
        win.resize(*size)
        win.show()

        def wait(cond, seconds):
            end = time.time() + seconds
            while time.time() < end:
                app.processEvents()
                if cond():
                    return True
                time.sleep(0.05)
            return False

        if not wait(lambda: win.dateList.count() > 0, 60):
            print("Inspectr：資料庫沒有載入")
            return False
        win.dateList.item(0).setSelected(True)
        if not wait(lambda: win.runList.topLevelItemCount() > 0, 30):
            print("Inspectr：選了日期但量測清單是空的")
            return False
        # 選一筆量測，右下角會顯示它的資訊
        item = win.runList.topLevelItem(min(1, win.runList.topLevelItemCount() - 1))
        win.runList.setCurrentItem(item)
        item.setSelected(True)
        wait(lambda: win.runInfo.topLevelItemCount() > 0, 10)
        # 展開資料結構（快照不展開，太長）；狀態列只留檔名，不露出暫存資料夾的路徑
        for k in range(win.runInfo.topLevelItemCount()):
            top = win.runInfo.topLevelItem(k)
            if "snapshot" not in top.text(0).lower():
                win.runInfo.expandItem(top)
                for j in range(top.childCount()):
                    win.runInfo.expandItem(top.child(j))
        try:
            win.status.showMessage("demo.db（合成的示範資料）")
        except Exception:  # noqa: BLE001
            pass
        wait(lambda: False, 1.5)
        ok = win.grab().save(out)
        print("Inspectr：", win.dateList.count(), "個日期，", win.runList.topLevelItemCount(), "筆量測，存", ok)
        win.close()
        app.processEvents()
        return bool(ok)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    size = (1280, 800)
    if len(argv) > 1:
        w, h = argv[1].lower().split("x")
        size = (int(w), int(h))
    return 0 if shoot(os.path.abspath(argv[0]), size) else 1


if __name__ == "__main__":
    sys.exit(main())
