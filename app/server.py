"""TEK Auto Market - Railway serweri.
Su papkadaky faýllary (index.html, data.json, thumbs/, logos/, ...) hyzmat edýär.
Start command (Railway): python app/server.py

01.12.2026: /c/<kod> - her maşynyň aýratyn ssylkasy.
  Ssylka WhatsApp/Telegram-da paýlaşylanda şol maşynyň suraty we ady görünýär
  (Open Graph meta). Sahypa açylanda programma şol maşyny özi açýar.
"""
import base64, gzip, hashlib, hmac, html, http.server, json, os, re, secrets, threading, time

PORT = int(os.environ.get("PORT", 8080))
ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.environ.get("SITE_URL", "https://tekautomarket.com")
_cache = {"mt": None, "cars": {}}


def cars_by_code():
    p = fs("data.json")
    try:
        mt = (p, os.path.getmtime(p))
        if _cache["mt"] != mt:
            d = json.load(open(p, encoding="utf-8"))
            _cache["cars"] = {c.get("k"): dict(c, _date=d.get("date", "")) for c in d.get("cars", [])}
            for c in d.get("cop") or []:          # 18.12: Dubaý Copart (öz auksion senesi bilen)
                _cache["cars"].setdefault(c.get("k"), dict(c, _date=c.get("d", "")))
            _cache["mt"] = mt
    except Exception:
        pass
    return _cache["cars"]


class _HeadOnly:
    """HEAD üçin: başlyklary geçirýär, bedeni taşlaýar (16.12.2026)."""
    def __init__(self, real):
        self.real, self.after_headers = real, False

    def write(self, b):
        if not self.after_headers:
            return self.real.write(b)
        return len(b)

    def flush(self):
        return self.real.flush()


def _m_car(code):
    """Dubaý bazarynyň görünýän maşyny (gizlin däl) ýa None."""
    try:
        return next((r for r in m_load() if r.get("code") == code and not r.get("hidden")), None)
    except Exception:
        return None


def og_page(code):
    c = cars_by_code().get(code)
    if c:
        d = c.get("_date", "")
        dd = d[6:8] + "." + d[4:6] + "." + d[0:4] if len(d) == 8 else ""
        title = "%s %s %s · %s" % (c.get("y", ""), c.get("b", ""), c.get("m", ""), "Dubaý Copart" if str(c.get("k", "")).startswith("C") else "Dubaý auksion")
        desc = "%s · %s %s · TEK Auto Market" % (c.get("a", ""), dd, c.get("t", ""))
        img = SITE + "/" + c["th"] if c.get("th") else SITE + "/icon-512.png"
    elif _m_car(code):
        # 16.12.2026 (Erkin): Dubaý bazarynyň maşyny (DXB-...) hem öz suraty bilen paýlaşylsyn
        r = _m_car(code)
        title = "%s %s %s · Maşyn bazary, Dubaý" % (r.get("y", ""), r.get("b", ""), r.get("m", ""))
        desc = " · ".join(x for x in [
            ("%s $" % format(r["usd"], ",")) if r.get("usd") else "",
            ("%s km" % format(r["km"], ",")) if r.get("km") else "",
            "TEK Auto Market"] if x)
        ph = [f for f in (r.get("photos") or []) if FNAME.match(str(f))]
        img = SITE + "/icon-512.png"
        if ph:
            # WhatsApp uly suratlary (~300 KB-dan uly) görkezmeýär - uly bolsa kiçi nusgasy
            big = os.path.join(MPH, ph[0])
            small = _tname(ph[0])
            use = ph[0] if (os.path.exists(big) and os.path.getsize(big) < 280000) or not os.path.exists(os.path.join(MPH, small)) else small
            img = SITE + "/m/" + use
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
        '<meta property="og:image:secure_url" content="%s">'
        '<meta property="og:url" content="%s">'
        '<meta name="twitter:card" content="summary_large_image">'
        '<script>window.OPEN_CAR=%s;</script>'
    ) % (e(title), e(desc), e(img), e(img), e(SITE + "/c/" + code), json.dumps(code))
    page = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    page = re.sub(r"<title>.*?</title>", "<title>%s</title>" % e(title), page, count=1)
    page = re.sub(r'<meta property="og:[^>]*>\s*', "", page)  # umumy og-lary aýyr, täzesini goý
    # 15.12.2026: og-lar <head>-iň BAŞYNA (charset-den soň). Öň </head>-iň öňündedi = 53 KB aşakda;
    # WhatsApp sahypanyň diňe başyny okaýar, şonuň üçin ssylkada surat çykmaýardy.
    return page.replace('<meta charset="utf-8">', '<meta charset="utf-8">' + meta, 1).encode("utf-8")


# 02.12.2026 (Pawel): VIN / lot - diňe Erkin üçin (A wariant). app/.v şifrli, açar Railway-da TEK_VIN_KEY.
WA_NUM = "971522371195"
_vc = {"mt": None, "d": {}}


def _vkey():
    try:
        return bytes.fromhex(os.environ.get("TEK_VIN_KEY", "").strip())
    except Exception:
        return b""


def gizlin():
    p = fs(".v")
    k = _vkey()
    if not k:
        return {}
    try:
        mt = (p, os.path.getmtime(p))
        if _vc["mt"] != mt:
            import tek_sifr
            _vc["d"] = json.loads(tek_sifr.ac(k, open(p).read().strip()).decode("utf-8"))
            _vc["mt"] = mt
    except Exception:
        return {}
    return _vc["d"]


# 16.12.2026 (Erkin): ýarym-awtomat surat. Auksion saýtynda ýok maşynlar üçin gijeki skript köne lotlardan
# 1-3 teklip tapýar (.v "t"). Admin "Hawa, şu" basanda şol lotyň suratlary surat_tassyk.json-a ýazylýar.
_tk_lock = threading.Lock()


def tk_path():
    return os.path.join(LIVE, "surat_tassyk.json")


def tk_load():
    gd = str(gizlin().get("date", ""))
    try:
        with open(tk_path(), encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        d = {}
    if str(d.get("date", "")) != gd:
        d = {"date": gd, "ok": {}, "no": []}
    d.setdefault("ok", {}); d.setdefault("no", [])
    return d


def tk_save(d):
    os.makedirs(LIVE, exist_ok=True)
    tmp = tk_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, tk_path())


def gz_car(code):
    """Maşynyň gizlin ýazgysy: woçerden (.v) ýa-da admin tassyklan teklip."""
    v = (gizlin().get("cars") or {}).get(code) or {}
    if v.get("ph"):
        return v
    return tk_load()["ok"].get(code) or v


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


# ======================= 02.12.2026: DUBAÝ BAZARY (Erkin goýýar, B wariant - diňe jemi baha) =======================
# Maglumat Railway diskinde: /data/market (tekway-bot serwisine volume). Disk ýok bolsa app/_market (redeploy-da pozulýar!).
MARKET_DIR = os.environ.get("MARKET_DIR") or ("/data/market" if os.path.isdir("/data") else os.path.join(ROOT, "_market"))
MPH = os.path.join(MARKET_DIR, "photos")
MJSON = os.path.join(MARKET_DIR, "market.json")
_mlock = threading.Lock()
_fails = {}
PUB_KEYS = ("code", "b", "m", "y", "engine", "spec", "trim", "drive", "gear", "fuel", "body", "paint", "airbag", "seen", "usd", "km", "color", "loc", "status", "note", "photos", "addedAt", "soldAt")
FNAME = re.compile(r"^[A-Za-z0-9_-]{8,40}\.(jpg|webp)$")


def m_persistent():
    return MARKET_DIR.startswith("/data")


def m_load():
    try:
        return json.load(open(MJSON, encoding="utf-8"))
    except Exception:
        return []


def m_save(lst):
    os.makedirs(MARKET_DIR, exist_ok=True)
    tmp = MJSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(lst, f, ensure_ascii=False)
    if os.path.exists(MJSON):
        try:
            os.replace(MJSON, MJSON + ".bak")
        except Exception:
            pass
    os.replace(tmp, MJSON)


_mvw = {"t": 0, "d": {}}


def m_public():
    out = []
    if time.time() - _mvw["t"] > 300:              # 10.12: görülen sany (30 gün), 5 min keş
        try:
            _mvw["d"] = s_kod_jemi(30)
        except Exception:
            pass
        _mvw["t"] = time.time()
    for r in m_load():
        if r.get("hidden"):
            continue
        x = {k: r.get(k) for k in PUB_KEYS if k in r}
        x["vin"] = (r.get("ic") or {}).get("vin") or ""   # 10.12 (Erkin): Dubaý bazarynyň VIN-i müşderä görünýär
        x["vw"] = (_mvw["d"].get(r.get("code")) or [0, 0])[0]
        x["loc"] = "🇦🇪 BAE"               # 09.12 (Erkin): takyk ýer diňe TEK-de, müşderä diňe ýurt
        ph = [f for f in (r.get("photos") or []) if FNAME.match(str(f))]
        x["photos"] = ["/m/" + f for f in ph]
        x["thumbs"] = ["/m/" + (_tname(f) if os.path.exists(os.path.join(MPH, _tname(f))) else f) for f in ph]
        out.append(x)
    return out


def _tname(f):
    b, e = os.path.splitext(f)
    return b + "_t" + e


def _rm_photo(f):
    for n in (f, _tname(f)):
        try:
            os.remove(os.path.join(MPH, n))
        except Exception:
            pass


def _akey():
    pw = os.environ.get("TEK_ADMIN_PASS", "")
    return hashlib.sha256(("tek-adm|" + pw).encode()).digest() if len(pw) >= 6 else b""


# ===== 03.12: ULANYJY HASAPLARY (Erkin rugsat berýär; özbaşdak açylýan hasaplar bu ýerde däl - agza.py) =====
# rollar: admin (doly), isgar (işgär), musderi (şahsy kabinet). VIN: admin ýa-da "vin": true.
UJSON = os.path.join("/data" if os.path.isdir("/data") else os.path.join(ROOT, "_market"), "users.json")
_ulock = threading.Lock()
SUPER = {"id": "0", "login": "admin", "name": "Admin", "role": "admin", "vin": True, "active": True, "tv": 0}
ROLES = ("admin", "isgar", "musderi")
LOGIN_RE = re.compile(r"^[A-Za-z0-9._@+-]{3,40}$")


def u_load():
    try:
        return json.load(open(UJSON, encoding="utf-8"))
    except Exception:
        return []


def u_save(lst):
    os.makedirs(os.path.dirname(UJSON), exist_ok=True)
    tmp = UJSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(lst, f, ensure_ascii=False)
    os.replace(tmp, UJSON)


# ===== 20.12: SOŇKY GIRIŞ / KABINET (diňe admin görýär) =====
# giris.json: {user_id: {login_ts, my_ts, my_cars, my_fak, my_err}}. users.json-a hiç zat ýazylmaýar. IP we parol ýazylmaýar.
GJSON = os.path.join(os.path.dirname(UJSON), "giris.json")
_glock = threading.Lock()


