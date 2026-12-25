"""24.12.2026: HYZMATLAR - jaý, rent maşyn, ID/wiza, harytlar. Adamlar bildirişi özleri goýýar, TEK tassyklaýar.
Maglumat: /data/hyzmat/hyzmat.json, suratlar /data/hyzmat/surat/ (saýtda /hs/<ad>).
Hasap açmak gerek däl: bildiriş goýana gizlin açar berilýär (telefonynda saklanýar), şonuň bilen ýapýar/uzaldýar.
"""
import hashlib, hmac, json, os, re, secrets, threading, time

ROOT = os.path.dirname(os.path.abspath(__file__))
PAPKA = os.environ.get("HYZMAT_DIR") or ("/data/hyzmat" if os.path.isdir("/data") else os.path.join(ROOT, "_market", "hyzmat"))
JS = os.path.join(PAPKA, "hyzmat.json")
SUR = os.path.join(PAPKA, "surat")
FAYL = re.compile(r"^[0-9a-f]{24}\.(jpg|webp)$")
GUN = 14 * 86400
BOL = ("jay", "rent", "id", "har")
PX = {"jay": "J", "rent": "R", "id": "D", "har": "H"}
ETRAP = ("Deira", "Al Nahda", "Al Qusais", "International City", "Bur Dubai", "Al Barsha", "JVC", "Discovery Gardens", "Başga etrap")
GOR = {"jay": ("Studiýa", "1 otagly", "2 otagly", "3 otagly", "Otag"), "rent": ("Sedan", "Jip", "Minwen"),
       "id": ("Emirates ID", "Wiza", "Emirates prawasy", "CV ýazmak", "Terjime", "Beýleki",
              "ID we wiza", "Prawa", "Wiza uzaltmak", "Maşgala wizasy", "Terjime we dokument"),   # 2-nji setir: köne bildirişler
       "har": ("Iýmit", "Çörek we süýji", "Egin-eşik", "Halyça we el işi", "Başga haryt")}
HYZ = GOR["id"][:6]                                       # 25.12 (Erkin): bir bildirişde birnäçe hyzmat, her birine öz bahasy
KIM = ("Eýesi", "Agent", "Rugsatly firma")
# Dubaýda bölünen otag / koýka bermek we bildirişini goýmak gadagan (2026-njy ýylyň 4-nji kanuny)
GADAGAN = re.compile(r"partition|partişn|партиш|bed\s*-?\s*space|koýka|koyka|койк", re.I)
WIZA_GADAGAN = re.compile(r"garanti|гаранти|guarante|wiza\w*\s*sat|iş\s*wizasy|freelance|frilans|фриланс|рабоч\w*\s+виз", re.I)
PRAWA_GADAGAN = re.compile(r"(synag|ekzamen|imtihan)\w*syz|без\s+(сдачи\s+)?экзамен|(without|no)\s+(an?\s+|any\s+)?(test|exam)|(prawa\w*|прав[аоы]?)\s*(sat|прода)|прода\w*\s+(\w+\s+)?прав|\bgalp|поддел|\bfake", re.I)
SEBAP = ("Rugsat belgisi ýalňyş", "Surat hakyky däl", "Baha ýalňyş", "Gadagan bildiriş")
_l = threading.RLock()
_cak = {}


def oka():
    try:
        d = json.load(open(JS, encoding="utf-8"))
    except FileNotFoundError:
        d = {}
    # bozuk faýl bolsa ýalňyşlyk ýokary gidýär: boş sanaw diýip üstüne ýazylmaly däl
    d.setdefault("n", 100)
    d.setdefault("b", [])
    s = d.setdefault("s", {})
    s.setdefault("acyk", False)                          # bölüm müşderä görünýärmi
    s.setdefault("rug", {k: False for k in BOL})      # rugsat belgisi hökmanmy (Erkin 24.12: häzir hiç ýerde)
    s.setdefault("bol", {k: True for k in BOL})          # haýsy bölümler açyk
    return d


