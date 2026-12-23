"""跑全部測試，分幾組同時跑（v0.47.0）。收更新用這個；雲端有一台 Windows 也用這個，另一台照舊一個一個跑當對照。

    python tools/run_tests.py [--workers 4]

- 每個測試檔自己一個 python、自己的暫存資料夾（tests/__init__.py 本來就會做）；最慢的先開始。
- 同時跑的組數 = 處理器的一半，最多 4：收更新時使用者可能還在用電腦。YEEPHUB_TEST_WORKERS 可以指定。
- 幾個視窗同時開著會互搶焦點，所以沒過的檔案最後**單獨再跑一次**，以那一次為準；還是沒過就是沒過（不發佈）。單獨跑才過的會列出來。
- test_zz_cleanup（有沒有留下暫存）一定最後、自己跑。
- 每個測試花多久存在 .git/yeephub-test-times.json（只在這台電腦），下次照這個排順序；最後印最花時間的幾項。

只用標準函式庫，Python 3.9 能跑。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAST = "test_zz_cleanup"
FIRST_GUESS = {"test_gui": 60, "test_receive_reason": 25, "test_receive_flow": 24, "test_ai": 18, "test_v0150": 11,
               "test_customize": 10, "test_receive": 9}              # 還沒有這台電腦的紀錄時，照雲端的秒數排
RAN = re.compile(r"^Ran (\d+) tests?", re.M)


def modules(root):
    return sorted(p.stem for p in (Path(root) / "tests").glob("test_*.py"))


def workers_for(cpus, env=None):
    want = (os.environ if env is None else env).get("YEEPHUB_TEST_WORKERS", "")
    if want.isdigit() and int(want) > 0:
        return int(want)
    return max(1, min(4, (cpus or 2) // 2))


def times_file(root):
    d = Path(root) / ".git"
    return d / "yeephub-test-times.json" if d.is_dir() else None


def load_times(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {str(k): float(v) for k, v in data.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def order(mods, times):
    """最慢的先開始，不要最後只剩一個大的在跑。"""
    return sorted(mods, key=lambda m: (-times.get(m, FIRST_GUESS.get(m, 1)), m))


class Runner:
    def __init__(self, root, log=print, start=None, python=sys.executable):
        self.root, self.log, self.python = str(root), log, python
        self.start = start or time.time()
        self.tmp = tempfile.mkdtemp(prefix="yeephub-runtests-")
        self.procs, self.lock = set(), threading.Lock()
        self.slow = {}

    def one(self, mod):
        """跑一個檔案 → (過了嗎, 幾項, 幾秒, 輸出)。"""
        tag = os.path.join(self.tmp, f"{mod}-{time.time_ns()}")
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", YEEPHUB_TEST_NO_NETWORK="1",
                   YEEPHUB_TEST_TIMES=tag + ".json", YEEPHUB_TEST_RUN_START=str(self.start))
        t0 = time.time()
        with open(tag + ".txt", "wb") as f:
            p = subprocess.Popen([self.python, "-m", "unittest", f"tests.{mod}"], cwd=self.root, env=env,
                                 stdout=f, stderr=subprocess.STDOUT)
            with self.lock:
                self.procs.add(p)
            code = p.wait()
        with self.lock:
            self.procs.discard(p)
            self.slow.update(load_times(tag + ".json"))
        with open(tag + ".txt", encoding="utf-8", errors="replace") as f:
            out = f.read()
        m = RAN.search(out)
        n = int(m.group(1)) if m else 0
        ok = code == 0 or (code == 5 and m is not None and n == 0)      # Python 3.12 起：檔案裡沒有要跑的測試 = 5
        return ok, n, time.time() - t0, out

    def all(self, mods, workers, times):
        todo, bad, took, total = order([m for m in mods if m != LAST], times), [], {}, 0
        count, stop = len(todo), []

        def work():
            nonlocal total
            while not stop:
                with self.lock:
                    if not todo:
                        return
                    mod = todo.pop(0)
                try:
                    ok, n, secs, _out = self.one(mod)
                except Exception as e:  # noqa: BLE001  開不起來也算沒過，最後單獨再跑一次
                    ok, n, secs = False, 0, 0.0
                    self.log(f"  {mod}：{e}")
                with self.lock:
                    took[mod] = secs
                    total += n
                    if not ok:
                        bad.append(mod)
                    self.log(f"  {len(took)}/{count} {mod}：{secs:.0f} 秒{'' if ok else '，沒過，最後單獨再跑一次'}")

        threads = [threading.Thread(target=work, daemon=True) for _ in range(workers)]
        try:
            for t in threads:
                t.start()
            while any(t.is_alive() for t in threads):
                for t in threads:
                    t.join(0.2)
        except BaseException:
            stop.append(1)
            with self.lock:
                for p in list(self.procs):
                    p.kill()                                  # 只關自己開的
            raise
        failed, alone = [], []
        for mod in sorted(bad) + ([LAST] if LAST in mods else []):
            ok, n, secs, out = self.one(mod)
            if mod == LAST:
                total += n
            if ok:
                if mod != LAST:
                    alone.append(mod)
            else:
                failed.append(mod)
                self.log(out.rstrip())
        return failed, alone, took, total

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def run(root=ROOT, workers=None, log=print):
    root = Path(root)
    path = times_file(root)
    times = load_times(path) if path else {}
    workers = workers or workers_for(os.cpu_count())
    mods = modules(root)
    log(f"跑 {len(mods)} 個測試檔，{workers} 組同時跑")
    t0 = time.time()
    r = Runner(root, log)
    try:
        failed, alone, took, total = r.all(mods, workers, times)
        slow = sorted(r.slow.items(), key=lambda kv: -kv[1])[:8]
    finally:
        r.close()
    if path and not failed:
        try:
            path.write_text(json.dumps({k: round(v, 1) for k, v in took.items()}), encoding="utf-8")
        except OSError:
            pass
    if slow:
        log("最花時間的：" + "、".join(f"{k} {v:.0f} 秒" for k, v in slow))
    if alone:
        log("同時跑時沒過、單獨再跑一次過了：" + "、".join(alone))
    log(f"Ran {total} tests in {time.time() - t0:.1f}s")
    log(f"FAILED (files={len(failed)}): " + "、".join(failed) if failed else "OK")
    return not failed


def main(argv=None):
    ap = argparse.ArgumentParser(description="跑全部測試，分幾組同時跑")
    ap.add_argument("--workers", type=int, default=None)
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except (AttributeError, ValueError):
        pass
    return 0 if run(workers=a.workers) else 1


if __name__ == "__main__":
    sys.exit(main())
