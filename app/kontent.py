"""28.12.2026: KONTENT PLANY (Erkin) - TikTok + Instagram postlarynyň plany. Diňe işgär/admin görýär.
Öň Notionda durýardy; indi esasy ýeri şu, Notiondaky arhiw. Maglumat: /data/kontent.json (Railway diski).
Işgär: «goýuldy» belgisi (kim we haçan bellenendigi ýazylýar). Goşmak / düzetmek / pozmak - diňe admin.
Wagtlar Dubaý wagty: d = "2026-12-29", t = "17:00".
"""
import json, os, re, secrets, threading, time

ROOT = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join("/data" if os.path.isdir("/data") else os.path.join(ROOT, "_market"), "kontent.json")
GOR = ("auk", "cop", "obz", "mus", "sto", "bas")
_l = threading.RLock()

DUZGUN = ["Jiwoý auksion köp bolan her gün auksion karuseli hökman, 17:30-dan öň.",
          "Copart UAE karuseli auksiondan 1 gün öň, agşam 19:00-da. Şol gün jiwoý auksion posty 15:00-da.",
          "Bir karusel TikToka-da, Instagrama-da goýulýar. Stories aýratyn.",
          "Müşderi maşyny postunda müşderiniň razylygy bolmaly, hyzmatdaş kompaniýalaryň ady görkezilmeýär.",
          "«Kim edýär» — teklip, entek ylalaşylmadyk."]

# Ilkinji plan (Notiondan 28.12-de göçürildi: 32 post, hiç biri entek goýulmandy)
_A = "Jiwoý auksion: 10-14 maşyn, başlangyç baha"
_AK = _A + " (auksion köp bolsa)"
_C = "Ertirki auksion, 10-14 maşyn, gymmatdan arzana"
_O = "1 maşyn, wideo (auksion köp bolsa — auksion karusel hökman, obzor başga sagada)"
_M = "Hakyky müşderiniň maşyny: gelen ýa ýoldaky maşyn (müşderiniň razylygy bilen, hyzmatdaş kompaniýa ady ýok)"
_W1 = "Auksiondan 1 gysga wideo + «Şu gün auksion 🔴» + WhatsApp link"
_W2 = "Auksiondan 1-2 kadr + WhatsApp link"
_S3 = "«Býujetiň näçe?» soragy → jogap berenlere DM-de 2-3 wariant"
_S4 = "«Näme soramak isleýäň?» soragy → jogaplar indiki posta"
_S5 = "Bu hepdäniň iň arzan 3 maşyny + WhatsApp link"
_S6 = "2-3 maşyn + «Haýsysy gyzykly?» soragy + WhatsApp link"
# hepdäniň nusgasy: sişenbe -> duşenbe (iki hepde birmeňzeş)
_H = [[("17:00", "auk", "Claude", _A), ("18:00", "sto", "Erkin", _W1)],
      [("15:00", "obz", "Çary", _O), ("19:00", "cop", "Claude", _C), ("19:30", "sto", "Erkin", _S3)],
      [("17:00", "auk", "Claude", _AK), ("18:00", "sto", "Erkin", _W2)],
      [("17:00", "auk", "Claude", _A), ("18:00", "sto", "Erkin", _W2)],
      [("17:00", "mus", "Erkin", _M), ("18:00", "sto", "Erkin", _S4)],
      [("15:00", "auk", "Claude", _A), ("19:00", "cop", "Claude", _C), ("19:30", "sto", "Erkin", _S5)],
      [("17:00", "auk", "Claude", _AK), ("18:00", "sto", "Erkin", _S6)]]
_G = ["2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04",
      "2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08", "2027-01-09", "2027-01-10", "2027-01-11"]


def ilkinji():
    return [{"id": "n%02d%d" % (i, j), "d": g, "t": p[0], "g": p[1], "kim": p[2], "n": p[3], "done": None}
            for i, g in enumerate(_G) for j, p in enumerate(_H[i % 7])]


def oka():
    try:
        with open(JS, encoding="utf-8") as f:
            return json.load(f)["b"]
    except FileNotFoundError:
        return ilkinji()
    # bozuk faýl bolsa ýalňyşlyk ýokary gidýär: üstüne ýazylmaly däl


def yaz(L):
    os.makedirs(os.path.dirname(JS), exist_ok=True)
    L.sort(key=lambda r: (r["d"], r["t"]))
    tmp = JS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"b": L}, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, JS)


def bu_gun():
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 4 * 3600))


def san():
    """Profil plitkasy üçin: şu gün näçe post, näçesi entek goýulmady."""
    L = [r for r in oka() if r["d"] == bu_gun()]
    return {"jemi": len(L), "galan": len([r for r in L if not r.get("done")])}


def _hakyky(v, fmt):
    try:
        time.strptime(v, fmt)
        return True
    except ValueError:
        return False


def get(path, admin, adamlar):
    if path == "/api/kp/san":
        return san()
    if path == "/api/kp/list":
        L = oka()
        kim = list(dict.fromkeys([r["kim"] for r in L if r.get("kim")] + adamlar))
        return {"b": L, "duzgun": DUZGUN, "admin": admin, "kim": kim}
    return None


def post(path, b, admin, ady):
    """ValueError = 400, PermissionError = 403."""
    with _l:
        L = oka()
        r = next((x for x in L if x["id"] == str(b.get("id") or "")), None)
        if path == "/api/kp/belle":
            if not r:
                raise ValueError("Post tapylmady — sahypany täzeläň")
            r["done"] = {"k": ady, "ts": int(time.time())} if b.get("on") else None
            yaz(L)
            return {"r": r}
        if path not in ("/api/kp/yaz", "/api/kp/poz"):
            return None
        if not admin:
            raise PermissionError("Bu diňe admin üçin")
        if path == "/api/kp/poz":
            if not r:
                raise ValueError("Post tapylmady — sahypany täzeläň")
            L.remove(r)
            yaz(L)
            return {}
        d, t, g = str(b.get("d") or ""), str(b.get("t") or ""), str(b.get("g") or "")
        n, kim = str(b.get("n") or "").strip()[:400], str(b.get("kim") or "").strip()[:40]
        if not re.match(r"^\d{4}-\d\d-\d\d$", d) or not _hakyky(d, "%Y-%m-%d"):
            raise ValueError("Senäni saýlaň")
        if not re.match(r"^\d\d:\d\d$", t) or not _hakyky(t, "%H:%M"):
            raise ValueError("Wagty saýlaň")
        if g not in GOR:
            raise ValueError("Görnüşini saýlaň")
        if not n:
            raise ValueError("Näme goýulýandygyny ýazyň")
        if b.get("id") and not r:
            raise ValueError("Post tapylmady — sahypany täzeläň")
        if not r:
            r = {"id": "p" + secrets.token_hex(6), "done": None}
            L.append(r)
        r.update({"d": d, "t": t, "g": g, "kim": kim, "n": n})
        yaz(L)
        return {"r": r}