def g_load():
    try:
        d = json.load(open(GJSON, encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def g_yaz(uid, **kw):
    """Ýazyp bilmese-de giriş we kabinet işlemegini dowam edýär."""
    try:
        with _glock:
            d = g_load()
            d[uid] = dict(d.get(uid) or {}, **kw)
            os.makedirs(os.path.dirname(GJSON), exist_ok=True)
            tmp = GJSON + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(tmp, GJSON)
    except Exception as e:
        print("[giris] ýazylmady: %s" % e, flush=True)


def pw_hash(p):
    salt = secrets.token_bytes(16)
    return "pbkdf2$%s$%s" % (salt.hex(), hashlib.pbkdf2_hmac("sha256", p.encode(), salt, 200000).hex())


def pw_ok(p, stored):
    try:
        _, salt, h = stored.split("$")
        return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", str(p).encode(), bytes.fromhex(salt), 200000).hex(), h)
    except Exception:
        return False


def u_pub(u):
    return {k: u.get(k) for k in ("id", "login", "name", "phone", "role", "vin", "active", "created", "note", "mk", "vins", "muh")}


def tok_make(u=None):
    u = u or SUPER
    msg = "%s.%s.%s" % (u["id"], int(u.get("tv") or 0), int(time.time()) + 30 * 86400)
    return msg + "." + hmac.new(_akey(), msg.encode(), hashlib.sha256).hexdigest()[:32]


def tok_user(t):
    k = _akey()
    if not k or not t:
        return None
    try:
        parts = t.split(".")
        if len(parts) == 2:                       # köne admin tokeni (02.12)
            uid, tv, (exp, sig) = "0", "0", parts
            msg = exp
        else:
            uid, tv, exp, sig = parts
            msg = "%s.%s.%s" % (uid, tv, exp)
        if int(exp) < time.time() or not hmac.compare_digest(sig, hmac.new(k, msg.encode(), hashlib.sha256).hexdigest()[:32]):
            return None
    except Exception:
        return None
    if uid == "0":
        return SUPER
    u = next((x for x in u_load() if x.get("id") == uid), None)
    if not u or not u.get("active") or str(int(u.get("tv") or 0)) != tv:
        return None
    return u


def tok_ok(t):
    u = tok_user(t)
    return bool(u) and u.get("role") == "admin"


def tok_mkt(t):
    """09.12: Dubaý bazaryna maşyn goşup bilýänler - admin we işgär."""
    u = tok_user(t)
    return u if u and u.get("role") in ("admin", "isgar") else None


def can_vin(u):
    return bool(u) and (u.get("role") == "admin" or bool(u.get("vin")))


# ===== 06.12: MÜŞDERI TREKING (şahsy kabinet «Maşynlarym») =====
# Tapgyrlar: Caucasus kabinetinden (ýa admin el bilen). Töleg: Hüseýiniň muhasebe programmasyndan.
# Ulanyjyda: "mk" = muhasebe kart kodlary (120.01.xxx, 340.01.xxx), "vins" = maşynlarynyň VIN-leri.
TJSON = os.path.join(os.path.dirname(UJSON), "tracking.json")
_tlock = threading.RLock()   # 17.12: t_load hem bu gulpy alýar (migrasiýany ýazmak üçin)
# 16.12 (Erkin tassyklady): ABŞ ýoly 8 ädimden 6 ädime düşdi - müşderi üçin gysga we düşnükli.
# Köne ýazgylar t_load-da täze sanawa geçirilýär (TV2 belgisi), şonuň üçin tracking.json-y el bilen düzetmek gerek däl.
# 17.12 (Erkin tassyklady): ABŞ ýolunyň başyna 3 ädim - utuldy / tölendi / alyndy (jemi 8, TM ädimi diňe tm belgisi bilen).
YOLLAR = {
    "ABŞ": ["Auksionda utuldy", "Auksiona tölendi", "Auksiondan alyndy", "ABŞ portuna geldi", "Konteýnerde",
            "Deňizde", "Gruziýa geldi", "Türkmenistanda tabşyryldy"],
    "Dubaý": ["Auksionda alyndy", "Ussahanada", "Porta ugradyldy", "Ýolda", "Türkmenistana geldi", "Tabşyryldy"],
}
# 24.12 (Erkin): maşyn boýunça ýagdaý belgisi - diňe şu sanawdan (terjimesi app/index.html MY_YAG + RU sözlükde)
YAGDAY = ("", "yol_toleg")
_ABS_KONE = {0: 0, 1: 0, 2: 1, 3: 3, 4: 4, 5: 4, 6: 4, 7: 5}   # v1: köne 8 ädim -> 6 ädim (16.12)
_ABS_6_8 = lambda k: 0 if k == 0 else k + 2                       # v2: 6 ädim -> täze 8 ädim (17.12)
TV = 3
VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{11,17}$")
MK_RE = re.compile(r"^(120|340)\.\d{2}\.\d{3}$")
_mcache = {}


def _t_gec(r, f, keys):
    """tapgyr we seneler açarlaryny f bilen täze indekse geçirýär (seneler: şol ädime düşen iň soňky sene galýar)."""
    tp = int(r.get("tapgyr", 0))
    r["tapgyr"] = f(tp) if tp >= 0 else -1
    sen = {}
    for k, v in sorted((r.get("seneler") or {}).items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else -1):
        if str(k).isdigit() and int(k) in keys:
            sen[str(f(int(k)))] = v
    r["seneler"] = sen


def t_load():
    with _tlock:
        try:
            d = json.load(open(TJSON, encoding="utf-8"))
        except Exception:
            return {}
        n = 0
        for r in d.values():
            if r.get("v") == TV:
                continue
            if r.get("yol", "ABŞ") == "ABŞ":
                if r.get("v") not in (2,):                 # v ýok / v1: ilki 8 -> 6
                    _t_gec(r, lambda k: _ABS_KONE.get(k, 0), _ABS_KONE)
                _t_gec(r, _ABS_6_8, range(6))              # soň 6 -> täze 8
            r["v"] = TV
            n += 1
        if n:
            t_save(d)                                      # bir gezek: indiki okamalarda v == TV
            print("[track] migration v%d: %d records" % (TV, n), flush=True)
        return d


def t_save(d):
    os.makedirs(os.path.dirname(TJSON), exist_ok=True)
    tmp = TJSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, TJSON)


def t_clean(r, old):
    """Bir maşynyň treking ýazgysy. tapgyr = YOLLAR[yol] içindäki indeks (0...)."""
    old = old or {}
    yol = r.get("yol") if r.get("yol") in YOLLAR else old.get("yol", "ABŞ")
    try:
        tp = max(0, min(int(r.get("tapgyr", old.get("tapgyr", 0))), len(YOLLAR[yol]) - 1))
    except Exception:
        tp = 0
    sen = dict(old.get("seneler") or {}) if yol == old.get("yol", yol) else {}
    # 24.12 (Erkin): admin senäni boş iberse sene öçýär. "" belgi hökmünde saklanýar - şonuň üçin
    # şu günüň senesi goýulmaýar we Caucasus awto-täzelenmesi (track_sync) senäni yzyna getirmeýär.
    el = r.get("cesme") == "el"
    for k, v in (r.get("seneler") or {}).items():
        if not str(k).isdigit():
            continue
        if re.match(r"^\d{4}-\d{2}-\d{2}$", str(v or "")):
            if el or sen.get(str(k)) != "":
                sen[str(k)] = v
        elif el and v in ("", None):
            sen[str(k)] = ""
    if str(tp) not in sen:
        sen[str(tp)] = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 4 * 3600))
    sen = {k: v for k, v in sen.items() if int(k) <= tp}
    g = lambda k, n: str(r.get(k, old.get(k, "")) or "").strip()[:n]
    dt = lambda k: g(k, 10) if re.match(r"^\d{4}-\d{2}-\d{2}$", g(k, 10)) else ""
    def num(k):                                          # 26.12: ýol tölegi jemi / tölenen ($), boş bolsa 0
        try:
            return max(0.0, min(1e6, round(float(str(r.get(k, old.get(k, 0)) or 0).replace(",", ".").replace(" ", "")), 2)))
        except Exception:
            return 0.0
    # 16.12: «Maşynlarym» täze dizaýny - gämi, lot, ugraýan sene, Poti takmynan, suratlar (diňe admin goşýar)
    sur = r.get("suratlar", old.get("suratlar")) or []
    # 17.12 (Erkin): «suratlar bölümlere bölünmändir, hem az» - her surat haýsy tapgyrda düşürilendigi (tp)
    # bilen saklanýar, müşderi sahypasynda tapgyr boýunça toparlanýar. Çäk 12 -> 80 (bir auksionda 16+ surat bolýar).
    def _ptp(x):
        try:
            return max(-1, min(int(x.get("tp", -1)), len(YOLLAR[yol]) - 1))
        except Exception:
            return -1                                    # tp ýok -> «Beýleki suratlar»
    sur = [{"f": str(x.get("f", ""))[:60], "at": str(x.get("at", ""))[:80], "tp": _ptp(x)} for x in sur[:80]
           if isinstance(x, dict) and re.match(r"^[A-Za-z0-9_-]{8,40}\.(jpg|webp)$", str(x.get("f", "")))]
    return {"ady": g("ady", 80), "yol": yol, "tapgyr": tp, "seneler": sen,
            "konteyner": g("konteyner", 30), "gami": g("gami", 60), "lot": g("lot", 60),
            "ugrayar": dt("ugrayar"), "poti": dt("poti"), "poti_txt": g("poti_txt", 40),
            "yt": num("yt"), "ytt": num("ytt"),
            "suratlar": sur,
            "bellik": g("bellik", 300),
            # 17.12 (Erkin): «Türkmenistana özümiz äkidýäris» - diňe şu bolsa müşderi TM ädimini/Türkmenbaşyny görýär
            "tm": bool(r.get("tm", old.get("tm", False))),
            # 24.12 (Erkin): «Reeksport» ädimi (diňe görkezmek üçin, tapgyr indeksleri üýtgemeýär) we ýagdaý belgisi
            "rx": bool(r.get("rx", old.get("rx", False))),
            # 26.12 (Erkin): ABŞ → BAE ýoly (soňky ädim «BAE-e geldi», Gruziýa däl)
            "bae": bool(r.get("bae", old.get("bae", False))),
            "yagday": next((y for y in (r.get("yagday"), old.get("yagday")) if isinstance(y, str) and y in YAGDAY), ""),
            "cesme": str(r.get("cesme", old.get("cesme", "el")))[:20],
            "tazelenen": int(time.time() * 1000), "v": TV}


def muh_oka(kodlar):
    """Hüseýiniň programmasyndan müşderiniň tölegleri (60 sek keş)."""
    # 17.12 (Erkin): müşderi diňe öz 120 kartyny görýär - 340/üpjünçi maglumaty soralmaýar
    kodlar = [k for k in kodlar if MK_RE.match(k) and k.startswith("120.")]
    if not kodlar:
        return None
    key = ",".join(kodlar)
    c = _mcache.get(key)
    if c and time.time() - c[0] < 60:
        return c[1]
    url = os.environ.get("MUHASEBE_URL", "https://tek-muhasebe-production.up.railway.app").rstrip("/")
    ak = os.environ.get("APP_API_KEY", "")
    if len(ak) < 24:
        return {"err": "baglanyşyk sazlanmadyk"}
    try:
        import urllib.request
        from urllib.parse import quote
        rq = urllib.request.Request(url + "/api/app/musderi?kod=" + quote(key), headers={"X-App-Key": ak})
        d = json.loads(urllib.request.urlopen(rq, timeout=10).read().decode("utf-8"))
    except Exception as e:
        print("[muh] %s" % e, flush=True)
        return c[1] if c else {"err": "töleg maglumaty häzir açylmady"}
    _mcache[key] = (time.time(), d)
    return d


# ===== 18.12: BIR GAPY (Erkin: «hemme zat bir ýerde») =====
# Işgär tekautomarket.com-a bir gezek girýär. Kassa/Zakaz/Faktura basanda muhasebe programmasyna
# 60 sekuntlyk bir gezeklik açar bilen parolsyz geçýär (gol: APP_API_KEY, iki serwerde şol bir).
# Pul maglumaty muhasebede galýar; bu ýerde diňe gysga sanlar görkezilýär.
MUH_RE = re.compile(r"^[a-z0-9._-]{2,30}$")
MUH_YOL = {"zakaz": "/zakaz", "kassa": "/yazgy", "kassam": "/kassam", "faktura": "/faktura", "hasabat": "/"}
_pcache = {}


def muh_ady(u):
    if not u or u.get("role") not in ("admin", "isgar"):
        return ""
    if u.get("id") == "0":
        m = os.environ.get("MUH_ADMIN", "erkin").strip().lower()
    else:
        m = str(u.get("muh") or "").strip().lower()
    return m if MUH_RE.match(m) else ""


def muh_panel(ady):
    c = _pcache.get(ady)
    if c and time.time() - c[0] < 30:
        return c[1]
    url = os.environ.get("MUHASEBE_URL", "https://tek-muhasebe-production.up.railway.app").rstrip("/")
    ak = os.environ.get("APP_API_KEY", "")
    if len(ak) < 24:
        return {"ok": False, "err": "baglanyşyk sazlanmadyk"}
    try:
        import urllib.request
        from urllib.parse import quote
        rq = urllib.request.Request(url + "/api/app/panel?ady=" + quote(ady), headers={"X-App-Key": ak})
        d = json.loads(urllib.request.urlopen(rq, timeout=10).read().decode("utf-8"))
    except Exception as e:
        print("[muh panel] %s" % e, flush=True)
        return c[1] if c else {"ok": False, "err": "bugalteriýa häzir açylmady"}
    _pcache[ady] = (time.time(), d)
    return d


