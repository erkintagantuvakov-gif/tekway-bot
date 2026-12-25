"""25.12.2026 (Erkin): ÖZBAŞDAK HASAPLAR - adam nomer ýa e-poçta bilen özi hasap açýar we bildiriş goýýar.
Bu hasaplar users.json-dan (admin, işgär, müşderi) düýbünden aýry: öz faýly (/data/agza.json), öz tokeni.
Şonuň üçin kabinet, faktura we işgär sahypalaryna hiç haçan girip bilmeýär.
Nomer: SMS ýok, işgär ilkinji bildirişi tassyklanda WhatsApp ýa jaň bilen barlaýar ("tb" = barlanan nomerler).
E-poçta: 6 sanly kod, Resend arkaly (Railway SMTP-ni ýapýar). RESEND_KEY ýok bolsa e-poçta ýoly görünmeýär.
"""
import hashlib, hmac, json, os, re, secrets, threading, time
import hyzmat as HZ

ROOT = os.path.dirname(os.path.abspath(__file__))
JS = os.environ.get("AGZA_JSON") or os.path.join("/data" if os.path.isdir("/data") else os.path.join(ROOT, "_market"), "agza.json")
MAIL_RE = re.compile(r"^[a-z0-9._%+-]{1,64}@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,24}$")
GOWSAK = {"123456", "1234567", "12345678", "123456789", "1234567890", "654321", "qwerty", "password", "parol123", "112233", "123123"}
KOD_SEK = 15 * 60
_l = threading.RLock()
_kod = {}


def mail_bar():
    return bool(os.environ.get("RESEND_KEY", "").strip())


def oka():
    try:
        return json.load(open(JS, encoding="utf-8"))
    except FileNotFoundError:
        return []
    # bozuk faýl bolsa ýalňyşlyk ýokary gidýär: boş sanaw diýip üstüne ýazylmaly däl


def yaz(lst):
    os.makedirs(os.path.dirname(JS), exist_ok=True)
    tmp = JS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(lst, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, JS)


def _ph(p):
    salt = secrets.token_bytes(16)
    return "pbkdf2$%s$%s" % (salt.hex(), hashlib.pbkdf2_hmac("sha256", p.encode(), salt, 200000).hex())


def _ph_ok(p, stored):
    try:
        _, salt, h = stored.split("$")
        return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", str(p).encode(), bytes.fromhex(salt), 200000).hex(), h)
    except Exception:
        return False


def login_duz(s):
    """("mail", salgy) ýa-da ("tel", 971...). Ýalňyş bolsa ValueError."""
    s = str(s or "").strip()
    if "@" in s:
        s = s.lower()
        if len(s) > 120 or not MAIL_RE.match(s):
            raise ValueError("mail")
        return "mail", s
    return "tel", HZ.tel_duz(s)


def _parol(p, lg=""):
    p = str(p or "")
    if not 6 <= len(p) <= 200:
        raise ValueError("parol")
    if p.lower() in GOWSAK or len(set(p)) < 3 or (p.isdigit() and lg.endswith(p.lstrip("0"))):     # öz nomeri parol bolmaýar
        raise ValueError("gowsak")
    return p


