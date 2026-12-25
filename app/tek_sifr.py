# -*- coding: utf-8 -*-
"""TEK gizlin maglumat şifri (02.12.2026, Pawel).
VIN we lot nomerleri programmanyň açyk JSON-yna goşulmaýar (Erkin: A wariant).
app_railway_tazele.py olary şu açar bilen şifrläp app/.v faýla ýazýar; Railway serweri
TEK_VIN_KEY üýtgeýjisi bilen açýar. Açar GitHub-a GITMEÝÄR (Out/.tek_vin_key).
Diňe Python standart kitaphanasy: HMAC-SHA256 akym şifri + barlag belligi.
"""
import base64, hashlib, hmac, os


def _akym(key, nonce, n):
    out = bytearray()
    i = 0
    while len(out) < n:
        out += hmac.new(key, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest()
        i += 1
    return bytes(out[:n])


def sifrle(key, data):
    nonce = os.urandom(16)
    ct = bytes(a ^ b for a, b in zip(data, _akym(key, nonce, len(data))))
    tag = hmac.new(key, b"tag" + nonce + ct, hashlib.sha256).digest()[:16]
    return base64.b64encode(nonce + tag + ct).decode("ascii")


def ac(key, txt):
    raw = base64.b64decode(txt)
    nonce, tag, ct = raw[:16], raw[16:32], raw[32:]
    if not hmac.compare_digest(tag, hmac.new(key, b"tag" + nonce + ct, hashlib.sha256).digest()[:16]):
        raise ValueError("açar nädogry")
    return bytes(a ^ b for a, b in zip(ct, _akym(key, nonce, len(ct))))


def admin_yol(key):
    """Erkiniň gizlin sahypasynyň salgysy: /x/<şu>"""
    return hmac.new(key, b"tek-admin-vin", hashlib.sha256).hexdigest()[:20]
