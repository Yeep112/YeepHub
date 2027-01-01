"""測試共用：暫存資料夾（用完一定刪掉）、做 zip、測試用的簽章（臨時金鑰，用完就丟）、假的網路。"""
import contextlib
import copy
import hashlib
import io
import json
import os
import tempfile
import time
import zipfile

from yeephub import config, fsutil, signing
from yeephub.net import NetError

ROOT = config.ROOT


@contextlib.contextmanager
def tempdir():
    d = tempfile.mkdtemp(prefix="yeephub-test-")
    try:
        yield d
    finally:
        fsutil.rmtree(d)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(text, bytes) else "w"
    with open(path, mode, **({} if isinstance(text, bytes) else {"encoding": "utf-8"})) as f:
        f.write(text)


def make_zip(path, files, top="repo-abc123"):
    """files = {相對路徑: 文字或 bytes}。像 GitHub 的 zip 一樣包在一個資料夾裡（top=None 就不包）。"""
    with zipfile.ZipFile(path, "w") as z:
        for rel, data in files.items():
            name = f"{top}/{rel}" if top else rel
            z.writestr(name, data.encode("utf-8") if isinstance(data, str) else data)
    return path


# ---- 測試用簽章（RFC 8032；只在測試裡，金鑰每次臨時產生） ----
def _expand(secret):
    h = hashlib.sha512(secret).digest()
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def public_key(secret):
    a, _ = _expand(secret)
    return signing._compress(signing._mul(a, signing._G))


def sign(secret, msg):
    a, prefix = _expand(secret)
    A = public_key(secret)
    r = int.from_bytes(hashlib.sha512(prefix + msg).digest(), "little") % signing._L
    R = signing._compress(signing._mul(r, signing._G))
    h = int.from_bytes(hashlib.sha512(R + A + msg).digest(), "little") % signing._L
    s = (r + h * a) % signing._L
    return R + int.to_bytes(s, 32, "little")


def signed_files(files, secret, version="1.0.0"):
    """在 files（bytes）裡加上 release_manifest.json / .sig。"""
    body = {"app": "Test", "version": version,
            "files": {k: signing.file_hash(v) for k, v in sorted(files.items())}}
    manifest = json.dumps(body, sort_keys=True, indent=1).encode("utf-8") + b"\n"
    out = dict(files)
    out[signing.MANIFEST] = manifest
    out[signing.SIGNATURE] = (sign(secret, manifest).hex() + "\n").encode("ascii")
    return out


def app_cfg(app_id):
    return copy.deepcopy(config.find(config.load(), app_id))


class FakeNet:
    """假的 GitHub。refs={repo: {branch: sha}}, raw={(repo, ref, path): bytes}, releases={repo: [...]},
    runs={(repo, sha): [...]}, files={url: bytes}（下載用）。offline=True → 全部說沒網路。"""

    def __init__(self, refs=None, raw=None, releases=None, runs=None, files=None, tree=None, offline=False,
                 compare=None):
        self.refs_ = refs or {}
        self.raw_ = raw or {}
        self.releases_ = releases or {}
        self.runs_ = runs or {}
        self.files = files or {}
        self.tree = tree or {}
        self.offline = offline
        self.compare_ = compare or {}
        self.calls = []
        self.api_calls = 0

    def _check(self, what):
        self.calls.append(what)
        if self.offline:
            raise NetError("沒有網路", offline=True)

    def refs(self, repo):
        self._check(("refs", repo))
        return dict(self.refs_.get(repo, {}))

    def heads_and_tags(self, repo):
        """v0.21.0：refs 裡 "tags/<名字>" 的當標籤。"""
        self._check(("refs", repo))
        got = self.refs_.get(repo, {})
        return ({k: v for k, v in got.items() if not k.startswith("tags/")},
                {k[5:]: v for k, v in got.items() if k.startswith("tags/")})

    def raw(self, repo, ref, path, timeout=15):
        self._check(("raw", repo, ref, path))
        key = (repo, ref, path)
        if key not in self.raw_:
            raise NetError("404", status=404)
        return self.raw_[key]

    def raw_json(self, repo, ref, path, timeout=15):
        return json.loads(self.raw(repo, ref, path).decode("utf-8"))

    def releases(self, repo, n=10):
        self._check(("releases", repo))
        return self.releases_.get(repo, [])

    def check_runs(self, repo, sha, fresh=False):
        self._check(("runs", repo, sha))
        return self.runs_.get((repo, sha), [])

    def compare(self, repo, base, head):
        self._check(("compare", repo, base, head))
        if (repo, base, head) not in self.compare_:
            raise NetError("compare 404", status=404)
        return self.compare_[(repo, base, head)]

    def tree_size(self, repo, sha):
        self._check(("tree", repo, sha))
        if (repo, sha) not in self.tree:
            raise NetError("no tree")
        return self.tree[(repo, sha)]

    def download(self, url, path, progress=None, expected_sha256=None, expected_size=None, timeout=60, cancel=None):
        self._check(("download", url))
        data = self.files[url]
        if expected_sha256 and hashlib.sha256(data).hexdigest() != expected_sha256:
            raise NetError("SHA-256 不符")
        with open(path, "wb") as f:
            f.write(data)
        if progress:
            progress(len(data), len(data))
        return len(data), 0.5


