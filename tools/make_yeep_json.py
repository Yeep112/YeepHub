"""apps.json ↔ 各軟體 repo 裡的 yeep.json。

v0.26.0 起以各軟體自己的 yeep.json 為準（改善建議「整合：軟體清單只留一份來源」）：
名稱、說明、顏色、分組、repo、accepts、啟動檔、版本號在哪，改的時候先改那個軟體的 yeep.json，再照它改 docs/apps.json。

  python tools/make_yeep_json.py magictool              印出 apps.json 寫的樣子（yeep.json 的格式）
  python tools/make_yeep_json.py magictool out.json     寫成檔案
  python tools/make_yeep_json.py --check magictool D:\\MagicTool     比對那個資料夾（或檔案）的 yeep.json
  python tools/make_yeep_json.py --github               比對 GitHub 上每個軟體 main 的 yeep.json（雲端測試跑這個）

比對有不一樣 → 印出哪些欄位，結束碼 1；連不上網路或 repo 沒有 yeep.json（例如私人 repo）→ 只提醒，不算錯。
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from yeephub import config, localapps  # noqa: E402

RAW = "https://raw.githubusercontent.com/{repo}/main/yeep.json"


def _load(path):
    if os.path.isdir(path):
        path = os.path.join(path, localapps.MANIFEST)
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def check_one(app, man, where):
    diffs = localapps.compare(app, man)
    if diffs:
        print(f"✗ {app['name']}（{where}）：" + localapps.compare_text(diffs))
        return False
    print(f"✓ {app['name']}：apps.json 和 yeep.json 一樣")
    return True


def fetch(repo, timeout=15):
    """GitHub main 上的 yeep.json → dict；沒有這個檔（404，或私人 repo）→ None；連不上 → OSError。"""
    req = urllib.request.Request(RAW.format(repo=repo), headers={"User-Agent": "YeepHub-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8-sig"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise OSError(f"HTTP {e.code}")


def check_github(apps, fetcher=fetch):
    ok = True
    for app in apps:
        if not app.get("repo"):
            continue
        try:
            man = fetcher(app["repo"])
        except (OSError, ValueError) as e:
            print(f"… {app['name']}：讀不到 GitHub 上的 yeep.json（{e}），這次不比")
            continue
        if man is None:
            print(f"… {app['name']}：{app['repo']} 的 main 沒有 yeep.json（或是私人 repo），不比")
            continue
        ok = check_one(app, man, app["repo"] + " main") and ok
    return ok


def main(argv):
    if not argv:
        print(__doc__)
        print("可以用的 id：" + "、".join(a["id"] for a in config.load()["apps"]))
        return 2
    data = config.load()
    if argv[0] == "--github":
        return 0 if check_github(data["apps"]) else 1
    if argv[0] == "--check":
        if len(argv) < 3:
            print(__doc__)
            return 2
        app = config.find(data, argv[1])
        return 0 if check_one(app, _load(argv[2]), argv[2]) else 1
    app = config.find(data, argv[0])
    text = json.dumps(localapps.example(app), ensure_ascii=False, indent=2) + "\n"
    localapps.validate(json.loads(text))
    if len(argv) > 1:
        with open(argv[1], "w", encoding="utf-8") as f:
            f.write(text)
        print(f"寫好了：{argv[1]}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
