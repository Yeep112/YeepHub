"""把 apps.json 裡的一個軟體寫成 yeep.json（放進那個軟體的 repo 根目錄，Yeep Hub 的「加入既有資料夾」就認得它）。

  python tools/make_yeep_json.py magictool            印出來
  python tools/make_yeep_json.py magictool out.json   寫成檔案
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from yeephub import config, localapps  # noqa: E402


def main(argv):
    if not argv:
        print(__doc__)
        print("可以用的 id：" + "、".join(a["id"] for a in config.load()["apps"]))
        return 2
    app = config.find(config.load(), argv[0])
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