def muh_sso(ady, yol, panel):
    import base64
    ak = os.environ.get("APP_API_KEY", "")
    if len(ak) < 24:
        return ""
    pub = (os.environ.get("MUHASEBE_PUBLIC_URL") or os.environ.get("MUHASEBE_URL")
           or "https://tek-muhasebe-production.up.railway.app").rstrip("/")
    msg = "|".join([ady, yol, panel, str(int(time.time()) + 60), secrets.token_hex(12)])
    b = base64.urlsafe_b64encode(msg.encode()).decode().rstrip("=")
    return pub + "/sso?t=" + b + "." + hmac.new(ak.encode(), ("sso|" + b).encode(), hashlib.sha256).hexdigest()


# ===== 18.12: ZAKAZLAR (muhasebe-den göçürildi, Erkin: «pul bilen baglanyşyksyz zatlar TEK Auto-da») =====
import zakaz_tek as ZK
import hyzmat as HZ                           # 24.12: Hyzmatlar
import kontent as KP                          # 28.12: Kontent plany (diňe işgär/admin)
import agza as AG                             # 25.12: özbaşdak hasaplar (nomer / e-poçta), users.json-dan aýry
ZK_FAYL = re.compile(r"^z\d+_[0-9a-f]{16}\.(jpg|png|webp)$")


def zk_isgarler():
    r = [{"id": "0", "name": os.environ.get("ADMIN_ADY", "Erkin")}]
    for x in u_load():
        if x.get("role") in ("admin", "isgar") and x.get("active"):
            r.append({"id": x["id"], "name": x.get("name") or x.get("login")})
    return r


ZK.ISGARLER = zk_isgarler
try:
    ZK.gur()
except Exception as e:
    print("[zakaz] baza açylmady: %s" % e, flush=True)


def zk_u(a):
    return {"id": a.get("id"), "doly": (os.environ.get("ADMIN_ADY", "Erkin") if a.get("id") == "0" else (a.get("name") or a.get("login"))),
            "ady": a.get("login") or "admin"}


def zk_get(path, q, a):
    """GET /api/zk/... — diňe işgär/admin."""
    g = lambda k, d="": (q.get(k) or [d])[0]
    uid = a.get("id")
    if path == "/api/zk/meta":
        return {"tapgyr": ZK.TAPGYR, "sonky": ZK.SONKY, "garas": ZK.GARASYLYAR, "ikon": ZK.IKON, "isleg_at": ZK.ISLEG_AT,
                "etmeli": ZK.ETMELI, "kanallar": ZK.kanallar(), "adamlar": ZK.adamlar(), "musderiler": ZK.onki_musderiler(),
                "men": "u:%s" % uid, "admin": a.get("role") == "admin", "ru": ZK.RU}
    if path == "/api/zk/list":
        gg, ara = g("g", "acyk"), g("ara")[:60]
        out = {"g": gg, "garas": [], "yapyk": []}
        if gg == "hemme":
            L = ZK.sanaw(ara=ara, yapyk_hem=True)
            L.sort(key=lambda z: z["yapyk"])
        elif gg == "men":
            L = ZK.acyklar(jogapkar_id=uid, ara=ara)
        elif gg in ZK.GORNUS:
            L = [z for z in ZK.sanaw(gornus=gg, ara=ara)]
            out["yapyk"] = ZK.yapylanlar(gg)
        else:
            out["g"] = "acyk"
            L = ZK.acyklar(ara=ara)
            out["garas"] = sorted([z for z in ZK.sanaw(ara=ara) if z["garas"]], key=lambda z: -z["gun"])
        out["liste"] = L
        out["sany"] = {"acyk": len(ZK.acyklar()), "men": ZK.sanlar(uid)}
        return out
    if path == "/api/zk/one":
        try:
            z, t = ZK.al(int(g("id", "0")))
        except ValueError:
            z, t = None, []
        if not z:
            return None
        return {"z": z, "taryh": t}
    return None


def zk_post(path, b, a, raw=b"", ctype=""):
    u = zk_u(a)
    adm = a.get("role") == "admin"
    ii = lambda k: int(b.get(k) or 0)
    if path == "/api/zk/new":
        return {"id": ZK.doret(b, u)}
    if path == "/api/zk/edit":
        ZK.duzelt(ii("id"), b, u); return {"id": ii("id")}
    if path == "/api/zk/tapgyr":
        ZK.tapgyr_uytget(ii("id"), str(b.get("taze") or ""), u); return {"id": ii("id")}
    if path == "/api/zk/bellik":
        ZK.bellik_gos(ii("id"), str(b.get("tekst") or ""), u); return {"id": ii("id")}
    if path == "/api/zk/setir":
        ZK.setir_gos(ii("id"), str(b.get("tekst") or ""), u); return {"id": ii("id")}
    if path == "/api/zk/setir_belle":
        zid, ok = ZK.setir_belle(ii("sid"), u); return {"id": zid, "ok": ok}
    if path == "/api/zk/setir_edit":
        return {"id": ZK.setir_duzelt(ii("sid"), b, u)}
    if path == "/api/zk/setir_poz":
        return {"id": ZK.setir_poz(ii("sid"), u)}
    if path == "/api/zk/surat":
        ZK.surat_gos(ii("id"), raw, ctype, u); return {"id": ii("id")}
    if path == "/api/zk/surat_poz":
        return {"id": ZK.surat_poz(ii("sid"), u, adm)}
    if not adm:
        raise PermissionError("Bu diňe admin üçin")
    if path == "/api/zk/poz":
        ZK.poz(ii("id"), u); return {"ok": 1}
    if path == "/api/zk/kanal":
        ZK.kanal_gos(str(b.get("ady") or ""), bool(b.get("arkaly")), u); return {"kanallar": ZK.kanallar()}
    if path == "/api/zk/kanal_amal":
        ZK.kanal_uytget(ii("kid"), str(b.get("amal") or ""), u); return {"kanallar": ZK.kanallar()}
    if path == "/api/zk/import":
        return zk_import(bool(b.get("force")))
    return None


def zk_import(force=False):
    """Muhasebe-däki ähli zakazlary (suratlary bilen) şu ýere göçürýär. Bir gezeklik."""
    if not force and not ZK.bos_mu():
        raise ValueError("Bu ýerde eýýäm zakaz bar — gaýtadan göçürmek üçin force")
    url = os.environ.get("MUHASEBE_URL", "https://tek-muhasebe-production.up.railway.app").rstrip("/")
    ak = os.environ.get("APP_API_KEY", "")
    if len(ak) < 24:
        raise ValueError("baglanyşyk sazlanmadyk")
    import urllib.request

    def al(p):
        return urllib.request.urlopen(urllib.request.Request(url + p, headers={"X-App-Key": ak}), timeout=60).read()
    d = json.loads(al("/api/app/zakaz_export").decode("utf-8"))
    madm = os.environ.get("MUH_ADMIN", "erkin").strip().lower()
    bag = {str(x.get("muh") or "").lower(): x["id"] for x in u_load()
           if x.get("muh") and x.get("role") in ("admin", "isgar")}

    def ul_acar(ady):
        ady = (ady or "").lower()
        return "0" if ady == madm else bag.get(ady)

    def surat(sid):
        try:
            return al("/api/app/zakaz_surat/%d" % int(sid))
        except Exception as e:
            print("[zakaz import] surat %s: %s" % (sid, e), flush=True)
            return None
    n = ZK.import_et(d, surat, ul_acar)
    print("[zakaz import] %s" % n, flush=True)
    return {"ok": 1, "n": n}


def my_data(u):
    tr = t_load()
    cars = []
    for v in u.get("vins") or []:
        t = tr.get(v) or {}
        # 16.12: müşderi öz maşynynyň doly VIN-ini görýär (Ýük maglumaty bölümi)
        cars.append({"vin": v, "vin6": v[-6:], "ady": t.get("ady", ""), "yol": t.get("yol", "ABŞ"),
                     "tapgyr": t.get("tapgyr", -1), "seneler": t.get("seneler", {}),
                     "konteyner": t.get("konteyner", ""), "gami": t.get("gami", ""), "lot": t.get("lot", ""),
                     "ugrayar": t.get("ugrayar", ""), "poti": t.get("poti", ""), "poti_txt": t.get("poti_txt", ""),
                     "yt": t.get("yt", 0), "ytt": t.get("ytt", 0),
                     "suratlar": [dict(x, f="/m/" + x["f"], tp=x.get("tp", -1)) for x in t.get("suratlar") or []],
                     "bellik": t.get("bellik", ""), "tm": bool(t.get("tm")),
                     "rx": bool(t.get("rx")), "bae": bool(t.get("bae")), "yagday": t.get("yagday", ""),
                     "tazelenen": t.get("tazelenen", 0)})
    pay = _pay_musderi(muh_oka(u.get("mk") or []), [c["vin"] for c in cars])
    return {"cars": cars, "pay": pay, "yollar": YOLLAR}


def _pay_musderi(p, vins):
    """17.12 (Erkin): müşderä diňe TEK-iň oňa beren hasap-fakturalary we öz tölegi gidýär.
    Üpjünçi (Caucasus, auksion...) tölegleri, galyndylary, hasap kodlary we atlary gitmeýär.
    20.12: diňe müşderiniň öz maşynynyň VIN-i bilen gabat gelýän faktura gidýär; VIN-siz faktura gitmeýär."""
    if not p:
        return p
    if p.get("err"):
        return {"err": p["err"]}
    fs = []
    for f in p.get("fakturalar") or []:
        if not f.get("vin") or f["vin"] not in vins:
            continue
        d = {k: f.get(k) for k in ("no", "sene", "jemi", "tolenen", "tolenen_sene", "vin")}
        d["setirler"] = [{"at": str(x.get("at") or ""), "summa": x.get("summa")} for x in f.get("setirler") or []]
        fs.append(d)
    return {"ok": True, "fakturalar": fs}


def m_clean(r, old):
    """Gelen ýazgyny barla we arassala."""
    s = lambda v, n=120: str(v if v is not None else "").strip()[:n]
    num = lambda v: int(re.sub(r"[^0-9]", "", str(v or "")) or 0)
    photos = [f for f in (r.get("photos") or []) if FNAME.match(str(f)) and os.path.exists(os.path.join(MPH, f))][:10]
    st = s(r.get("status"), 20) or "Satuwda"
    rec = {"code": s(r.get("code"), 20), "b": s(r.get("b"), 40), "m": s(r.get("m"), 60), "y": num(r.get("y")),
           "engine": s(r.get("engine"), 10), "spec": s(r.get("spec"), 30), "trim": s(r.get("trim"), 60),
           "drive": s(r.get("drive"), 30), "gear": s(r.get("gear"), 30), "fuel": s(r.get("fuel"), 30), "body": s(r.get("body"), 30),
           "paint": s(r.get("paint"), 40), "airbag": s(r.get("airbag"), 30), "seen": s(r.get("seen"), 40), "usd": num(r.get("usd")), "km": num(r.get("km")),
           "color": s(r.get("color"), 30), "loc": s(r.get("loc"), 60), "status": st, "note": s(r.get("note"), 600),
           "photos": photos, "hidden": bool(r.get("hidden")),
           "by": s((old or {}).get("by") or r.get("by"), 60),
           "addedAt": (old or {}).get("addedAt") or int(time.time() * 1000),
           "soldAt": ((old or {}).get("soldAt") or int(time.time() * 1000)) if st == "Satyldy" else None,
           # diňe Erkin görýär - müşderä GITMEÝÄR
           "ic": {"satyjy": s((r.get("ic") or {}).get("satyjy"), 120), "baha": num((r.get("ic") or {}).get("baha")),
                  "bellik": s((r.get("ic") or {}).get("bellik"), 600),
                  "vin": re.sub(r"[^A-Z0-9]", "", s((r.get("ic") or {}).get("vin"), 30).upper())[:17],
                  "map": (lambda u: u if re.match(r"^https://[^\s\"'<>]+$", u) else "")(s((r.get("ic") or {}).get("map"), 300))}}
    return rec


# ===== 03.12: STATISTIKA - öz serwerimizde ýönekeý sanaýjy (daşky hyzmat ýok) =====
SDIR = os.path.join("/data" if os.path.isdir("/data") else os.path.join(ROOT, "_market"), "stats")
_slock = threading.Lock()
_sday = {"d": None, "v": None, "dirty": False}
ID_RE = re.compile(r"^[a-z0-9]{8,24}$")


def _dub_day(t=None):
    return time.strftime("%Y%m%d", time.gmtime((t or time.time()) + 4 * 3600))


def _s_bos():
    return {"ids": {}, "opens": 0, "views": {}, "wa": {}, "wag": 0, "lab": {}, "lang": {}, "users": {}}


