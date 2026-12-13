"""使用者自己的圖片（標題背景、卡片圖片）：複製進 Yeep Hub 的資料夾，之後原檔刪了也還在。

只用標準函式庫：Tk 本身會畫 PNG 和 GIF（會動的 GIF 一格一格換）。
JPG、WebP 這類要有 Pillow 才能先轉成 PNG（有就用，沒有就請使用者另存成 PNG）；量測電腦上不另外裝套件。
影片（mp4 等）Tk 放不了，請使用者先轉成 GIF。
不附任何圖片：放什麼由使用者自己決定（著作權也由使用者自己留意）。
"""
import os
import shutil
import time

PICTURE = (".png", ".gif")
CONVERT = (".jpg", ".jpeg", ".webp", ".bmp")
VIDEO = (".mp4", ".mov", ".webm", ".avi", ".mkv", ".m4v", ".wmv")
MAX_BYTES = 20 * 1024 * 1024
MAX_FRAMES = 90          # 會動的 GIF 最多放幾格（太多格很吃記憶體）
DEFAULT_DELAY = 80       # GIF 沒寫每格多久時（毫秒）

FILETYPES = [("圖片（PNG、GIF）", "*.png *.gif *.jpg *.jpeg *.webp"), ("全部檔案", "*.*")]

VIDEO_TEXT = ("影片沒辦法直接放：Yeep Hub 只用 Python 內建的畫面（量測電腦上也不另外裝套件），只會放 PNG 和 GIF。"
              "可以先用免費的 ScreenToGif 把影片存成 GIF，會動的 GIF 就能放。")


class MediaError(Exception):
    pass


def folder(data_dir):
    return os.path.join(data_dir, "media")


def _pil():
    try:
        from PIL import Image  # noqa: F401  — 有就用（轉 JPG）；沒有也沒關係
        return Image
    except Exception:  # noqa: BLE001
        return None


def import_picture(src, data_dir, name, pil="auto", now=None):
    """把使用者選的圖片放進 <data_dir>/media/，回傳新的路徑；不能用就丟 MediaError（訊息給使用者看）。"""
    ext = os.path.splitext(src)[1].lower()
    if ext in VIDEO:
        raise MediaError(VIDEO_TEXT)
    if ext not in PICTURE + CONVERT:
        raise MediaError("只能放 PNG 或 GIF 圖片（會動的 GIF 也可以）。")
    try:
        size = os.path.getsize(src)
    except OSError:
        raise MediaError("找不到這個檔案。")
    if size > MAX_BYTES:
        raise MediaError(f"圖片太大（{size // (1024 * 1024)} MB）：請用 20 MB 以下的圖片。")
    image = _pil() if pil == "auto" else pil
    if ext in CONVERT and image is None:
        raise MediaError("這台電腦只能放 PNG 或 GIF：請先把圖片另存成 PNG（小畫家就可以）。")
    d = folder(data_dir)
    os.makedirs(d, exist_ok=True)
    stamp = int(now if now is not None else time.time())
    dest = os.path.join(d, f"{name}-{stamp}{'.png' if ext in CONVERT else ext}")
    if ext in CONVERT:
        try:
            with image.open(src) as im:
                im.convert("RGBA").save(dest, "PNG")
        except Exception as e:  # noqa: BLE001
            raise MediaError(f"讀不了這張圖片：{e}")
    else:
        shutil.copyfile(src, dest)
    forget(data_dir, name, keep=dest)
    return dest


def forget(data_dir, name, keep=None):
    """刪掉同一個用途的舊圖片（換新圖、或拿掉圖片時）。"""
    d = folder(data_dir)
    if not os.path.isdir(d):
        return
    for fn in os.listdir(d):
        path = os.path.join(d, fn)
        if fn.startswith(name + "-") and (keep is None or os.path.abspath(path) != os.path.abspath(keep)):
            try:
                os.remove(path)
            except OSError:
                pass


def gif_frames(path):
    """GIF 每一格的 (停多久毫秒, 怎麼清掉)：讀 Graphic Control Extension。讀不到就回傳空清單。"""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return []
    if not data.startswith((b"GIF87a", b"GIF89a")):
        return []
    out, i = [], 0
    while True:
        i = data.find(b"\x21\xf9\x04", i)
        if i < 0 or i + 6 > len(data):
            break
        disposal = (data[i + 3] >> 2) & 7
        delay = int.from_bytes(data[i + 4:i + 6], "little") * 10
        out.append((delay if delay >= 20 else DEFAULT_DELAY, disposal))   # 0 或太快：瀏覽器也會放慢
        i += 3
    return out


def gif_delays(path):
    return [d for d, _disp in gif_frames(path)]