def yaz(d):
    os.makedirs(PAPKA, exist_ok=True)
    tmp = JS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, JS)


def cak(acar, max_n, sek=3600):
    """true = çäkden geçdi (429)."""
    now = time.time()
    with _l:
        if len(_cak) > 5000:
            for k in [k for k, v in _cak.items() if not v or now - v[-1] > 3600]:
                _cak.pop(k, None)
        v = [t for t in _cak.get(acar, []) if now - t < sek]
        if len(v) >= max_n:
            _cak[acar] = v
            return True
        _cak[acar] = v + [now]
    return False


def tel_duz(t):
    s = re.sub(r"\D", "", str(t or ""))
    if s.startswith("00"):
        s = s[2:]
    if len(s) == 10 and s.startswith("05"):
        s = "971" + s[1:]
    elif len(s) == 9 and s.startswith("5"):
        s = "971" + s
    if not 10 <= len(s) <= 15:
        raise ValueError("tel")
    return s


def _iz(x):
    return hashlib.sha256(("tek-hz|" + str(x)).encode()).hexdigest()[:16]


def _t(b, k, n):
    return re.sub(r"[ \t\r\f\v]+", " ", str(b.get(k) or "")).strip()[:n]


def _san(b, k, mx=10000000):
    s = re.sub(r"[^\d.]", "", str(b.get(k) or ""))
    try:
        return max(0, min(mx, int(float(s)))) if s else 0
    except ValueError:
        return 0


def hyzmatlar(b):
    """Bellenen hyzmatlar: [{"t": görnüşi, "p": baha ýa 0, "n": diňe «Beýleki» üçin ady}]."""
    r = []
    for x in b["hy"][:20]:
        if not isinstance(x, dict) or x.get("t") not in HYZ or any(q["t"] == x["t"] for q in r):
            continue
        q = {"t": x["t"], "p": _san(x, "p")}
        if q["t"] == "Beýleki":
            q["n"] = _t(x, "n", 60)
            if len(q["n"]) < 2:
                raise ValueError("doly")
        r.append(q)
    if not r:
        raise ValueError("hyz")
    return sorted(r, key=lambda q: HYZ.index(q["t"]))


def baha(x):
    """Habarlarda baha: hyzmatda baha goýulmadyk bolup biler."""
    if not x["p"]:
        return "bahasy soralýar"
    return "%s AED%s" % (x["p"], "-den" if len(x.get("hy") or []) > 1 else "")