def _s_get():
    """Şu günüň (Dubaý) ýazgysy; _slock içinde çagyrmaly."""
    day = _dub_day()
    if _sday["d"] != day:
        _s_flush()
        try:
            v = json.load(open(os.path.join(SDIR, day + ".json"), encoding="utf-8"))
        except Exception:
            v = _s_bos()
        for k, dv in _s_bos().items():
            v.setdefault(k, dv)
        _sday.update({"d": day, "v": v, "dirty": False})
    return _sday["v"]


def _s_flush():
    if _sday["v"] is None or not _sday["dirty"]:
        return
    try:
        os.makedirs(SDIR, exist_ok=True)
        fn = os.path.join(SDIR, _sday["d"] + ".json")
        with open(fn + ".tmp", "w", encoding="utf-8") as f:
            json.dump(_sday["v"], f, ensure_ascii=False)
        os.replace(fn + ".tmp", fn)
        _sday["dirty"] = False
    except Exception:
        pass


def s_ev(e, did="", code="", pwa=False, lang="", user=None):
    with _slock:
        v = _s_get()
        if e == "open":
            v["opens"] += 1
            if ID_RE.match(did or "") and len(v["ids"]) < 100000:
                v["ids"][did] = 2 if pwa else max(1, v["ids"].get(did, 0))
            if lang in ("tm", "ru", "en"):
                v["lang"][lang] = v["lang"].get(lang, 0) + 1
            if user and user.get("id") != "0":
                v["users"][user.get("login", "?")] = int(time.time())
        elif e in ("view", "wa") and re.match(r"^[A-Za-z0-9_-]{3,24}$", code or "") and len(v[e if e == "wa" else "views"]) < 5000:
            d = v["wa"] if e == "wa" else v["views"]
            d[code] = d.get(code, 0) + 1
            # 06.12 (Erkin, ölçeg): suratly / suratsyz maşynlar boýunça aýratyn sana (öň-soň deňeşdirmek üçin)
            try:
                cc = cars_by_code().get(code) or {}
                sk = ("wa_" if e == "wa" else "vw_") + ("s" if int(cc.get("xn") or 0) > 1 else "n")
                v[sk] = v.get(sk, 0) + 1
            except Exception:
                pass
            if code not in v["lab"]:
                c = cars_by_code().get(code)
                if c:
                    v["lab"][code] = "%s %s %s" % (c.get("y", ""), c.get("b", ""), c.get("m", ""))
        elif e == "wag":
            v["wag"] += 1
        elif e in ("is", "iy", "ii", "ib"):
            v["inst"][e] = v["inst"].get(e, 0) + 1
        _sday["dirty"] = True


def s_kod_jemi(days=30):
    """09.12: Dubaý bazary - her maşyn kody boýunça soňky günlerde näçe gezek açyldy / WhatsApp basyldy."""
    with _slock:
        _s_get()
        _s_flush()
    out = {}
    try:
        fl = sorted(f for f in os.listdir(SDIR) if re.match(r"^\d{8}\.json$", f))[-days:]
    except Exception:
        fl = []
    for f in fl:
        try:
            v = json.load(open(os.path.join(SDIR, f), encoding="utf-8"))
        except Exception:
            continue
        for i, k in ((0, "views"), (1, "wa")):
            for c, n in (v.get(k) or {}).items():
                if c.startswith("DXB"):
                    out.setdefault(c, [0, 0])[i] += n
    return out


def s_ozet():
    with _slock:
        _s_get()
        _s_flush()
        cur = _sday["d"]
    days = []
    try:
        fl = sorted(f for f in os.listdir(SDIR) if re.match(r"^\d{8}\.json$", f))[-14:]
    except Exception:
        fl = []
    week = set()
    for f in fl:
        try:
            v = json.load(open(os.path.join(SDIR, f), encoding="utf-8"))
        except Exception:
            continue
        ids = v.get("ids", {})
        if f >= sorted(fl)[-7:][0]:
            week |= set(ids)
        top = lambda d: sorted(([k, n, v.get("lab", {}).get(k, k)] for k, n in d.items()), key=lambda x: -x[1])[:10]
        days.append({"d": f[:8], "uv": len(ids), "pwa": sum(1 for x in ids.values() if x == 2), "opens": v.get("opens", 0),
                     "views": sum(v.get("views", {}).values()), "wa": sum(v.get("wa", {}).values()) + v.get("wag", 0),
                     "lang": v.get("lang", {}), "users": v.get("users", {}), "inst": v.get("inst", {}),
                     "wa_s": v.get("wa_s", 0), "wa_n": v.get("wa_n", 0), "vw_s": v.get("vw_s", 0), "vw_n": v.get("vw_n", 0),
                     "topv": top(v.get("views", {})) if f[:8] == cur else [], "topw": top(v.get("wa", {})) if f[:8] == cur else []})
    return {"days": days[::-1], "week_uv": len(week)}


# ===== 03.12: WOÇER GÖZEGÇILIGI - woçer (Windows) her 5 minutda /api/hb çagyrýar; dymsa Erkine Telegram habary =====
HB = os.path.join("/data" if os.path.isdir("/data") else os.path.join(ROOT, "_market"), "hb.json")
HB_MIN = 45
TG_ADMIN = os.environ.get("TEK_TG_ADMIN", "8997411258")


def hb_oka():
    try:
        return json.load(open(HB))
    except Exception:
        return {}


def hb_sakla(d):
    try:
        os.makedirs(os.path.dirname(HB), exist_ok=True)
        json.dump(d, open(HB, "w"))
    except Exception:
        pass


def hb_yaz():
    d = hb_oka()
    was = d.get("alert")
    ilkinji = not d.get("t")
    d.update({"t": time.time(), "alert": 0})
    hb_sakla(d)
    if ilkinji:
        tg("✅ Woçer gözegçiligi işe başlady. Woçer %d minut dymsa, şu ýere habar geler." % HB_MIN)
    if was:
        tg("✅ Woçer ýene işleýär.")


def tg(text):
    tok = os.environ.get("BOT_TOKEN", "")
    if not tok:
        return False
    try:
        import urllib.request, urllib.parse
        data = urllib.parse.urlencode({"chat_id": TG_ADMIN, "text": text}).encode()
        urllib.request.urlopen("https://api.telegram.org/bot%s/sendMessage" % tok, data=data, timeout=15).read()
        return True
    except Exception:
        return False


def tg_fayl(name, blob, caption):
    tok = os.environ.get("BOT_TOKEN", "")
    if not tok:
        return False
    try:
        import urllib.request
        bd = "----tek" + secrets.token_hex(8)
        parts = []
        for k, v in (("chat_id", TG_ADMIN), ("caption", caption)):
            parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (bd, k, v)).encode("utf-8"))
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"document\"; filename=\"%s\"\r\n"
                      "Content-Type: application/zip\r\n\r\n" % (bd, name)).encode("utf-8") + blob + b"\r\n")
        parts.append(("--%s--\r\n" % bd).encode())
        req = urllib.request.Request("https://api.telegram.org/bot%s/sendDocument" % tok, data=b"".join(parts),
                                     headers={"Content-Type": "multipart/form-data; boundary=" + bd})
        urllib.request.urlopen(req, timeout=30).read()
        return True
    except Exception:
        return False


def atiyaclyk(d, today):
    """Günde bir gezek (04:00 Dubaý): ulanyjylar + Dubaý bazary üýtgän bolsa Erkine Telegram-a zip iberýär."""
    import io, zipfile
    fl = [f for f in (UJSON, MJSON, os.path.join(os.path.dirname(UJSON), "tracking.json")) if os.path.isfile(f)]
    if not fl:
        return
    h = hashlib.sha256(b"".join(open(f, "rb").read() for f in fl)).hexdigest()
    if d.get("bkh") == h:
        return
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in fl:
            z.write(f, os.path.basename(f))
    if tg_fayl("tek_atiyaclyk_%s.zip" % today, buf.getvalue(), "🗄 TEK ätiýaçlyk nusga %s (ulanyjylar + Dubaý bazary). Saklap goýuň." % today):
        d = hb_oka(); d["bkh"] = h; hb_sakla(d)


def gozegci():
    while True:
        time.sleep(300)
        try:
            d = hb_oka()
            now = time.time()
            if d.get("t") and not d.get("alert") and now - d["t"] > HB_MIN * 60:
                if tg("⚠️ Woçer %d minut bäri jogap bermeýär. Kompýuteri barlaň: açykmy, internet barmy, "
                      "WATCHER_GAYTADAN.bat basyň. Woçer işlemese programma täze maşynlar gelmeýär." % int((now - d["t"]) / 60)):
                    d["alert"] = 1
                    hb_sakla(d)
            # sagat 03:00–03:59 (Dubaý): şu günki kataloglar serwere gelmedik bolsa
            dub = time.gmtime(now + 4 * 3600)
            today = time.strftime("%Y%m%d", dub)
            if dub.tm_hour == 3 and d.get("nodata") != today:
                cur = _jdate(fs("data.json"))
                if cur and cur < today:
                    if tg("⚠️ Sagat 03:00 — şu günki kataloglar programma gelmedi (soňky sene: %s). Woçeri barlaň." % cur):
                        d = hb_oka(); d["nodata"] = today; hb_sakla(d)
            if dub.tm_hour == 4 and d.get("bkd") != today:
                d = hb_oka(); d["bkd"] = today; hb_sakla(d)
                atiyaclyk(d, today)
        except Exception:
            pass


# ===== 06.12.2026 (Pawel): GitHub-syz maglumat - woçer data.json, .v, thumbs, car_images we
# cars_database.json-y göni şu serwere ýükleýär (/api/up). Railway diskinde /data/live saklanýar.
# Live data.json senesi repo-dakydan köne däl bolsa - live ulanylýar, ýogsa repo (deploý) nusgasy.
LIVE = os.path.join("/data" if os.path.isdir("/data") else os.path.join(ROOT, "_market"), "live")
LIVE_OK = re.compile(r"^(data\.json|\.v|cars_database\.json|thumbs/[A-Za-z0-9_.-]{3,60}\.(jpg|webp)"
                     r"|car_images/\d{8}/[A-Za-z0-9_.()-]{1,160}\.(jpg|jpeg))$")
_lv = {"t": 0.0, "use": False}
_uplock = threading.Lock()


def _jdate(p):
    try:
        with open(p, encoding="utf-8") as f:
            return str(json.load(f).get("date", ""))
    except Exception:
        return ""


def live_use():
    now = time.time()
    if now - _lv["t"] > 20:
        ld = _jdate(os.path.join(LIVE, "data.json"))
        rd = _jdate(os.path.join(ROOT, "data.json"))
        _lv["use"] = bool(ld) and ld >= rd
        _lv["t"] = now
    return _lv["use"]


def fs(rel):
    """rel: 'data.json', '.v', 'thumbs/x.jpg', 'car_images/YYYYMMDD/x.jpg' -> doly ýol (live ýa repo)."""
    rel = rel.lstrip("/")
    if live_use():
        lp = os.path.normpath(os.path.join(LIVE, rel))
        if lp.startswith(LIVE + os.sep) and os.path.isfile(lp):
            return lp
    if rel.startswith("car_images/"):
        return os.path.normpath(os.path.join(ROOT, "..", rel))
    if rel == "cars_database.json":
        return os.path.normpath(os.path.join(ROOT, "..", rel))
    return os.path.normpath(os.path.join(ROOT, rel))


def up_key(k):
    v = _vkey()
    return bool(v) and hmac.compare_digest(str(k or ""), hmac.new(v, b"tek-up", hashlib.sha256).hexdigest()[:32])


def bot_key(k):
    t = os.environ.get("BOT_TOKEN", "").encode()
    return bool(t) and hmac.compare_digest(str(k or ""), hmac.new(t, b"tek-live", hashlib.sha256).hexdigest()[:32])


def up_dogry(rel, body, force=False):
    """Ýüklenen faýly barla. Ýalňyş bolsa sebäbini gaýtar."""
    if rel in ("data.json", "cars_database.json"):
        try:
            d = json.loads(body.decode("utf-8"))
        except Exception:
            return "JSON däl"
        cars = d.get("cars") if rel == "data.json" else d
        if not isinstance(cars, list) or not cars:
            return "baza boş"
        if rel == "data.json" and not force:
            cur_p = os.path.join(LIVE, rel)
            cd = _jdate(cur_p)
            nd = str(d.get("date", ""))
            if cd and nd < cd:
                return "köne sene %s < %s" % (nd, cd)
            if cd and nd == cd:
                try:
                    n0 = len(json.load(open(cur_p, encoding="utf-8")).get("cars", []))
                except Exception:
                    n0 = 0
                if n0 and len(cars) < n0 * 0.5:
                    return "maşyn az: %d < %d/2" % (len(cars), n0)
    elif rel.endswith((".jpg", ".jpeg")):
        if body[:3] != b"\xff\xd8\xff":
            return "jpg däl"
    elif rel.endswith(".webp"):
        if body[:4] != b"RIFF" or body[8:12] != b"WEBP":
            return "webp däl"
    return ""


