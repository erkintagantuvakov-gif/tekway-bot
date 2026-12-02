"""TEK Auto Market - Railway serweri.
Su papkadaky faýllary (index.html, data.json, thumbs/, logos/, ...) hyzmat edýär.
Start command (Railway): python app/server.py

01.12.2026: /c/<kod> - her maşynyň aýratyn ssylkasy.
  Ssylka WhatsApp/Telegram-da paýlaşylanda şol maşynyň suraty we ady görünýär
  (Open Graph meta). Sahypa açylanda programma şol maşyny özi açýar.
"""
import gzip, html, http.server, json, os, re

PORT = int(os.environ.get("PORT", 8080))
ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("SITE_URL", "https://tekautomarket.com")
_cache = {"mt": None, "cars": {}}


def cars_by_code():
    p = os.path.join(ROOT, "data.json")
    try:
        mt = os.path.getmtime(p)
        if _cache["mt"] != mt:
            d = json.load(open(p, encoding="utf-8"))
            _cache["cars"] = {c.get("k"): dict(c, _date=d.get("date", "")) for c in d.get("cars", [])}
            _cache["mt"] = mt
    except Exception:
        pass
    return _cache["cars"]


def og_page(code):
    c = cars_by_code().get(code)
    if c:
        d = c.get("_date", "")
        dd = d[6:8] + "." + d[4:6] + "." + d[0:4] if len(d) == 8 else ""
        title = "%s %s %s · Dubaý auksion" % (c.get("y", ""), c.get("b", ""), c.get("m", ""))
        desc = "%s · %s %s · TEK Auto Market" % (c.get("a", ""), dd, c.get("t", ""))
        img = SITE + "/" + c["th"] if c.get("th") else SITE + "/icon-512.png"
    else:
        title = "TEK Auto Market · Dubaý auksion maşynlary"
        desc = "Dubaý we Şarja auksionlaryndaky maşynlar — her gün täzelenýär."
        img = SITE + "/icon-512.png"
    e = lambda s: html.escape(str(s), quote=True)
    meta = (
        '<base href="/">'
        '<meta property="og:type" content="website">'
        '<meta property="og:site_name" content="TEK Auto Market">'
        '<meta property="og:title" content="%s">'
        '<meta property="og:description" content="%s">'
        '<meta property="og:image" content="%s">'
        '<meta property="og:url" content="%s">'
        '<meta name="twitter:card" content="summary_large_image">'
        '<script>window.OPEN_CAR=%s;</script>'
    ) % (e(title), e(desc), e(img), e(SITE + "/c/" + code), json.dumps(code))
    page = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    page = re.sub(r"<title>.*?</title>", "<title>%s</title>" % e(title), page, count=1)
    page = re.sub(r'<meta property="og:[^>]*>\s*', "", page)  # umumy og-lary aýyr, täzesini goý
    return page.replace("</head>", meta + "</head>", 1).encode("utf-8")


# 02.12.2026 (Pawel): VIN / lot - diňe Erkin üçin (A wariant). app/.v şifrli, açar Railway-da TEK_VIN_KEY.
WA_NUM = "971522371195"
_vc = {"mt": None, "d": {}}


def _vkey():
    try:
        return bytes.fromhex(os.environ.get("TEK_VIN_KEY", "").strip())
    except Exception:
        return b""


def gizlin():
    p = os.path.join(ROOT, ".v")
    k = _vkey()
    if not k:
        return {}
    try:
        mt = os.path.getmtime(p)
        if _vc["mt"] != mt:
            import tek_sifr
            _vc["d"] = json.loads(tek_sifr.ac(k, open(p).read().strip()).decode("utf-8"))
            _vc["mt"] = mt
    except Exception:
        return {}
    return _vc["d"]


def admin_sahypa():
    g = gizlin()
    cars = g.get("cars", {})
    e = lambda s: html.escape(str(s if s is not None else ""), quote=True)
    rows = []
    for code, v in sorted(cars.items(), key=lambda kv: (str(kv[1].get("a")), int(kv[1].get("g") or 0))):
        vin = v.get("v") or ""
        link = ('<a href="%s" target="_blank" rel="noopener">saýt</a>' % e(v["u"])) if v.get("u") else ""
        rows.append("<tr><td>%s</td><td><b>%s %s %s</b><br><small>%s · sah. %s · %s AED</small></td>"
                    "<td class=v>%s<br><small>lot %s</small></td><td>%s<br><small>%s surat</small></td></tr>" % (
                        e(code), e(v.get("y")), e(v.get("b")), e(v.get("m")), e(v.get("a")), e(v.get("g")),
                        e(v.get("p")), e(vin), e(v.get("l")), link, e(v.get("n"))))
    return ("<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<meta name=robots content=noindex><title>TEK · VIN</title><style>"
            "body{font:14px system-ui;background:#0b0b0f;color:#eee;margin:0;padding:12px}"
            "input{width:100%;padding:12px;font-size:16px;border-radius:10px;border:1px solid #333;background:#16161d;color:#fff;box-sizing:border-box}"
            "table{width:100%;border-collapse:collapse;margin-top:10px}td{padding:8px 6px;border-bottom:1px solid #222;vertical-align:top}"
            "small{color:#999}.v{font-family:ui-monospace,monospace;font-size:13px;word-break:break-all}a{color:#f5b301}"
            "</style></head><body><h3 style=margin:4px 0 10px>VIN · @@D@@ · @@N@@ maşyn</h3>"
            "<input id=q placeholder='Kod, VIN-iň soňky sanlary, model...' autofocus>"
            "<table id=t>@@R@@</table><script>q.oninput=()=>{const s=q.value.toLowerCase().trim();"
            "for(const r of t.rows)r.style.display=!s||r.textContent.toLowerCase().includes(s)?'':'none'}</script>"
            "</body></html>").replace("@@D@@", e(g.get("date", ""))).replace("@@N@@", str(len(cars))).replace(
                "@@R@@", "".join(rows) or "<tr><td>Maglumat ýok</td></tr>")