def barla(b, s):
    """Formany barlap arassa ýazgy berýär; ýalňyş bolsa ValueError(kod)."""
    bol = b.get("s")
    if bol not in BOL or not s["bol"].get(bol):
        raise ValueError("bolum")
    g = bool(b.get("g")) and bol != "id"                  # «Gözleýärin»
    r = {"s": bol, "g": g, "t": b.get("t") if b.get("t") in GOR[bol] else "", "e": b.get("e") if b.get("e") in ETRAP else "",
         "p": _san(b, "p"), "ady": _t(b, "ady", 60), "n": _t(b, "n", 600), "tel": tel_duz(b.get("tel"))}
    hy = hyzmatlar(b) if bol == "id" and isinstance(b.get("hy"), list) else None      # hy ýok = köne sahypa
    if hy:
        r.update(hy=hy, t=hy[0]["t"], p=min([q["p"] for q in hy if q["p"]] or [0]))
    if not (r["t"] and r["e"] and (r["p"] or hy) and len(r["ady"]) >= 2):
        raise ValueError("doly")
    if not g:
        r.update({"m": _t(b, "m", 60), "km": _t(b, "km", 40), "dep": _san(b, "dep"), "mon": _san(b, "mon"),
                  "met": _t(b, "met", 50), "un": _t(b, "un", 20), "rug": _t(b, "rug", 40)})
        if hy:
            r["m"] = ", ".join(q.get("n") or q["t"] for q in hy)
        r["meb"] = b.get("meb") if b.get("meb") in ("Mebelli", "Mebelsiz") else ""
        r["bill"] = b.get("bill") if b.get("bill") in ("Hemmesi içinde", "Tok, suw aýratyn") else ""
        if bol == "jay":
            r["who"] = b.get("who") if b.get("who") in KIM else ""
            if not r["who"]:
                raise ValueError("doly")
            if r["t"] == "Otag" and r["who"] != "Rugsatly firma":
                raise ValueError("otag")
        elif not r["m"]:
            raise ValueError("doly")
        if bol == "rent":
            y = _san(b, "y")
            if not 1990 <= y <= time.gmtime().tm_year + 1:
                raise ValueError("doly")
            r["y"] = y
        if s["rug"].get(bol) and len(r["rug"]) < 3:
            raise ValueError("rug")
        ph = [f for f in (b.get("ph") or []) if isinstance(f, str) and FAYL.match(f)][:6]
        r["ph"] = [f for f in dict.fromkeys(ph) if os.path.isfile(os.path.join(SUR, f))]
        if not r["ph"]:
            raise ValueError("surat")
    else:
        r["ph"] = []
    tekst = " ".join(str(v) for v in r.values())
    if GADAGAN.search(tekst):
        raise ValueError("gadagan")
    if bol == "id" and WIZA_GADAGAN.search(tekst):
        raise ValueError("wiza")
    if bol == "id" and PRAWA_GADAGAN.search(tekst):
        raise ValueError("prawa")
    if b.get("jog") is not True:
        raise ValueError("jog")
    return r


def _gorun(x, now=None):
    return x["st"] == "on" and x.get("son", 0) > (now or time.time())


GIZLIN = ("tel", "acar", "ip", "sik", "by", "jog")


