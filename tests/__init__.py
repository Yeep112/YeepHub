"""測試一律不碰這台電腦真的 Yeep Hub 資料（%LOCALAPPDATA%\\YeepHub）：先把資料夾指到暫存，跑完刪掉。"""
import atexit
import os
import shutil
import tempfile

_DATA = tempfile.mkdtemp(prefix="yeephub-testdata-")
os.environ["YEEPHUB_DATA"] = _DATA
os.environ["YEEPHUB_TEST_NO_NETWORK"] = "1"
atexit.register(shutil.rmtree, _DATA, True)