def _ad(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()[:60]
    if len(s) < 2:
        raise ValueError("ad")
    return s


def _tap(lst, k, v):
    return next((x for x in lst if x.get(k) == v), None)


def pub(x):
    return {"id": x["id"], "ad": x["ad"], "tel": x.get("tel", ""), "mail": x.get("mail", ""), "bar": bool(x.get("tb"))}


# ---------- token ----------
def tok(x, key):
    m = "ag.%s.%d.%d" % (x["id"], x.get("tv", 0), int(time.time()) + 180 * 86400)
    return m + "." + hmac.new(key, m.encode(), hashlib.sha256).hexdigest()[:40]


def kim(t, key):
    try:
        ag, i, tv, exp, sig = str(t or "").split(".")
        m = ".".join((ag, i, tv, exp))
        if not key or ag != "ag" or int(exp) < time.time() or not hmac.compare_digest(sig, hmac.new(key, m.encode(), hashlib.sha256).hexdigest()[:40]):
            return None
    except (ValueError, TypeError):
        return None
    x = _tap(oka(), "id", i)
    return x if x and x.get("akt") and str(x.get("tv", 0)) == tv else None


# ---------- e-poçta kody ----------
def _mail_iber(to, kod):
    import urllib.request
    body = {"from": os.environ.get("MAIL_FROM", "TEK Auto Market <kod@tekautomarket.com>"), "to": [to],
            "subject": "TEK Auto Market: %s" % kod,
            "text": "Tassyklama kodyňyz: %s\nKod 15 minut işleýär. Kody hiç kime bermäň.\n\n"
                    "Ваш код подтверждения: %s\nКод действует 15 минут. Никому его не сообщайте.\n\n"
                    "Siz soramadyk bolsaňyz, bu haty äsgermäň. / Если вы не запрашивали код, не обращайте внимания." % (kod, kod)}
    rq = urllib.request.Request(os.environ.get("RESEND_URL", "https://api.resend.com/emails"), data=json.dumps(body).encode(),
                                headers={"Authorization": "Bearer " + os.environ.get("RESEND_KEY", "").strip(),
                                         "Content-Type": "application/json", "User-Agent": "tek-auto-market/1.0"})
    urllib.request.urlopen(rq, timeout=15).read()


def _kod_iber(name, mail):
    if not mail_bar():
        raise ValueError("mailyok")
    # Resend mugt çägi günde 100 hat
    if HZ.cak("kod|" + mail, 5) or HZ.cak("kodjemi", 90, 86400):
        raise ValueError("kop")
    kod = "%06d" % secrets.randbelow(10 ** 6)
    try:
        _mail_iber(mail, kod)
    except Exception as e:
        print("[agza] hat gitmedi: %s" % type(e).__name__, flush=True)
        raise ValueError("hat")
    with _l:
        now = time.time()
        for k in [k for k, v in _kod.items() if v[1] < now]:
            _kod.pop(k)
        _kod[(name, mail)] = [hashlib.sha256(kod.encode()).hexdigest(), now + KOD_SEK, 0]


def _kod_ok(name, mail, kod):
    with _l:
        v = _kod.get((name, mail))
        if not v or v[1] < time.time() or v[2] >= 5:
            raise ValueError("kodkone")
        v[2] += 1
        if not hmac.compare_digest(v[0], hashlib.sha256(re.sub(r"\D", "", str(kod or "")).encode()).hexdigest()):
            raise ValueError("kod")
        _kod.pop((name, mail))


# ---------- hasap ----------
def ac(b):
    """Hasap açýar. E-poçta we kod ýok bolsa kod iberip None gaýtarýar."""
    g, v = login_duz(b.get("login"))
    ad, p = _ad(b.get("ad")), _parol(b.get("p"), v)
    if _tap(oka(), g, v):
        raise ValueError("bar")
    if g == "mail":
        if not b.get("kod"):
            _kod_iber("ac", v)
            return None
        _kod_ok("ac", v, b["kod"])
    h = _ph(p)
    with _l:
        lst = oka()
        if _tap(lst, g, v):
            raise ValueError("bar")
        x = {"id": secrets.token_hex(6), "ad": ad, g: v, "ph": h, "tv": 0, "akt": True, "gos": int(time.time()), "tb": []}
        lst.append(x)
        yaz(lst)
        return x


def gir(login, p):
    """Dogry bolsa hasap, ýogsa None. Bir hasaba sagatda 20 synanyşyk (IP çägi server.py-de)."""
    try:
        g, v = login_duz(login)
    except ValueError:
        return None
    x = _tap(oka(), g, v)
    if not x or HZ.cak("gir|" + v, 20) or not _ph_ok(p, x["ph"]):
        return None
    if not x.get("akt"):
        raise ValueError("yapyk")
    return x


def _uytget(i, f):
    with _l:
        lst = oka()
        x = _tap(lst, "id", i)
        if not x:
            raise ValueError("tapylmady")
        f(x, lst)
        yaz(lst)
        return x


def _taze_parol(p):
    h = _ph(p)
    return lambda x, lst: x.update(ph=h, tv=x.get("tv", 0) + 1)      # köne girişler ýapylýar


def unut(b):
    """Hasabyň bardygyny ýa ýokdugyny aýtmaýar."""
    g, v = login_duz(b.get("login"))
    if g != "mail" or not mail_bar():
        raise ValueError("mailyok")
    x = _tap(oka(), "mail", v)
    if x and x.get("akt"):
        def isle():
            try:
                _kod_iber("unut", v)
            except ValueError:
                pass
        threading.Thread(target=isle, daemon=True).start()


def taze(b):
    g, v = login_duz(b.get("login"))
    p = _parol(b.get("p"), v)
    if g != "mail":
        raise ValueError("mailyok")
    _kod_ok("unut", v, b.get("kod"))
    x = _tap(oka(), "mail", v)
    if not x or not x.get("akt"):
        raise ValueError("kodkone")
    return _uytget(x["id"], _taze_parol(p))


def _barla_parol(x, p):
    if HZ.cak("pw|" + x["id"], 10, 900):
        raise ValueError("kop")
    if not _ph_ok(p, x["ph"]):
        raise ValueError("koneparol")


def parol(x, b):
    _barla_parol(x, b.get("old"))
    return _uytget(x["id"], _taze_parol(_parol(b.get("p"), x.get("tel") or x.get("mail") or "")))


def ad(x, b):
    n = _ad(b.get("ad"))
    return _uytget(x["id"], lambda y, lst: y.update(ad=n))


def poz(x, b):
    """Hasabymy poz: hasap we ähli bildirişleri (suratlary bilen) doly pozulýar."""
    _barla_parol(x, b.get("p"))
    HZ.eyesi_poz("g:" + x["id"])
    _uytget(x["id"], lambda y, lst: lst.remove(y))


# ---------- TEK ----------
def nomer_barlandy(us, tel):
    if str(us or "").startswith("g:"):
        _uytget(us[2:], lambda x, lst: x.update(tb=(x.get("tb") or []) + ([] if tel in (x.get("tb") or []) else [tel])))


def nomer_barmy(us, tel):
    """Işgär goýan ýa köne (hasapsyz) bildirişde barlag soralmaýar."""
    if not str(us or "").startswith("g:"):
        return True
    x = _tap(oka(), "id", us[2:])
    return bool(x) and tel in (x.get("tb") or [])


def sanaw():
    return [dict(pub(x), tb=x.get("tb") or [], akt=bool(x.get("akt")), gos=x.get("gos", 0)) for x in reversed(oka())]


def karar(b):
    i, k = str(b.get("id") or ""), b.get("k")
    if k == "yap":
        _uytget(i, lambda x, lst: x.update(akt=False, tv=x.get("tv", 0) + 1))
        HZ.eyesi_yap("g:" + i)
    elif k == "ac":
        _uytget(i, lambda x, lst: x.update(akt=True))
    elif k == "parol":
        p = "%08d" % secrets.randbelow(10 ** 8)
        _uytget(i, _taze_parol(p))
        return {"p": p}
    else:
        raise ValueError("amal")
    return {}