def acyk_yazgy(x):
    r = {k: v for k, v in x.items() if k not in GIZLIN}
    r["gun"] = max(0, -(-int(x.get("son", 0) - time.time()) // 86400)) if x.get("son") else 0
    r["sikn"] = 0
    return r


def sanaw(isgar=False):
    d = oka()
    s = d["s"]
    if not s["acyk"] and not isgar:
        return {"acyk": False, "items": []}
    return {"acyk": s["acyk"], "rug": s["rug"], "bol": s["bol"],
            "items": [acyk_yazgy(x) for x in reversed(d["b"]) if _gorun(x) and s["bol"].get(x["s"])]}


def surat_goy(raw):
    if raw[:3] == b"\xff\xd8\xff":
        ext = "jpg"
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        ext = "webp"
    else:
        raise ValueError("surat")
    if len(raw) > 1500 * 1024:
        raise ValueError("uly")
    os.makedirs(SUR, exist_ok=True)
    _arassala()
    ad = secrets.token_hex(12) + "." + ext
    with open(os.path.join(SUR, ad), "wb") as f:
        f.write(raw)
    return ad


def _arassala():
    """Hiç bir bildirişde ýok, 24 sagatdan köne suratlary pozýar."""
    if cak("arassala", 1, 3600):
        return
    with _l:
        bar = {f for x in oka()["b"] for f in x.get("ph") or []}
        for f in os.listdir(SUR):
            p = os.path.join(SUR, f)
            if FAYL.match(f) and f not in bar and time.time() - os.path.getmtime(p) > 86400:
                os.remove(p)


def goy(b, ip):
    with _l:
        d = oka()
        r = barla(b, d["s"])
        isjen = [x for x in d["b"] if x["tel"] == r["tel"] and (x["st"] == "wait" or _gorun(x))]
        if len(isjen) >= 5:
            raise ValueError("kop")
        d["n"] += 1
        acar = secrets.token_urlsafe(18)
        r.update({"id": ("G" if r["g"] else PX[r["s"]]) + "-" + str(d["n"]), "st": "wait", "gos": int(time.time()), "son": 0,
                  "acar": hashlib.sha256(acar.encode()).hexdigest(), "ip": _iz(ip), "jog": int(time.time()), "sik": [], "wa": 0})
        d["b"].append(r)
        yaz(d)
        return r, acar


def _tap(d, i):
    x = next((x for x in d["b"] if x["id"] == str(i or "")), None)
    if not x:
        raise ValueError("tapylmady")
    return x


def _acar_ok(x, a):
    return hmac.compare_digest(x["acar"], hashlib.sha256(str(a or "").encode()).hexdigest())


def menin(b):
    d, a = oka(), b.get("a") if isinstance(b.get("a"), dict) else {}
    return [dict(acyk_yazgy(x), why=x.get("why", ""), gorun=_gorun(x)) for x in reversed(d["b"]) if x["id"] in a and _acar_ok(x, a[x["id"]])]


def amal(b):
    with _l:
        d = oka()
        x = _tap(d, b.get("id"))
        if not _acar_ok(x, b.get("acar")):
            raise ValueError("tapylmady")
        k = b.get("k")
        if k == "yap" and x["st"] == "on":
            x["st"] = "off"
        elif k == "uzalt" and x["st"] in ("on", "off") and x.get("tas"):   # diňe öň tassyklanan bildiriş
            x["st"], x["son"] = "on", int(time.time()) + GUN
        elif k == "poz":
            _poz(d, x)
        else:
            raise ValueError("amal")
        yaz(d)


def _poz(d, x):
    d["b"].remove(x)
    for f in x.get("ph") or []:
        try:
            os.remove(os.path.join(SUR, f))
        except OSError:
            pass


def sikayat(b, ip):
    """2 dürli adamdan şikaýat gelse bildiriş özi gizlenýär. Gaýtarýar: (ýazgy, gizlendimi)."""
    with _l:
        d = oka()
        x = _tap(d, b.get("id"))
        if not _gorun(x):
            raise ValueError("tapylmady")
        if _iz(ip) in x["sik"]:
            return x, False
        x["sik"].append(_iz(ip))
        giz = len(x["sik"]) >= 2
        if giz:
            x["st"] = "wait"
            x["bel"] = "2 şikaýat"
        yaz(d)
        return x, giz


def habarlas(i, wa=True):
    with _l:
        d = oka()
        x = _tap(d, i)
        if not _gorun(x) or not d["s"]["bol"].get(x["s"]):
            raise ValueError("tapylmady")
        x["wa"] = x.get("wa", 0) + 1
        yaz(d)
        return x


def admin():
    d = oka()
    return {"s": d["s"], "items": [dict({k: v for k, v in x.items() if k not in ("acar", "ip", "sik")}, sikn=len(x["sik"]), gorun=_gorun(x)) for x in reversed(d["b"])]}


def karar(b, kim):
    with _l:
        d = oka()
        x = _tap(d, b.get("id"))
        k = b.get("k")
        if k == "ok":
            x.update(st="on", son=int(time.time()) + GUN, tas=int(time.time()), by=str(kim)[:40], sik=[], why="")
            x.pop("bel", None)
        elif k == "no":
            x.update(st="no", why=b.get("why") if b.get("why") in SEBAP else SEBAP[3], by=str(kim)[:40])
            x.pop("tas", None)
        elif k == "poz":
            _poz(d, x)
        else:
            raise ValueError("amal")
        yaz(d)


def sazla(b):
    with _l:
        d = oka()
        s = d["s"]
        if isinstance(b.get("acyk"), bool):
            s["acyk"] = b["acyk"]
        for g in ("rug", "bol"):
            for k, v in (b.get(g) if isinstance(b.get(g), dict) else {}).items():
                if k in BOL and isinstance(v, bool):
                    s[g][k] = v
        yaz(d)
        return s
