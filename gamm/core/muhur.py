"""Telefona giden haberin mührü: karekoddaki anahtarla AES-256-GCM. docs/ara/hat.js ve telefon/Muhur.java aynı biçimi açar."""
from __future__ import annotations

import base64
import hmac
import json
import secrets
import zlib

from .srtp import Aes


def _ghash(h: int, *parts: bytes) -> int:
    y = 0
    for p in parts:
        for i in range(0, len(p), 16):
            y ^= int.from_bytes(p[i:i + 16].ljust(16, b"\0"), "big")
            z, v = 0, y
            for bit in range(127, -1, -1):
                if h >> bit & 1:
                    z ^= v
                v = v >> 1 ^ (0xE1 << 120 if v & 1 else 0)
            y = z
    return y


def gcm(key: bytes, iv: bytes, data: bytes, aad: bytes) -> bytes:
    a, j0 = Aes(key), int.from_bytes(iv + b"\0\0\0\1", "big")
    c = a.ctr(j0 + 1, data)
    s = _ghash(int.from_bytes(a.block(0), "big"), aad, c, (len(aad) * 8).to_bytes(8, "big") + (len(c) * 8).to_bytes(8, "big"))
    return c + (s ^ int.from_bytes(a.block(j0), "big")).to_bytes(16, "big")


def pack(key: str, obj, call: str, frm: str) -> str:
    raw, iv = base64.urlsafe_b64decode(key + "=" * (-len(key) % 4)), secrets.token_bytes(12)
    body = zlib.compress(json.dumps(obj, ensure_ascii=False).encode(), 9)
    return base64.urlsafe_b64encode(iv + gcm(raw, iv, body, f"gamm|{call}|{frm}".encode())).decode().rstrip("=")


def unpack(key: str, sealed: str, call: str, frm: str) -> dict:
    """Mührü açar; anahtar, arama kimliği ya da yön tutmazsa ValueError."""
    dec = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    raw = dec(sealed)
    if not 29 <= len(raw) <= 20_000:
        raise ValueError("bozuk mühür")
    iv, body, tag = raw[:12], raw[12:-16], raw[-16:]
    a, j0, aad = Aes(dec(key)), int.from_bytes(iv + b"\0\0\0\1", "big"), f"gamm|{call}|{frm}".encode()
    s = _ghash(int.from_bytes(a.block(0), "big"), aad, body, (len(aad) * 8).to_bytes(8, "big") + (len(body) * 8).to_bytes(8, "big"))
    if not hmac.compare_digest((s ^ int.from_bytes(a.block(j0), "big")).to_bytes(16, "big"), tag):
        raise ValueError("mühür tutmadı")
    d = zlib.decompressobj()
    out = json.loads(d.decompress(a.ctr(j0 + 1, body), 20_000))
    if not isinstance(out, dict):
        raise ValueError("bozuk içerik")
    return out