def live_arassala():
    """Diskde diňe gerekli suratlar galsyn: car_images soňky 3 gün, thumbs - data.json-daky + 2 günden täze."""
    try:
        cid = os.path.join(LIVE, "car_images")
        if os.path.isdir(cid):
            days = sorted(x for x in os.listdir(cid) if re.match(r"^\d{8}$", x))
            for x in days[:-3]:
                dp = os.path.join(cid, x)
                for f in os.listdir(dp):
                    try:
                        os.remove(os.path.join(dp, f))
                    except Exception:
                        pass
                try:
                    os.rmdir(dp)
                except Exception:
                    pass
        td = os.path.join(LIVE, "thumbs")
        if os.path.isdir(td):
            try:
                d = json.load(open(os.path.join(LIVE, "data.json"), encoding="utf-8"))
            except Exception:
                return
            gerek = set()
            for c in d.get("cars", []) + (d.get("cop") or []):
                for kk in ("th", "tw"):
                    if c.get(kk):
                        gerek.add(os.path.basename(c[kk]))
                for x in c.get("x") or []:
                    gerek.add(os.path.basename(x))
            now = time.time()
            for f in os.listdir(td):
                fp = os.path.join(td, f)
                if f not in gerek and now - os.path.getmtime(fp) > 2 * 86400:
                    try:
                        os.remove(fp)
                    except Exception:
                        pass
    except Exception:
        pass


def live_have(sub):
    """Woçer üçin: diskde eýýäm bar faýllar (at: ölçeg) - diňe täzesini ibersin."""
    if not re.match(r"^(thumbs|car_images/\d{8})$", sub or ""):
        return {}
    dp = os.path.join(LIVE, sub)
    if not os.path.isdir(dp):
        return {}
    out = {}
    for f in os.listdir(dp):
        try:
            out[f] = os.path.getsize(os.path.join(dp, f))
        except Exception:
            pass
    return out


# 03.12: auksion maşynlarynyň ÄHLI suratlary - çeşmeden alyp Railway diskinde keşlenýär (/p/<kod>/<i>)
PCACHE = "/data/pcache" if os.path.isdir("/data") else os.path.join(ROOT, "_market", "pcache")
_plock = {}
_plock_g = threading.Lock()


def _pcache_arassala(keep):
    try:
        for d in os.listdir(PCACHE):
            if d not in keep:
                p = os.path.join(PCACHE, d)
                for f in os.listdir(p):
                    try:
                        os.remove(os.path.join(p, f))
                    except Exception:
                        pass
                try:
                    os.rmdir(p)
                except Exception:
                    pass
    except Exception:
        pass


def kici_surat(code, i, big):
    """06.12: /p/<kod>/<i>s.jpg - katalog kartynda görkezmek üçin 480px nusga (TM interneti üçin ýeňil)."""
    g = gizlin()
    day = re.sub(r"[^0-9]", "", str(g.get("date", ""))) or "x"
    fn = os.path.join(PCACHE, day, "%s-%ds.jpg" % (code, i))
    if os.path.isfile(fn):
        return open(fn, "rb").read()
    try:
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(big)).convert("RGB")
        im.thumbnail((480, 480))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=72, optimize=True, progressive=True)
        body = buf.getvalue()
    except Exception:
        return big
    try:
        tmp = fn + ".tmp"
        with open(tmp, "wb") as f:
            f.write(body)
        os.replace(tmp, fn)
    except Exception:
        pass
    return body


def proksi_surat(code, i, j=None):
    g = gizlin()
    if j is None:
        v = gz_car(code)
    else:                                   # 16.12: teklip (köne lot) suraty - /p/<kod>/t<j>/<i>.jpg
        c = (((g.get("t") or {}).get(code) or {}).get("c") or [])
        v = c[j] if 0 <= j < len(c) else {}
    ph = v.get("ph") or []
    if not (0 <= i < len(ph)):
        return None
    day = re.sub(r"[^0-9]", "", str(g.get("date", ""))) or "x"
    d = os.path.join(PCACHE, day)
    fn = os.path.join(d, ("%s-%d.jpg" % (code, i)) if j is None else ("%s-t%d-%d.jpg" % (code, j, i)))
    if os.path.isfile(fn):
        return open(fn, "rb").read()
    with _plock_g:
        lk = _plock.setdefault(fn, threading.Lock())
    with lk:
        if os.path.isfile(fn):
            return open(fn, "rb").read()
        import urllib.request
        req = urllib.request.Request(ph[i], headers={"User-Agent": "Mozilla/5.0 TEK-Auto-Market"})
        raw = urllib.request.urlopen(req, timeout=20).read(10 * 1024 * 1024)
        body = raw
        try:
            from PIL import Image
            import io
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            im.thumbnail((1280, 1280))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=78, optimize=True, progressive=True)
            body = buf.getvalue()
        except Exception:
            if raw[:3] != b"\xff\xd8\xff":
                return None
        if not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
            # täze gün - öňki 1 günden köne keşi poz
            keep = sorted(os.listdir(PCACHE))[-2:]
            _pcache_arassala(set(keep) | {day})
        tmp = fn + ".tmp"
        with open(tmp, "wb") as f:
            f.write(body)
        os.replace(tmp, fn)
        return body


def m_next_code(lst):
    n = 0
    for x in lst:
        mm = re.match(r"DXB-(\d+)$", x.get("code") or "")
        if mm:
            n = max(n, int(mm.group(1)))
    return "DXB-%03d" % (n + 1)


# 02.12.2026 (Pawel): howpsuzlyk - brauzerlere goşmaça goragy aç
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
       "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com data:; "
       "img-src 'self' data: blob: https://raw.githubusercontent.com; "
       "connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")