def zip_bytes(files, top="repo-abc"):
    buf = io.BytesIO()
    make_zip(buf, files, top)
    return buf.getvalue()


def isolate_marks(hub, root, keep=None):
    """打開 hub.marks 之前呼叫（v0.23.1）：示範資料的開發資料夾是真的路徑（D:\\pennyworth…），
    除了 keep 那一個，全部換成 root 底下不存在的資料夾，免得讀到使用者電腦上真的收更新紀錄
    （v0.23.0 在使用者電腦收更新時就是讀到 Tallomi 14:32 真的收更新，5 個測試沒過）。"""
    import os as _os
    for aid, info in list(hub.owners.items()):
        if info and aid != keep:
            hub.owners[aid] = dict(info, clone=_os.path.join(root, "not-here", aid))


class FakeTray:
    """假的右下角圖示：通知記在 notes（v0.44.0 從 test_v0110.py 搬來，好幾個測試檔共用）。"""
    ok = True

    def __init__(self):
        self.notes = []

    def notify(self, title, text):
        self.notes.append((title, text))
        return True

    def stop(self):
        self.ok = False


def until(root, cond, secs=20, settle=2):
    """畫面跑到 cond() 是真的為止（最多 secs 秒）→ 有沒有等到（v0.57.0）。
    要確認某件事「發生了」一律用這個，不要固定等幾分之一秒：使用者的電腦收更新時常常在忙，0.6 秒不一定夠（v0.55.0 就倒過一次）。
    固定等只用在確認「這段時間內沒有發生」。settle：等到以後再多畫幾輪，讓後面接著做的事也做完。"""
    end = time.monotonic() + secs
    while True:
        try:
            root.update()
        except Exception:  # noqa: BLE001 — 視窗已經關掉
            return bool(cond())
        if cond():
            for _ in range(settle):
                time.sleep(0.01)
                root.update()
            return True
        if time.monotonic() > end:
            return False
        time.sleep(0.02)


def strays(root):
    """拆掉東西以後留下來的（v0.87.0）→ (命令被別人刪掉的元件, 沒有人要的計時)。兩個都要是空的：
    tkinter 用記憶體位址幫函式取名字，拆掉的名字很快會被新的元件用到；留著的計時、晚一步的取消就動到別人的，之後那個元件會拆不掉。"""
    call, split = root.tk.call, root.tk.splitlist
    there = set(split(call("info", "commands")))
    lost, late, line = [], [], [root]
    while line:
        w = line.pop()
        line += w.winfo_children()
        lost += [f"{w}：{name}" for name in (w._tclCommands or []) if name not in there]
    for job in split(call("after", "info")):
        name = split(split(call("after", "info", job))[0])[0]
        if name not in there:
            late.append(name)
    return lost, late


class FakeWindows:
    """「先不要畫、蓋一張剛剛的樣子」的系統函式：記得蓋了哪幾張、拿掉了沒。"""

    def __init__(self):
        self.n, self.on = 0, set()

    def cover(self, _hwnd):
        self.n += 1
        self.on.add(self.n)
        return self.n

    def destroy(self, top):
        self.on.discard(top)
        return 1

    def send(self, *_a):
        return 0

    redraw = send


def listed():
    """清單裡有幾個軟體（不算 Yeep Hub 自己）：首頁的測試照這個數，加新軟體時不用改測試（docs/rules.md 第 85 條）。"""
    import json
    with open(os.path.join(ROOT, "docs", "apps.json"), encoding="utf-8") as f:
        return sum(a.get("role") != "hub" for a in json.load(f)["apps"])
