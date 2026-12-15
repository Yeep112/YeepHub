"""測試一律不碰這台電腦真的 Yeep Hub 資料（%LOCALAPPDATA%\\YeepHub）：先把資料夾指到暫存，跑完刪掉。"""
import atexit
import os
import tempfile
import time

_DATA = tempfile.mkdtemp(prefix="yeephub-testdata-")
os.environ["YEEPHUB_DATA"] = _DATA
os.environ["YEEPHUB_TEST_START"] = str(time.time())                  # 這一輪測試幾點開始（清理測試只算這一輪留下的，v0.9.1）
os.environ["YEEPHUB_TEST_NO_NETWORK"] = "1"
os.environ["YEEP_NO_GH_TOKEN"] = "1"                               # 測試不借用 GitHub 登入（v0.9.0）
os.environ["YEEPHUB_STATUS_DIR"] = os.path.join(_DATA, "status")     # 即時數據也不碰真的（v0.7.0）
os.environ["YEEPHUB_AUTOSTART_DIR"] = os.path.join(_DATA, "autostart")   # 不碰真的開機設定（v0.11.0）
os.environ["YEEP_CLAUDE_CONFIG"] = os.path.join(_DATA, "claude", "claude_desktop_config.json")  # 不碰真的 Claude Desktop 設定（v0.10.0）
os.environ["YEEP_MSG_DIR"] = os.path.join(_DATA, "inbox")              # 軟體之間的訊息不碰真的收件匣（v0.17.0）
os.environ["YEEP_PEER_LTA_INFO"] = os.path.join(_DATA, "peer", "lta_ai_bridge.json")   # 不連真的 LowTempAnalysis（v0.17.0）

os.environ.pop("YEEP_RECEIVE_BY", None)                              # 收更新的紀錄：測試一律當成「資料夾」

from yeephub import fsutil  # noqa: E402  (要在設好資料夾之後才 import)

atexit.register(fsutil.rmtree, _DATA)