# 02.12.2026 (Pawel): howpsuzlyk - brauzerlere goşmaça goragy aç
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com data:; "
       "img-src 'self' data: blob: https://raw.githubusercontent.com; "
       "connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")
GZ_TYPES = {".html": "text/html; charset=utf-8", ".json": "application/json", ".js": "text/javascript",
            ".css": "text/css", ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json"}
GIZLIN_YOL = re.compile(r"(^|/)(\.|__pycache__)|\.(py|pyc|bak|log|md|bat|txt)$", re.I)


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def list_directory(self, path):
        # papkanyň içindäki faýl sanawyny görkezme
        self.send_error(404, "Not found")
        return None

    def do_HEAD(self):
        if GIZLIN_YOL.search(self.path.split("?")[0]):
            self.send_error(404, "Not found")
            return
        return super().do_HEAD()

    def do_GET(self):
        path = self.path.split("?")[0]
        if GIZLIN_YOL.search(path):
            self.send_error(404, "Not found")
            return
        # 02.12: tekst faýllary gysyp iber (gzip) - TM-iň haýal internetinde 3-4 esse çalt
        if "gzip" in (self.headers.get("Accept-Encoding") or "") and not path.startswith("/c/"):
            fp = path if path != "/" else "/index.html"
            ext = os.path.splitext(fp)[1].lower()
            if ext in GZ_TYPES:
                full = os.path.normpath(os.path.join(ROOT, fp.lstrip("/")))
                if full.startswith(ROOT) and os.path.isfile(full):
                    body = gzip.compress(open(full, "rb").read(), 6)
                    self.send_response(200)
                    self.send_header("Content-Type", GZ_TYPES[ext])
                    self.send_header("Content-Encoding", "gzip")
                    self.send_header("Vary", "Accept-Encoding")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
        # 02.12: WhatsApp - müşderiniň habaryna VIN-iň soňky 6 belgisi goşulýar (VIN açyk JSON-da ýok)
        m = re.match(r"^/wa/([A-Za-z0-9_-]{3,24})/?$", path)
        if m:
            from urllib.parse import parse_qs, quote
            q = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            txt = (q.get("t") or [""])[0][:1500]
            v = gizlin().get("cars", {}).get(m.group(1)) or {}
            vin = (v.get("v") or "").replace("*", "")
            if len(vin) >= 6:
                txt += "\n🔎 VIN: …" + vin[-6:]
            self.send_response(302)
            self.send_header("Location", "https://wa.me/%s?text=%s" % (WA_NUM, quote(txt)))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        m = re.match(r"^/x/([0-9a-f]{20})/?$", path)
        if m:
            k = _vkey()
            import tek_sifr
            if not k or not __import__("hmac").compare_digest(m.group(1), tek_sifr.admin_yol(k)):
                self.send_error(404, "Not found")
                return
            body = admin_sahypa().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        m = re.match(r"^/c/([A-Za-z0-9_-]{3,24})/?$", path)
        if m:
            body = og_page(m.group(1))
            gz = "gzip" in (self.headers.get("Accept-Encoding") or "")
            if gz:
                body = gzip.compress(body, 6)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            if gz:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        return super().do_GET()

    def end_headers(self):
        p = self.path.split("?")[0]
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Strict-Transport-Security", "max-age=31536000")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", CSP)
        if p.startswith("/x/"):
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex")
        elif p.startswith(("/thumbs/", "/logos/", "/icon-")):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def guess_type(self, path):
        if str(path).endswith(".webmanifest"):
            return "application/manifest+json"
        if str(path).endswith(".webp"):
            return "image/webp"
        return super().guess_type(path)

    def log_message(self, *a):
        pass


print("TEK Auto Market serwer, port", PORT)
http.server.ThreadingHTTPServer(("", PORT), H).serve_forever()