GZ_TYPES = {".html": "text/html; charset=utf-8", ".json": "application/json", ".js": "text/javascript",
            ".css": "text/css", ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json"}
GIZLIN_YOL = re.compile(r"(^|/)(\.|__pycache__|_market)|\.(py|pyc|bak|log|md|bat|txt)$", re.I)


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def translate_path(self, path):
        p = path.split("?", 1)[0].split("#", 1)[0]
        from urllib.parse import unquote
        p = unquote(p)
        if p == "/data.json" or re.match(r"^/thumbs/[A-Za-z0-9_.-]+$", p):
            return fs(p)
        return super().translate_path(path)

    def list_directory(self, path):
        # papkanyň içindäki faýl sanawyny görkezme
        self.send_error(404, "Not found")
        return None

    def do_HEAD(self):
        if GIZLIN_YOL.search(self.path.split("?")[0]):
            self.send_error(404, "Not found")
            return
        # 16.12.2026: /c/ (maşyn ssylkasy) we /m/ (bazar suraty) HEAD-e 404 berýärdi. WhatsApp ssylkany
        # öňünden HEAD bilen barlaýar - 404 görse hiç preview görkezmeýär. Indi GET ýaly jogap, diňe bedensiz.
        if re.match(r"^/(c|m)/", self.path):
            real = self.wfile
            self.wfile = _HeadOnly(real)
            try:
                return self.do_GET()
            finally:
                self.wfile = real
        return super().do_HEAD()

    def do_GET(self):
        path = self.path.split("?")[0]
        # 18.12: Play Market (TWA) - Android programma saýty "öz saýty" diýip tanar ýaly
        if path == "/.well-known/assetlinks.json":
            fp = os.path.join(ROOT, "assetlinks.json")
            if not os.path.isfile(fp):
                self.send_error(404, "Not found")
                return
            body = open(fp, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if GIZLIN_YOL.search(path):
            self.send_error(404, "Not found")
            return
        # 02.12: tekst faýllary gysyp iber (gzip) - TM-iň haýal internetinde 3-4 esse çalt
        if "gzip" in (self.headers.get("Accept-Encoding") or "") and not path.startswith("/c/"):
            fp = path if path != "/" else "/index.html"
            ext = os.path.splitext(fp)[1].lower()
            if ext in GZ_TYPES:
                full = fs(fp) if fp == "/data.json" else os.path.normpath(os.path.join(ROOT, fp.lstrip("/")))
                if (full.startswith(ROOT) or full.startswith(LIVE)) and os.path.isfile(full):
                    body = gzip.compress(open(full, "rb").read(), 6)
                    self.send_response(200)
                    self.send_header("Content-Type", GZ_TYPES[ext])
                    self.send_header("Content-Encoding", "gzip")
                    self.send_header("Vary", "Accept-Encoding")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
        # 03.12: uly kart suraty öz serwerimizden (öň GitHub raw-dan gelýärdi - TM-de haýal bolup biler)
        if path.startswith("/ci/"):
            from urllib.parse import unquote
            rel = unquote(path[4:])
            fp = fs("car_images/" + rel)
            okb = (os.path.join(LIVE, "car_images") + os.sep, os.path.normpath(os.path.join(ROOT, "..", "car_images")) + os.sep)
            if ".." in rel or not fp.startswith(okb) or not fp.lower().endswith((".jpg", ".jpeg")) or not os.path.isfile(fp):
                self.send_error(404, "Not found")
                return
            body = open(fp, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/api/up_have", "/api/live_db", "/api/live_info"):
            from urllib.parse import parse_qs
            q = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            hk = self.headers.get("X-Tek-Up") or ""
            if path == "/api/up_have":
                if not up_key(hk):
                    self.send_error(404, "Not found")
                    return
                return self._json(200, {"files": live_have((q.get("d") or [""])[0])})
            if path == "/api/live_info":
                if not up_key(hk):
                    self.send_error(404, "Not found")
                    return
                lp = os.path.join(LIVE, "data.json")
                return self._json(200, {"live_date": _jdate(lp), "repo_date": _jdate(os.path.join(ROOT, "data.json")),
                                        "use_live": live_use(), "data": fs("data.json"),
                                        "live_t": os.path.getmtime(lp) if os.path.isfile(lp) else 0})
            # bot (worker) cars_database.json-y şu ýerden alýar
            if not bot_key(self.headers.get("X-Tek-Bot")):
                self.send_error(404, "Not found")
                return
            fp = fs("cars_database.json")
            if not os.path.isfile(fp):
                self.send_error(404, "Not found")
                return
            body = open(fp, "rb").read()
            et = hashlib.sha1(body).hexdigest()[:20]
            if self.headers.get("If-None-Match") == et:
                self.send_response(304)
                self.send_header("ETag", et)
                self.end_headers()
                return
            gzb = gzip.compress(body, 6)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("ETag", et)
            self.send_header("Content-Length", str(len(gzb)))
            self.end_headers()
            self.wfile.write(gzb)
            return
        if path == "/api/hb":
            k = _vkey()
            q = self.path.split("?", 1)[1] if "?" in self.path else ""
            if not k or not hmac.compare_digest(q, "k=" + hmac.new(k, b"tek-hb", hashlib.sha256).hexdigest()[:24]):
                self.send_error(404, "Not found")
                return
            hb_yaz()
            return self._json(200, {"ok": 1})
        if path == "/api/market":
            return self._json(200, {"cars": m_public()})
        if path == "/api/me":
            u = tok_user(self.headers.get("X-Tek-Token"))
            if not u:
                return self._json(401, {"err": "giriş gerek"})
            return self._json(200, {"user": u_pub(u)})
        if path == "/api/my":
            u = tok_user(self.headers.get("X-Tek-Token"))
            if not u:
                return self._json(401, {"err": "giriş gerek"})
            d = my_data(u)
            if u.get("id") != "0":
                pay = d.get("pay") or {}
                nc, nf = len(d["cars"]), len(pay.get("fakturalar") or [])
                g_yaz(u["id"], my_ts=int(time.time()), my_cars=nc, my_fak=nf, my_err=str(pay.get("err") or "")[:200])
                print("[my] %s cars=%d fak=%d vins=%d" % (u.get("login"), nc, nf, len(u.get("vins") or [])), flush=True)
            return self._json(200, d)
        if path == "/api/admin/track":
            if not tok_ok(self.headers.get("X-Tek-Token")):
                return self._json(401, {"err": "giriş gerek"})
            return self._json(200, {"track": t_load(), "yollar": YOLLAR})
        if path == "/api/admin/stats":
            if not tok_ok(self.headers.get("X-Tek-Token")):
                return self._json(401, {"err": "giriş gerek"})
            return self._json(200, s_ozet())
        # 24.12: Hyzmatlar (jaý, rent, ID/wiza, harytlar) - hyzmat.py
        if path == "/api/hz":
            return self._json(200, HZ.sanaw(bool(tok_mkt(self.headers.get("X-Tek-Token")))))
        if path == "/api/hz/admin":
            if not tok_mkt(self.headers.get("X-Tek-Token")):
                return self._json(401, {"err": "giriş gerek"})
            return self._json(200, dict(HZ.admin(), agza=AG.sanaw()))
        if path == "/api/ag":                      # 25.12: özbaşdak hasap - e-poçta ýoly açykmy, giren adam kim
            g = AG.kim(self.headers.get("X-Tek-Agza"), _akey())
            return self._json(200, {"mail": AG.mail_bar(), "men": AG.pub(g) if g else None})
        m = re.match(r"^/(hw|api/hz/tel)/([A-Z]-\d{1,9})$", path)
        if m:
            if HZ.cak("tel|" + self._ip(), 40):
                return self._json(429, {"err": "Köp synanyşyk. Biraz soňrak gaýtadan."})
            try:
                x = HZ.habarlas(m.group(2))
            except ValueError:
                return self._json(404, {"err": "Bu bildiriş ýapyldy"})
            if m.group(1) != "hw":
                return self._json(200, {"tel": x["tel"]})
            from urllib.parse import quote
            ad = x.get("m") or x["t"]
            txt = "Salam! TEK Auto Market-da bildirişiňizi gördüm: %s, %s, %s (%s)" % (ad, x["e"], HZ.baha(x), x["id"])
            self.send_response(302)
            self.send_header("Location", "https://api.whatsapp.com/send/?phone=%s&text=%s" % (x["tel"], quote(txt)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path.startswith("/hs/"):
            fp = os.path.join(HZ.SUR, path[4:])
            if not HZ.FAYL.match(path[4:]) or not os.path.isfile(fp):
                self.send_error(404, "Not found")
                return
            body = open(fp, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "image/" + ("jpeg" if fp.endswith(".jpg") else "webp"))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path.startswith("/zs/"):                 # 18.12: zakaz suratlary (ady tötänleýin, 16 hex)
            fn = path[4:]
            fp = os.path.join(ZK.surat_papka(), fn)
            if not ZK_FAYL.match(fn) or not os.path.isfile(fp):
                self.send_error(404, "Not found")
                return
            body = open(fp, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "image/" + ("jpeg" if fn.endswith(".jpg") else fn.rsplit(".", 1)[1]))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path.startswith("/api/zk/"):
            a = tok_mkt(self.headers.get("X-Tek-Token"))
            if not a:
                return self._json(401, {"err": "giriş gerek"})
            from urllib.parse import parse_qs
            try:
                r = zk_get(path, parse_qs(self.path.split("?", 1)[1] if "?" in self.path else ""), a)
            except Exception as e:
                print("[zakaz] %s %s" % (path, e), flush=True)
                return self._json(500, {"err": "ýalňyşlyk"})
            return self._json(200, r) if r is not None else self._json(404, {"err": "tapylmady"})
        if path.startswith("/api/kp/"):            # 28.12: kontent plany (işgär/admin)
            a = tok_mkt(self.headers.get("X-Tek-Token"))
            if not a:
                return self._json(401, {"err": "giriş gerek"})
            try:
                r = KP.get(path, a.get("role") == "admin", [x["name"] for x in zk_isgarler()])
            except Exception as e:
                print("[kontent] %s %s" % (path, e), flush=True)
                return self._json(500, {"err": "ýalňyşlyk"})
            return self._json(200, r) if r is not None else self._json(404, {"err": "tapylmady"})
        if path in ("/api/admin/panel", "/api/admin/sso"):
            # 18.12: işgär paneli (bugalteriýadan sanlar) we Kassa/Zakaz-a awtomat giriş
            a = tok_mkt(self.headers.get("X-Tek-Token"))
            if not a:
                return self._json(401, {"err": "giriş gerek"})
            m = muh_ady(a)
            if not m:
                return self._json(200, {"ok": False, "err": "baglanmadyk"})
            if path == "/api/admin/panel":
                return self._json(200, muh_panel(m))
            from urllib.parse import parse_qs
            b = (parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "").get("b") or [""])[0]
            if b not in MUH_YOL:
                return self._json(400, {"err": "bölüm ýok"})
            host = str(self.headers.get("Host") or "")
            host = host if re.match(r"^[A-Za-z0-9.-]+(:\d+)?$", host) else "tekautomarket.com"
            sch = "http" if host.startswith(("localhost", "127.")) else "https"
            url = muh_sso(m, MUH_YOL[b], "%s://%s/#panel" % (sch, host))
            if not url:
                return self._json(500, {"err": "baglanyşyk sazlanmadyk"})
            print("[sso] %s -> %s" % (a.get("login"), b), flush=True)
            return self._json(200, {"ok": True, "url": url})
        if path == "/api/admin/users":
            if not tok_ok(self.headers.get("X-Tek-Token")):
                return self._json(401, {"err": "giriş gerek"})
            gr = g_load()
            return self._json(200, {"users": [dict(u_pub(x), **{k: (gr.get(x.get("id")) or {}).get(k) for k in (
                "login_ts", "my_ts", "my_cars", "my_fak", "my_err")}) for x in u_load()]})
        if path == "/api/admin/as_user":
            # 18.12 (Erkin «goýaly»): admin müşderiniň kabinetini onuň gözi bilen görýär - paroly gerek däl.
            # Diňe okamak: token berilmeýär, hiç zat ýazylmaýar; parol heşi we admin belligi gitmeýär.
            a = tok_user(self.headers.get("X-Tek-Token"))
            if not a:
                return self._json(401, {"err": "giriş gerek"})
            if a.get("role") != "admin":
                return self._json(403, {"err": "Bu diňe admin üçin"})
            from urllib.parse import parse_qs
            uid = (parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "").get("id") or [""])[0]
            x = next((x for x in u_load() if x.get("id") == uid), None)
            if not x:
                return self._json(404, {"err": "tapylmady"})
            return self._json(200, dict(my_data(x), user={k: x.get(k) for k in ("name", "login", "role")}))
        if path in ("/api/admin/vin", "/api/vin"):
            u = tok_user(self.headers.get("X-Tek-Token"))
            if not u:
                return self._json(401, {"err": "giriş gerek"})
            if not can_vin(u):
                return self._json(403, {"err": "VIN rugsady ýok"})
            g = gizlin()
            cars = {k: {"v": v.get("v", ""), "l": v.get("l", ""), "u": v.get("u", ""), "n": v.get("n", 0)}
                    for k, v in (g.get("cars") or {}).items()}
            for k, v in tk_load()["ok"].items():     # 16.12: tassyklanan teklipler
                if not (cars.get(k) or {}).get("v"):
                    cars[k] = {"v": v.get("v", ""), "l": v.get("l", ""), "u": v.get("u", ""), "n": v.get("n", 0)}
            return self._json(200, {"date": g.get("date", ""), "cars": cars})
        if path == "/api/surat_tassyk":           # 16.12: tassyklanan teklipleriň surat sany (hemmä açyk)
            tk = tk_load()
            return self._json(200, {"d": tk.get("date", ""), "c": {k: len(v.get("ph") or []) for k, v in tk["ok"].items()}})
        if path == "/api/admin/teklip":
            if not tok_ok(self.headers.get("X-Tek-Token")):
                return self._json(401, {"err": "giriş gerek"})
            g = gizlin(); tk = tk_load(); gc = g.get("cars") or {}
            out = {}
            for k, x in (g.get("t") or {}).items():
                if k in tk["ok"] or k in tk["no"] or (gc.get(k) or {}).get("ph"):
                    continue
                out[k] = {"m": x.get("m") or {}, "c": [dict({kk: c.get(kk) for kk in ("l", "u", "s", "b", "d", "c", "v", "km", "dm")}, n=len(c.get("ph") or []))
                                                   for c in (x.get("c") or [])]}
            return self._json(200, {"date": g.get("date", ""), "cars": out, "ok": len(tk["ok"]), "no": len(tk["no"])})
        m = re.match(r"^/p/([A-Za-z0-9_-]{3,24})/(?:t(\d)/)?(\d{1,2})(s?)\.jpg$", path)
        if m:
            try:
                tj = int(m.group(2)) if m.group(2) else None
                body = proksi_surat(m.group(1), int(m.group(3)), tj)
                if body and m.group(4):          # 06.12: kiçi nusga (katalog kartlary üçin, 480px)
                    body = kici_surat(m.group(1) if tj is None else "%s-t%d" % (m.group(1), tj), int(m.group(3)), body)
            except Exception:
                body = None
            if not body:
                self.send_error(404, "Not found")
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/admin/market":
            if not tok_mkt(self.headers.get("X-Tek-Token")):
                return self._json(401, {"err": "giriş gerek"})
            try:
                st = s_kod_jemi()
            except Exception:
                st = {}
            return self._json(200, {"cars": m_load(), "persistent": m_persistent(), "st": st})
        m = re.match(r"^/m/([A-Za-z0-9_.-]+)$", path)
        if m:
            f = m.group(1)
            fp = os.path.join(MPH, f)
            if not FNAME.match(f) or not os.path.isfile(fp):
                self.send_error(404, "Not found")
                return
            body = open(fp, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "image/webp" if f.endswith(".webp") else "image/jpeg")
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
            s_ev("wa", code=m.group(1))
            v = gizlin().get("cars", {}).get(m.group(1)) or {}
            vin = (v.get("v") or "").replace("*", "")
            if len(vin) >= 6:
                txt += "\n🔎 VIN: …" + vin[-6:]
            self.send_response(302)
            # 15.12.2026: wa.me DÄL - wa.me öz serwerinde emojileri "�" edýär (barlandy: %F0%9F.. -> %EF%BF%BD).
            # api.whatsapp.com emojileri dogry saklaýar.
            self.send_header("Location", "https://api.whatsapp.com/send/?phone=%s&text=%s" % (WA_NUM, quote(txt)))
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

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _ip(self):
        # X-Real-IP-ni Railway özi goýýar (X-Forwarded-For-yň başyny ulanyjy galplaşdyryp biler)
        return (self.headers.get("X-Real-IP") or (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[-1]).strip()

    def _eyesi(self):
        """Bildirişiň eýesi: özbaşdak hasap (g:) ýa TEK beren hasap (u:). Girmedik bolsa boş."""
        g = AG.kim(self.headers.get("X-Tek-Agza"), _akey())
        if g:
            return "g:" + g["id"]
        u = tok_user(self.headers.get("X-Tek-Token"))
        return "u:" + str(u["id"]) if u else ""

    def _ag_post(self, path, raw):
        """25.12: özbaşdak hasaplar - agza.py. Giriş /api/login-de (bir forma)."""
        ip, kop = self._ip(), {"err": "kop"}
        k = path[8:]
        try:
            b = json.loads(raw[:4000] or b"{}")
            if not isinstance(b, dict):
                raise ValueError("maglumat")
            if k == "karar":
                a = tok_user(self.headers.get("X-Tek-Token"))
                if not a:
                    return self._json(401, {"err": "giriş gerek"})
                if a.get("role") != "admin":
                    return self._json(403, {"err": "Bu diňe admin üçin"})
                return self._json(200, dict(AG.karar(b), ok=1))
            if k in ("ac", "unut", "taze"):
                if str(b.get("w") or ""):          # bot tutýan gizlin meýdan
                    return self._json(200, {"kod": 1})
                if not HZ.oka()["s"]["acyk"]:
                    return self._json(403, {"err": "bolum"})
                # TM-de köp adam bir VPN-den girýär, şonuň üçin IP çägi giň
                if HZ.cak("ag|" + ip, 40):
                    return self._json(429, kop)
                if k == "unut":
                    AG.unut(b)
                    return self._json(200, {"kod": 1})
                x = AG.ac(b) if k == "ac" else AG.taze(b)
                if not x:
                    return self._json(200, {"kod": 1})
                return self._json(200, {"ag": AG.tok(x, _akey()), "men": AG.pub(x)})
            x = AG.kim(self.headers.get("X-Tek-Agza"), _akey())
            if not x:
                return self._json(401, {"err": "gir"})
            if k == "ad":
                return self._json(200, {"men": AG.pub(AG.ad(x, b))})
            if k == "parol":
                x = AG.parol(x, b)
                return self._json(200, {"ag": AG.tok(x, _akey()), "men": AG.pub(x)})
            if k == "poz":
                AG.poz(x, b)
                return self._json(200, {"ok": 1})
        except (ValueError, TypeError, AttributeError) as e:
            return self._json(400, {"err": str(e) if type(e) is ValueError else "maglumat"})
        except Exception as e:
            print("[agza] %s %s" % (path, type(e).__name__), flush=True)
            return self._json(500, {"err": "ýazylmady"})
        return self._json(404, {"err": "ýok"})

    def _hz_post(self, path, raw):
        us = self._eyesi()
        a, ip = tok_mkt(self.headers.get("X-Tek-Token")), self._ip()
        kop = {"err": "Köp synanyşyk. Biraz soňrak gaýtadan."}
        try:
            if path in ("/api/hz/surat", "/api/hz/goy") and not a and not HZ.oka()["s"]["acyk"]:
                return self._json(403, {"err": "ýapyk"})
            if path in ("/api/hz/surat", "/api/hz/goy") and not us:
                return self._json(401, {"err": "Bildiriş goýmak üçin hasap gerek. Sahypany täzeläň."})
            if path == "/api/hz/surat":
                if HZ.cak("sur|" + ip, 40):
                    return self._json(429, kop)
                return self._json(200, {"f": HZ.surat_goy(raw)})
            b = json.loads(raw[:20000] or b"{}")
            if not isinstance(b, dict):
                raise ValueError("maglumat")
            if path == "/api/hz/goy":
                if str(b.get("w") or ""):         # bot tutýan gizlin meýdan
                    return self._json(200, {"ok": 1})
                if not a and HZ.cak("goy|" + ip, 8):
                    return self._json(429, kop)
                x, acar = HZ.goy(b, ip, us, bool(a))
                msg = "🆕 Hyzmatlar: täze bildiriş %s\n%s · %s · %s\n%s, +%s\nBarlap tassyklaň: %s/#hyzmat" % (
                    x["id"], x.get("m") or x["t"], x["e"], HZ.baha(x), x["ady"], x["tel"], SITE)
                threading.Thread(target=tg, args=(msg,), daemon=True).start()
                return self._json(200, {"ok": 1, "id": x["id"], "acar": acar})
            if path == "/api/hz/menin":
                return self._json(200, {"items": HZ.menin(b, us)})
            if path == "/api/hz/amal":
                HZ.amal(b, us)
                return self._json(200, {"ok": 1})
            if path == "/api/hz/duzet":
                if HZ.cak("duz|" + (us or ip), 20):
                    return self._json(429, kop)
                x, barlag = HZ.duzet(b, us)
                if barlag:
                    threading.Thread(target=tg, args=("✏️ Bildirişler: %s düzedildi, täzeden barlamaly\n%s · %s · %s\n%s, +%s\n%s/#hyzmat" % (
                        x["id"], x.get("m") or x["t"], x["e"], HZ.baha(x), x["ady"], x["tel"], SITE),), daemon=True).start()
                return self._json(200, {"ok": 1, "barlag": barlag})
            if path == "/api/hz/sikayat":
                if HZ.cak("sik|" + ip, 10):
                    return self._json(429, kop)
                x, giz = HZ.sikayat(b, ip)
                threading.Thread(target=tg, args=("⚠️ Hyzmatlar: %s bildirişine şikaýat%s\n%s/#hyzmat" % (
                    x["id"], ". 2 şikaýat, özi gizlendi" if giz else "", SITE),), daemon=True).start()
                return self._json(200, {"ok": 1})
            if path in ("/api/hz/karar", "/api/hz/sazla"):
                if not a:
                    return self._json(401, {"err": "giriş gerek"})
                if path == "/api/hz/karar":
                    HZ.karar(b, a.get("name") or a.get("login") or "", AG.nomer_barmy, AG.nomer_barlandy)
                    return self._json(200, {"ok": 1})
                if a.get("role") != "admin":
                    return self._json(403, {"err": "Bu diňe admin üçin"})
                return self._json(200, {"ok": 1, "s": HZ.sazla(b)})
        except (ValueError, TypeError, AttributeError) as e:
            return self._json(400, {"err": str(e) if isinstance(e, ValueError) and not isinstance(e, json.JSONDecodeError) else "maglumat"})
        except Exception as e:
            print("[hyzmat] %s %s" % (path, e), flush=True)
            return self._json(500, {"err": "ýazylmady"})
        return self._json(404, {"err": "ýok"})

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except Exception:
            n = 0
        if path == "/api/up":
            from urllib.parse import parse_qs, unquote
            q = parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
            if not up_key(self.headers.get("X-Tek-Up")):
                self.send_error(404, "Not found")
                return
            rel = unquote((q.get("f") or [""])[0])
            if not LIVE_OK.match(rel) or ".." in rel:
                return self._json(400, {"err": "ýol nädogry"})
            if n <= 0 or n > 25 * 1024 * 1024:
                return self._json(413, {"err": "ölçeg"})
            body = self.rfile.read(n)
            if len(body) != n:
                return self._json(400, {"err": "doly gelmedi"})
            with _uplock:
                why = up_dogry(rel, body, (q.get("force") or [""])[0] == "1")
                if why:
                    return self._json(409, {"err": why})
                dst = os.path.join(LIVE, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                tmp = dst + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(body)
                os.replace(tmp, dst)
                _lv["t"] = 0
                if rel == "data.json":
                    threading.Thread(target=live_arassala, daemon=True).start()
            return self._json(200, {"ok": 1, "n": n})
        if n > 4 * 1024 * 1024:
            return self._json(413, {"err": "faýl uly"})
        raw = self.rfile.read(n) if n else b""
        # 06.12: Caucasus kabinetinden tapgyrlar (Pawel Chrome-dan okaýar). Açar: Out/.tek_vin_key (hb ýaly).
        if path == "/api/track_sync":
            k = _vkey()
            q = self.path.split("?", 1)[1] if "?" in self.path else ""
            if not k or not hmac.compare_digest(q, "k=" + hmac.new(k, b"tek-track", hashlib.sha256).hexdigest()[:24]):
                return self._json(404, {"err": "ýok"})
            try:
                b = json.loads(raw or b"{}")
            except Exception:
                return self._json(400, {"err": "nädogry maglumat"})
            n = 0
            with _tlock:
                tr = t_load()
                for r in (b.get("items") or [])[:300]:
                    v = str(r.get("vin") or "").strip().upper()
                    if not VIN_RE.match(v):
                        continue
                    old = tr.get(v) or {}
                    # el bilen goýlan has soňky tapgyr (meselem Gruziýa geldi, TM-de tabşyryldy) awtomat täzelenme bilen yza süýşürilmeýär
                    if old.get("cesme") == "el" and int(old.get("tapgyr", -1)) > int(r.get("tapgyr", -1)):
                        continue
                    r = dict(r, yol="ABŞ", cesme="caucasus")
                    if old.get("ady"):
                        r.pop("ady", None)
                    tr[v] = t_clean(r, old)
                    n += 1
                t_save(tr)
            return self._json(200, {"ok": 1, "n": n})
        if path in ("/api/admin/login", "/api/login"):
            ip = self._ip()
            now = time.time()
            fl = [t for t in _fails.get(ip, []) if now - t < 900]
            if len(fl) >= 6:
                return self._json(429, {"err": "Köp synanyşyk. 15 minutdan soň gaýtadan."})
            try:
                jb = json.loads(raw or b"{}")
            except Exception:
                jb = {}
            pw, lg = str(jb.get("p", "")), str(jb.get("login", "")).strip().lower()
            real = os.environ.get("TEK_ADMIN_PASS", "")
            user = None
            if lg in ("", "admin") and len(real) >= 6 and hmac.compare_digest(pw.encode(), real.encode()):
                user = SUPER
            elif lg:
                c = next((x for x in u_load() if str(x.get("login", "")).lower() == lg and x.get("active")), None)
                if c and pw_ok(pw, c.get("ph", "")):
                    user = c
            if user:
                _fails.pop(ip, None)
                if user.get("id") != "0":
                    g_yaz(user["id"], login_ts=int(time.time()))
                return self._json(200, {"t": tok_make(user), "user": u_pub(user), "persistent": m_persistent()})
            # 25.12: özbaşdak hasap. _fails arassalanmaýar: ýogsa adam öz hasabyna girip-girip,
            # admin parolyny çäksiz synap bilerdi.
            try:
                g = AG.gir(lg, pw) if lg else None
            except ValueError as e:
                return self._json(403, {"err": str(e)})
            if g:
                return self._json(200, {"ag": AG.tok(g, _akey()), "men": AG.pub(g)})
            fl.append(now)
            _fails[ip] = fl
            time.sleep(1)
            return self._json(401, {"err": "Login ýa-da parol nädogry"})
        if path == "/api/my/parol":
            # 17.12: müşderi/işgär öz parolyny özi çalyşýar (Erkin "Goý"). Köne parol hökman barlanýar.
            # tv +1 - admin reset ýaly, beýleki enjamlardaky köne girişler ýapylýar; şu enjama täze token berilýär.
            u = tok_user(self.headers.get("X-Tek-Token"))
            if not u:
                return self._json(401, {"err": "giriş gerek"})
            if u.get("id") == "0":
                return self._json(400, {"err": "Admin paroly Railway-de (TEK_ADMIN_PASS) çalyşylýar"})
            fk = "pw|%s|%s" % (u.get("id"), self._ip())   # login limiterinden aýry: 15 minutda 6 nädogry köne parol
            now = time.time()
            fl = [t for t in _fails.get(fk, []) if now - t < 900]
            if len(fl) >= 6:
                return self._json(429, {"err": "Köp synanyşyk. 15 minutdan soň gaýtadan."})
            try:
                b = json.loads(raw or b"{}")
            except Exception:
                return self._json(400, {"err": "nädogry maglumat"})
            old_p, new_p = str(b.get("old") or ""), str(b.get("new") or "")
            if len(new_p) < 6 or len(new_p) > 200:
                return self._json(400, {"err": "Täze parol azyndan 6 belgi bolmaly"})
            if new_p == old_p:
                return self._json(400, {"err": "Täze parol köne paroldan tapawutly bolmaly"})
            with _ulock:
                lst = u_load()
                rec = next((x for x in lst if x.get("id") == u.get("id") and x.get("active")), None)
                if not rec:
                    return self._json(401, {"err": "giriş gerek"})
                if not pw_ok(old_p, rec.get("ph", "")):
                    fl.append(now)
                    _fails[fk] = fl
                    time.sleep(1)
                    return self._json(403, {"err": "Köne parol nädogry"})
                rec["ph"] = pw_hash(new_p)
                rec["tv"] = int(rec.get("tv") or 0) + 1
                u_save(lst)
            _fails.pop(fk, None)
            return self._json(200, {"ok": 1, "t": tok_make(rec)})
        if path == "/api/lead":
            # 18.12 (Erkin «bolýa»): saýtdaky «Maşyn tapyp beriň» formasy -> Zakazlarda täze zakaz (kanal «Saýt»).
            try:
                b = json.loads(raw[:4000] or b"{}")
            except Exception:
                return self._json(400, {"err": "nädogry maglumat"})
            if str(b.get("w") or ""):            # bot tutýan gizlin meýdan
                return self._json(200, {"ok": 1})
            ady = re.sub(r"\s+", " ", str(b.get("ady") or "")).strip()[:60]
            tel = re.sub(r"[^\d+]", "", str(b.get("tel") or ""))[:20]
            if len(ady) < 2 or len(re.sub(r"\D", "", tel)) < 7:
                return self._json(400, {"err": "ady_tel"})
            ip, now = self._ip(), time.time()
            fk = "lead|" + ip
            fl = [t for t in _fails.get(fk, []) if now - t < 3600]
            if len(fl) >= 5:
                return self._json(429, {"err": "kop"})
            _fails[fk] = fl + [now]
            kod = re.sub(r"[^A-Za-z0-9-]", "", str(b.get("kod") or ""))[:30]
            bel = "Saýtdan gelen sargyt" + (" · dil: " + str(b.get("l"))[:2] if b.get("l") else "")
            if kod:
                bel += "\nMaşyn: https://%s/c/%s" % (self.headers.get("Host") or "tekautomarket.com", kod)
            f = {"gornus": "Maşyn", "musderi": ady, "telefon": tel, "kanal": "Saýt",
                 "isleg": str(b.get("isleg") or "")[:300], "byujet": str(b.get("byujet") or "")[:40],
                 "bellik": (str(b.get("bellik") or "")[:500] + ("\n" if b.get("bellik") else "") + bel).strip(),
                 "jg": [ZK.HEMME]}
            try:
                zid = ZK.doret(f, {"id": "sayt", "ady": "sayt", "doly": "Saýt"})
            except Exception as e:
                print("[lead] %s" % e, flush=True)
                return self._json(500, {"err": "ýazylmady"})
            return self._json(200, {"ok": 1, "id": zid})
        if path.startswith("/api/hz/"):             # 24.12: Hyzmatlar
            return self._hz_post(path, raw)
        if path.startswith("/api/ag/"):             # 25.12: özbaşdak hasaplar
            return self._ag_post(path, raw)
        if path == "/api/ev":
            try:
                b = json.loads(raw[:600] or b"{}")
                s_ev(str(b.get("e", "")), str(b.get("id", "")), str(b.get("k", "")), bool(b.get("s")), str(b.get("l", "")),
                     tok_user(self.headers.get("X-Tek-Token")) if self.headers.get("X-Tek-Token") else None)
            except Exception:
                pass
            return self._json(200, {"ok": 1})
        if path.startswith("/api/zk/"):            # 18.12: zakazlar (işgär/admin)
            a = tok_mkt(self.headers.get("X-Tek-Token"))
            if not a:
                return self._json(401, {"err": "giriş gerek"})
            ct = str(self.headers.get("Content-Type") or "")
            try:
                b = {} if path == "/api/zk/surat" else json.loads(raw or b"{}")
                if path == "/api/zk/surat":
                    from urllib.parse import parse_qs
                    b = {"id": (parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "").get("id") or ["0"])[0]}
                r = zk_post(path, b, a, raw, ct)
            except PermissionError as e:
                return self._json(403, {"err": str(e)})
            except ValueError as e:
                return self._json(400, {"err": str(e)})
            except Exception as e:
                print("[zakaz] %s %s" % (path, e), flush=True)
                return self._json(500, {"err": "ýalňyşlyk: %s" % e})
            return self._json(200, dict(r, ok=1)) if r is not None else self._json(404, {"err": "ýok"})
        if path.startswith("/api/kp/"):            # 28.12: kontent plany (belgi - işgär, düzetmek - admin)
            a = tok_mkt(self.headers.get("X-Tek-Token"))
            if not a:
                return self._json(401, {"err": "giriş gerek"})
            try:
                r = KP.post(path, json.loads(raw or b"{}"), a.get("role") == "admin", zk_u(a)["doly"])
            except PermissionError as e:
                return self._json(403, {"err": str(e)})
            except ValueError as e:
                return self._json(400, {"err": str(e)})
            except Exception as e:
                print("[kontent] %s %s" % (path, e), flush=True)
                return self._json(500, {"err": "ýalňyşlyk"})
            return self._json(200, dict(r, ok=1)) if r is not None else self._json(404, {"err": "ýok"})
        if not path.startswith("/api/admin/"):
            return self._json(404, {"err": "ýok"})
        # 09.12: işgär diňe Dubaý bazaryna maşyn/surat goşup bilýär (çykarmak we pozmak - diňe admin)
        AU = tok_mkt(self.headers.get("X-Tek-Token"))
        if not AU:
            return self._json(401, {"err": "giriş gerek"})
        if AU.get("role") != "admin" and path not in ("/api/admin/photo", "/api/admin/car"):
            return self._json(403, {"err": "Bu diňe admin üçin"})
        if path == "/api/admin/teklip":         # 16.12: {"k": kod, "l": lot} - "Hawa, şu"; l boş - "Hiç biri däl"
            try:
                b = json.loads(raw or b"{}")
            except Exception:
                return self._json(400, {"err": "nädogry maglumat"})
            k, l = str(b.get("k") or ""), str(b.get("l") or "")
            x = (gizlin().get("t") or {}).get(k)
            if not x:
                return self._json(404, {"err": "teklip tapylmady"})
            with _tk_lock:
                tk = tk_load()
                if l:
                    c = next((c for c in x.get("c") or [] if c.get("l") == l), None)
                    if not c or not c.get("ph"):
                        return self._json(404, {"err": "lot tapylmady"})
                    if any(v.get("l") == l for kk, v in tk["ok"].items() if kk != k):
                        return self._json(409, {"err": "bu lot eýýäm başga maşyna berildi"})
                    tk["ok"][k] = {"v": c.get("v", ""), "l": l, "u": c.get("u", ""), "n": len(c["ph"]), "ph": c["ph"],
                                   "by": AU.get("login", ""), "t": int(time.time())}
                    if k in tk["no"]:
                        tk["no"].remove(k)
                else:
                    tk["ok"].pop(k, None)
                    if k not in tk["no"]:
                        tk["no"].append(k)
                tk_save(tk)
            return self._json(200, {"ok": 1, "n": len(tk["ok"].get(k, {}).get("ph") or [])})
        if path in ("/api/admin/user", "/api/admin/user_del"):
            try:
                b = json.loads(raw or b"{}")
            except Exception:
                return self._json(400, {"err": "nädogry maglumat"})
            with _ulock:
                lst = u_load()
                old = next((x for x in lst if x.get("id") == str(b.get("id") or "")), None)
                if path == "/api/admin/user_del":
                    if not old:
                        return self._json(404, {"err": "tapylmady"})
                    lst.remove(old)
                    u_save(lst)
                    return self._json(200, {"ok": 1})
                lg = str(b.get("login", "")).strip()
                if not LOGIN_RE.match(lg) or lg.lower() == "admin":
                    return self._json(400, {"err": "Login 3–40 harp/san bolmaly (boşluksyz)"})
                if any(str(x.get("login", "")).lower() == lg.lower() for x in lst if x is not old):
                    return self._json(400, {"err": "Bu login eýýäm bar"})
                role = b.get("role") if b.get("role") in ROLES else "musderi"
                p = str(b.get("p") or "")
                if (not old or p) and len(p) < 6:
                    return self._json(400, {"err": "Parol azyndan 6 belgi"})
                rec = old or {"id": secrets.token_hex(6), "created": int(time.time() * 1000), "tv": 0}
                rec.update({"login": lg, "name": str(b.get("name") or "")[:60], "phone": str(b.get("phone") or "")[:30],
                            "role": role, "vin": bool(b.get("vin")) or role == "admin", "active": b.get("active", True) is not False,
                            "note": str(b.get("note") or "")[:300],
                            "mk": [k for k in re.split(r"[\s,;]+", str(b.get("mk") or "")) if MK_RE.match(k)][:10],
                            "vins": [v for v in re.split(r"[\s,;]+", str(b.get("vins") or "").upper()) if VIN_RE.match(v)][:30],
                            # 18.12: bugalteriýa (muhasebe) logini - işgär panelinden Kassa/Zakaz awtomat açylýar
                            "muh": (lambda m: m if MUH_RE.match(m) and role != "musderi" else "")(str(b.get("muh") or "").strip().lower())})
                if p:
                    rec["ph"] = pw_hash(p)
                    rec["tv"] = int(rec.get("tv") or 0) + (1 if old else 0)   # parol üýtgese köne girişler ýapylýar
                if not old:
                    lst.append(rec)
                u_save(lst)
                return self._json(200, {"ok": 1, "user": u_pub(rec)})
        if path in ("/api/admin/track", "/api/admin/track_del"):
            try:
                b = json.loads(raw or b"{}")
            except Exception:
                return self._json(400, {"err": "nädogry maglumat"})
            items = b.get("items") if isinstance(b.get("items"), list) else [b]
            if any(r.get("yagday", "") not in YAGDAY for r in items[:300]):
                return self._json(400, {"err": "nädogry ýagdaý belligi"})
            with _tlock:
                tr = t_load()
                n = 0
                for r in items[:300]:
                    v = str(r.get("vin") or "").strip().upper()
                    if not VIN_RE.match(v):
                        continue
                    if path == "/api/admin/track_del":
                        tr.pop(v, None)
                    else:
                        tr[v] = t_clean(dict(r, cesme="el"), tr.get(v))
                    n += 1
                t_save(tr)
            return self._json(200, {"ok": 1, "n": n})
        if path == "/api/admin/photo":
            if not (raw[:3] == b"\xff\xd8\xff" or (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")):
                return self._json(400, {"err": "diňe JPG/WebP"})
            ext = "jpg" if raw[:3] == b"\xff\xd8\xff" else "webp"
            name = "%s_%s.%s" % (time.strftime("%y%m%d"), secrets.token_hex(6), ext)
            q = self.path.split("?", 1)[1] if "?" in self.path else ""
            mt = re.match(r"^for=([A-Za-z0-9_-]{8,40}\.(jpg|webp))$", q)
            if mt and os.path.exists(os.path.join(MPH, mt.group(1))):
                name = _tname(mt.group(1))        # kiçi nusga (kart üçin)
            os.makedirs(MPH, exist_ok=True)
            with open(os.path.join(MPH, name), "wb") as f:
                f.write(raw)
            return self._json(200, {"f": name})
        try:
            body = json.loads(raw or b"{}")
        except Exception:
            return self._json(400, {"err": "nädogry maglumat"})
        with _mlock:
            lst = m_load()
            if path == "/api/admin/car":
                r = body.get("car") or {}
                orig = (body.get("orig") or r.get("code") or "").strip()
                old = next((x for x in lst if x.get("code") == orig), None)
                if not r.get("code"):
                    r["code"] = orig or m_next_code(lst)
                isgar = AU.get("role") != "admin"
                if isgar:                         # 09.12: işgäriň goşany/düzedeni Erkin barlaýança müşderä görünmeýär
                    r["hidden"] = True
                    if old:
                        r["code"] = old["code"]
                r["by"] = AU.get("name") or AU.get("login") or ""
                rec = m_clean(r, old)
                if not rec["m"] or not rec["y"] or not rec["usd"]:
                    return self._json(400, {"err": "Model, ýyl we baha hökman"})
                if any(x.get("code") == rec["code"] for x in lst if x is not old):
                    return self._json(400, {"err": "Bu kod eýýäm bar"})
                if old:
                    for f in set(old.get("photos") or []) - set(rec["photos"]):
                        _rm_photo(f)
                    lst[lst.index(old)] = rec
                else:
                    lst.append(rec)
                m_save(lst)
                if isgar:
                    who = AU.get("name") or AU.get("login") or "Işgär"
                    msg = "🆕 Dubaý bazary: %s maşyn %s.\n%s · %s %s %s · $%s\nBarlap çykaryň: %s/#admin" % (
                        who, "düzetdi" if old else "goşdy", rec["code"], rec["y"], rec["b"], rec["m"],
                        "{:,}".format(rec["usd"]).replace(",", " "), SITE)
                    threading.Thread(target=tg, args=(msg,), daemon=True).start()
                return self._json(200, {"ok": 1, "car": rec})
            if path == "/api/admin/del":
                code = body.get("code")
                old = next((x for x in lst if x.get("code") == code), None)
                if not old:
                    return self._json(404, {"err": "tapylmady"})
                for f in old.get("photos") or []:
                    _rm_photo(f)
                lst.remove(old)
                m_save(lst)
                return self._json(200, {"ok": 1})
        return self._json(404, {"err": "ýok"})

    def end_headers(self):
        p = self.path.split("?")[0]
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Strict-Transport-Security", "max-age=31536000")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=(self)")
        self.send_header("Content-Security-Policy", CSP)
        if p.startswith("/api/"):
            self.send_header("Cache-Control", "no-store")
        elif p.startswith(("/p/", "/ci/")):
            self.send_header("Cache-Control", "public, max-age=86400")
        elif p.startswith(("/m/", "/hs/")):
            self.send_header("Cache-Control", "public, max-age=604800, immutable")
        elif p.startswith("/x/"):
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex")
        elif p.startswith(("/thumbs/", "/logos/", "/icon-")):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()
        if isinstance(self.wfile, _HeadOnly):
            self.wfile.after_headers = True   # şu ýerden soňky ýazgylar (beden) HEAD-de taşlanýar

    def guess_type(self, path):
        if str(path).endswith(".webmanifest"):
            return "application/manifest+json"
        if str(path).endswith(".webp"):
            return "image/webp"
        return super().guess_type(path)

    def log_message(self, *a):
        pass


def _s_flusher():
    while True:
        time.sleep(30)
        with _slock:
            _s_flush()


threading.Thread(target=_s_flusher, daemon=True).start()
threading.Thread(target=gozegci, daemon=True).start()
print("TEK Auto Market serwer, port", PORT)
http.server.ThreadingHTTPServer(("", PORT), H).serve_forever()
