"""驗證 LowTempAnalysis 這種有發佈者簽章的軟體（Ed25519，只驗證、不簽章）。

演算法和檔案格式跟 LowTempAnalysis 的 lta/signing.py 一樣（從那裡複製驗證的部分，RFC 8032 參考演算法、純 Python）：
  release_manifest.json  每個檔案的 SHA-256（換行當成 LF 算）
  release_manifest.sig   對 release_manifest.json 的 Ed25519 簽章（hex）
信任的公鑰：電腦上已經裝的那一份的公鑰（lta/release_key.pub）；第一次安裝時用 apps.json 寫的公鑰。
下載下來的那一版自己帶的公鑰不算數（不然換一把鑰匙就能假冒）。
之後應該搬進 yeep-core（見 docs/worklog.md）。
"""
from __future__ import annotations

import hashlib
import json

MANIFEST = "release_manifest.json"
SIGNATURE = "release_manifest.sig"


_p = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_d = -121665 * pow(121666, _p - 2, _p) % _p
_I = pow(2, (_p - 1) // 4, _p)


def _H(m):
    return hashlib.sha512(m).digest()


def _recover_x(y, sign):
    if y >= _p:
        return None
    x2 = (y * y - 1) * pow(_d * y * y + 1, _p - 2, _p)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_p + 3) // 8, _p)
    if (x * x - x2) % _p != 0:
        x = x * _I % _p
    if (x * x - x2) % _p != 0:
        return None
    if (x & 1) != sign:
        x = _p - x
    return x


_gy = 4 * pow(5, _p - 2, _p) % _p
_gx = _recover_x(_gy, 0)
_G = (_gx, _gy, 1, _gx * _gy % _p)
_ZERO = (0, 1, 1, 0)


def _add(P, Q):
    A = (P[1] - P[0]) * (Q[1] - Q[0]) % _p
    B = (P[1] + P[0]) * (Q[1] + Q[0]) % _p
    C = 2 * P[3] * Q[3] * _d % _p
    D = 2 * P[2] * Q[2] % _p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % _p, G * H % _p, F * G % _p, E * H % _p)


def _mul(s, P):
    Q = _ZERO
    while s > 0:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q


def _equal(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % _p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % _p == 0


def _compress(P):
    zinv = pow(P[2], _p - 2, _p)
    x, y = P[0] * zinv % _p, P[1] * zinv % _p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _decompress(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    return None if x is None else (x, y, 1, x * y % _p)


def verify(public: bytes, msg: bytes, signature: bytes) -> bool:
    if len(public) != 32 or len(signature) != 64:
        return False
    A = _decompress(public)
    R = _decompress(signature[:32])
    if A is None or R is None:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= _L:
        return False
    h = int.from_bytes(_H(signature[:32] + public + msg), "little") % _L
    return _equal(_mul(s, _G), _add(R, _mul(h, A)))



def public_key(secret: bytes) -> bytes:
    """私鑰（32 bytes）→ 公鑰。只用來確認「這台電腦的私鑰是不是真的」（AI 連線判斷擁有者），不簽章。"""
    if len(secret) != 32:
        raise ValueError("私鑰長度不對（應該是 32 bytes）")
    h = _H(secret)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return _compress(_mul(a, _G))


def file_hash(data: bytes) -> str:
    """換行一律當成 LF 再算（Windows / GitHub 的換行轉換不影響結果）。"""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()



def read_pubkey_text(text):
    for line in (text or "").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            try:
                key = bytes.fromhex(line)
            except ValueError:
                return None
            return key if len(key) == 32 else None
    return None


def verify_files(files, public):
    """files = {相對路徑: bytes}。成功回傳清單 dict；失敗丟出 ValueError（說明原因）。"""
    if MANIFEST not in files or SIGNATURE not in files:
        raise ValueError("這一版沒有簽章（release_manifest.json / .sig）")
    manifest = files[MANIFEST]
    try:
        sig = bytes.fromhex(files[SIGNATURE].decode("ascii").strip())
    except ValueError:
        raise ValueError("簽章檔格式不對")
    if not (verify(public, manifest, sig) or verify(public, manifest.replace(b"\r\n", b"\n"), sig)):
        raise ValueError("簽章不符：不是發佈者簽的，或清單被改過")
    body = json.loads(manifest.decode("utf-8"))
    listed = body.get("files", {})
    actual = {k: file_hash(v) for k, v in files.items() if k not in (MANIFEST, SIGNATURE)}
    extra = sorted(set(actual) - set(listed))
    missing = sorted(set(listed) - set(actual))
    changed = sorted(k for k in set(actual) & set(listed) if actual[k] != listed[k])
    if extra or missing or changed:
        parts = []
        if changed:
            parts.append("內容和簽章時不同：" + "、".join(changed[:5]))
        if extra:
            parts.append("多出沒簽章的檔案：" + "、".join(extra[:5]))
        if missing:
            parts.append("少了檔案：" + "、".join(missing[:5]))
        raise ValueError("；".join(parts))
    return body
