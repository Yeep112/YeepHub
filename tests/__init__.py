"""測試一律不碰這台電腦真的 Yeep Hub 資料（%LOCALAPPDATA%\\YeepHub）：先把資料夾指到暫存，跑完刪掉。"""
import atexit
import os
import tempfile

_DATA = tempfile.mkdtemp(prefix="yeephub-testdata-")
os.environ["YEEPHUB_DATA"] = _DATA
os.environ["YEEPHUB_TEST_NO_NETWORK"] = "1"

from yeephub import fsutil  # noqa: E402  (要在設好資料夾之後才 import)

atexit.register(fsutil.rmtree, _DATA)
