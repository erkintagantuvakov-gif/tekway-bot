"""TEK Auto Market - Railway serweri.
Su papkadaky faýllary (index.html, data.json, thumbs/, logos/, ...) hyzmat edýär.
Start command (Railway): python app/server.py

01.12.2026: /c/<kod> - her maşynyň aýratyn ssylkasy.
  Ssylka WhatsApp/Telegram-da paýlaşylanda şol maşynyň suraty we ady görünýär
  (Open Graph meta). Sahypa açylanda programma şol maşyny özi açýar.
"""
import html, http.server, json, os, re

PORT = int(os.environ.get("PORT", 8080))
ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("SITE_URL", "https://tekautomarket.up.railway.app")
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


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def do_GET(self):
        path = self.path.split("?")[0]
        m = re.match(r"^/c/([A-Za-z0-9_-]{3,24})/?$", path)
        if m:
            body = og_page(m.group(1))
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        return super().do_GET()

    def end_headers(self):
        p = self.path.split("?")[0]
        if p.startswith(("/thumbs/", "/logos/", "/icon-")):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def guess_type(self, path):
        if str(path).endswith(".webmanifest"):
            return "application/manifest+json"
        return super().guess_type(path)

    def log_message(self, *a):
        pass


print("TEK Auto Market serwer, port", PORT)
http.server.ThreadingHTTPServer(("", PORT), H).serve_forever()
