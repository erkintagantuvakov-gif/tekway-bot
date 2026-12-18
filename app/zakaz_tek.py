"""ZAKAZLAR — maşyn we zapças zakazlaryny yzarlamak (27.11.2026, Huseýin).

Erkin: «Işgärler login/parol bilen girsin, zakazlary görsünler. Haýsy maşyn
haýsy tapgyrda — şony görsünler. Hem maşyn, hem zapças zakazlary.»

Düzgünler:
  · Ähli topar görýär (kassa, kassir, kosmetika rollary hem).
  · Pul / muhasebe hasaby görünmeýär — diňe müşderiniň býujeti.
  · Tapgyr 1 basyş bilen üýtgeýär, her üýtgeşme TARYH-a özi ýazylýar.
  · 3 gün hereket ýok — sary, 7 gün — gyzyl (diňe açyk zakazlar).
  · Pozmak diňe ýolbaşçy (yonetici).

Wagt Dubaý wagty bilen saklanýar (serwer UTC-de işleýär).
"""
from datetime import datetime, timedelta, date
import os
import sqlite3
import threading
from types import SimpleNamespace

# 18.12 (Erkin): «pul bilen baglanyşyksyz zatlar TEK Auto-da bolsun» — bu modul
# muhasebe/zakazlar.py-dan göçürildi. Baza: /data/zakaz.db (maşyn programmasynyň diski).
# Jogapkärler: u:<TEK Auto ulanyjy id> (users.json), a:<id> logini ýok adam, hemme.
_DB_PATH = os.environ.get("ZK_DB") or os.path.join("/data" if os.path.isdir("/data") else
                                                   os.path.join(os.path.dirname(os.path.abspath(__file__)), "_market"), "zakaz.db")
_wlock = threading.RLock()


def _baglan():
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    c = sqlite3.connect(_DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    return c


db = SimpleNamespace(baglan=_baglan, DB_PATH=_DB_PATH,
                     zurnal_yaz=lambda kim, nam, jik="": print("[zakaz] %s: %s %s" % (kim, nam, jik), flush=True))
# Serwer (server.py) şuny goýýar: işgärleriň sanawy [{"id": "...", "name": "..."}]
ISGARLER = lambda: []

TAPGYR = {
    # 03.12 Erkin: «açyk zakazlar» — müşderä baha/teklip berlenden soň jogaba garaşylýar,
    # töleg gelse ýene biziň işimiz. Şonuň üçin «Teklip/Baha berildi» we «Töleg alyndy» goşuldy.
    "Maşyn": ["Täze", "Gözlenýär", "Tapyldy", "Teklip berildi", "Ylalaşyldy", "Auksionda", "Alyndy",
              "Töleg edildi", "Konteýnerde", "Ýolda", "Geldi", "Tabşyryldy"],
    # 03.12 (2): müşderi «ok» diýdi, ýöne pul ugratmady → «Ylalaşyldy» (töleg garaşylýar)
    "Zapças": ["Sargyt alyndy", "Baha berildi", "Ylalaşyldy", "Töleg alyndy", "Satyn alyndy",
               "Ugradyldy", "Geldi", "Tabşyryldy"],
    # 28.11: «Başga» — Dubaýda gezip ýörkäk gelýän beýleki zakazlar
    # (meselem ikinji el restoran enjamlary).
    "Başga": ["Täze", "Gözlenýär", "Tapyldy", "Baha berildi", "Ylalaşyldy", "Töleg alyndy", "Satyn alyndy",
              "Ugradyldy", "Tabşyryldy"],
}
# 03.12 Erkin: «Bize esasy açyk zakazlar gerek. Ugradylan eýýäm elimizden gitdi.
#   Baha berilip jogaba garaşylýan açyk däl. Baha berlenden soň pul ugradan — açyk.»
# Açyk = ýapyk däl WE aşakdaky «garaşylýar» tapgyrlarda däl (top biziň elimizde).
TOLEG_GAR = "ylalaşyldy — töleg garaşylýar"
GARASYLYAR = {
    "Maşyn": {"Teklip berildi": "müşderiniň jogabyna garaşylýar", "Ylalaşyldy": TOLEG_GAR,
              "Konteýnerde": "ýolda", "Ýolda": "ýolda", "Geldi": "geldi — tabşyrmaly"},
    "Zapças": {"Baha berildi": "müşderiniň jogabyna garaşylýar", "Ylalaşyldy": TOLEG_GAR,
               "Ugradyldy": "ýolda", "Geldi": "geldi — tabşyrmaly"},
    "Başga": {"Baha berildi": "müşderiniň jogabyna garaşylýar", "Ylalaşyldy": TOLEG_GAR,
              "Ugradyldy": "ýolda"},
}
# Açyk tapgyrda indiki iş näme — sanawda kömek ýazgy
ETMELI = {
    "Täze": "gözlege başla", "Gözlenýär": "tap", "Tapyldy": "müşderä teklip ugrat",
    "Sargyt alyndy": "baha tap, müşderä ugrat", "Töleg alyndy": "satyn al",
    "Satyn alyndy": "ugrat",
    "Auksionda": "auksiony yzarla", "Alyndy": "tölegi et", "Töleg edildi": "konteýnere ýükle",
}
SONKY = {"Maşyn": ["Utuldy", "Ýatyryldy"], "Zapças": ["Ýatyryldy"], "Başga": ["Ýatyryldy"]}
IKON = {"Maşyn": "🚗", "Zapças": "🔧", "Başga": "📦"}
ISLEG_AT = {"Maşyn": "Isleýän maşyny", "Zapças": "Haýsy maşyn üçin", "Başga": "Näme gerek"}
YAPYK = ("Tabşyryldy", "Utuldy", "Ýatyryldy")
KANAL = ["WhatsApp", "TikTok", "Telegram", "Instagram", "Telefon",
         "Tanyş arkaly", "Köne müşderi arkaly", "Başga"]
ARKALY_KANAL = ("Tanyş arkaly", "Köne müşderi arkaly")   # şularda «Kim arkaly?» meýdany çykýar
GORNUS = list(TAPGYR.keys())

SARY_GUN, GYZYL_GUN = 3, 7

SCHEMA = """
CREATE TABLE IF NOT EXISTS zakaz (
  id INTEGER PRIMARY KEY,
  no TEXT UNIQUE,
  gornus TEXT NOT NULL DEFAULT 'Maşyn',
  musderi TEXT NOT NULL,
  telefon TEXT DEFAULT '',
  kanal TEXT DEFAULT '',
  musderi_kod TEXT DEFAULT '',
  isleg TEXT DEFAULT '',
  byujet TEXT DEFAULT '',
  masyn_kod TEXT DEFAULT '',
  lot TEXT DEFAULT '',
  vin TEXT DEFAULT '',
  tapgyr TEXT NOT NULL,
  jogapkar_id INTEGER,
  mohlet TEXT DEFAULT '',
  bellik TEXT DEFAULT '',
  doreden_id INTEGER,
  doredilen TEXT,
  tazelenen TEXT,
  tracking TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS zakaz_taryh (
  id INTEGER PRIMARY KEY,
  zakaz_id INTEGER NOT NULL,
  wagt TEXT NOT NULL,
  ulanyjy_id INTEGER,
  ulanyjy TEXT,
  gornus TEXT,
  tekst TEXT
);
CREATE INDEX IF NOT EXISTS ix_zakaz_taryh ON zakaz_taryh(zakaz_id);
CREATE TABLE IF NOT EXISTS zakaz_surat (
  id INTEGER PRIMARY KEY,
  zakaz_id INTEGER NOT NULL,
  fayl TEXT NOT NULL,
  gornus TEXT,
  wagt TEXT,
  ulanyjy_id INTEGER,
  ulanyjy TEXT
);
CREATE INDEX IF NOT EXISTS ix_zakaz_surat ON zakaz_surat(zakaz_id);
CREATE TABLE IF NOT EXISTS zakaz_setir (
  id INTEGER PRIMARY KEY,
  zakaz_id INTEGER NOT NULL,
  ady TEXT NOT NULL,
  mukdar INTEGER DEFAULT 1,
  kod TEXT DEFAULT '',
  bellik TEXT DEFAULT '',
  tayyar INTEGER DEFAULT 0,
  tayyar_wagt TEXT DEFAULT '',
  tayyar_kim TEXT DEFAULT '',
  tertip INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_zakaz_setir ON zakaz_setir(zakaz_id);
CREATE TABLE IF NOT EXISTS zakaz_kanal (
  id INTEGER PRIMARY KEY,
  ady TEXT UNIQUE NOT NULL,
  arkaly INTEGER DEFAULT 0,
  tertip INTEGER DEFAULT 0,
  aktiw INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS zakaz_adam (
  id INTEGER PRIMARY KEY,
  ady TEXT UNIQUE NOT NULL,
  aktiw INTEGER DEFAULT 1
);
"""
HEMME = "hemme"     # «Hemmämiz» — ähli toparyň işi

# Suratlar (27.11 (3)): faýl bazanyň ýanynda — serwerde /data/zakaz_surat (hemişelik disk).
# Telefon suraty brauzerde kiçeldilýär (1600px, JPEG) — serwere ~200-400 KB gelýär.
SURAT_MAX = 8 * 1024 * 1024
SURAT_TUR = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def simdi():
    """Dubaý wagty (UTC+4) — 'YYYY-MM-DD HH:MM'."""
    return (datetime.utcnow() + timedelta(hours=4)).strftime("%Y-%m-%d %H:%M")


def bu_gun():
    return (datetime.utcnow() + timedelta(hours=4)).date()


def gur():
    c = db.baglan()
    c.executescript(SCHEMA)
    # 27.11 (2): birnäçe jogapkär. Açarlar: u:<ulanyjy id>, a:<adam id>, hemme
    kol = [r["name"] for r in c.execute("PRAGMA table_info(zakaz)")]
    # 28.11: «Kim arkaly geldi» (tanyş / köne müşderi). Köne «Tanyş» → «Tanyş arkaly».
    if "arkaly" not in kol:
        c.execute("ALTER TABLE zakaz ADD COLUMN arkaly TEXT DEFAULT ''")
    c.execute("UPDATE zakaz SET kanal='Tanyş arkaly' WHERE kanal='Tanyş'")
    if "jogapkarlar" not in kol:
        c.execute("ALTER TABLE zakaz ADD COLUMN jogapkarlar TEXT DEFAULT ''")
    c.execute("""UPDATE zakaz SET jogapkarlar='u:'||jogapkar_id
                  WHERE IFNULL(jogapkarlar,'')='' AND jogapkar_id IS NOT NULL""")
    # 28.11: kanallar bazada — Erkin özi goşup/aýyryp bilýär. Ilkinji gezek KANAL-dan doldurylýar.
    if c.execute("SELECT COUNT(*) n FROM zakaz_kanal").fetchone()["n"] == 0:
        for i, k in enumerate(KANAL):
            c.execute("INSERT INTO zakaz_kanal(ady,arkaly,tertip) VALUES(?,?,?)",
                      (k, 1 if k in ARKALY_KANAL else 0, i))
    # 18.12: saýtdaky sargyt formasy (/api/lead) şu kanal bilen ýazýar
    c.execute("INSERT OR IGNORE INTO zakaz_kanal(ady,arkaly,tertip) VALUES('Saýt',0,99)")
    # Logini ýok işgärler (Erkin 27.11: «Çary biziň täze işgärimiz»)
    c.execute("INSERT OR IGNORE INTO zakaz_adam(ady) VALUES('Çary')")
    _adam_birlesdir(c)
    c.commit()
    c.close()


def _ad(s):
    return (s or "").strip().lower().replace("ç", "c").replace("ch", "c")


def _adam_birlesdir(c):
    """28.11: logini ýok adama soň login açylsa (meselem Çary), ikisi bir adam bolýar:
    zakazlardaky a:<id> → u:<id>, logini ýok ýazgy gizlenýär."""
    ul = {}
    for x in ISGARLER():
        if x.get("name"):
            ul.setdefault(_ad(x["name"]), x["id"])
    for a in c.execute("SELECT id, ady FROM zakaz_adam WHERE aktiw=1").fetchall():
        uid = ul.get(_ad(a["ady"]))
        if not uid:
            continue
        ak, uk = "a:%d" % a["id"], "u:%s" % uid
        for z in c.execute("SELECT id, jogapkarlar FROM zakaz WHERE ','||IFNULL(jogapkarlar,'')||',' LIKE ?",
                           ("%," + ak + ",%",)).fetchall():
            jg = []
            for k in z["jogapkarlar"].split(","):
                k = uk if k == ak else k
                if k and k not in jg:
                    jg.append(k)
            c.execute("UPDATE zakaz SET jogapkarlar=? WHERE id=?", (",".join(jg), z["id"]))
        c.execute("UPDATE zakaz_adam SET aktiw=0 WHERE id=?", (a["id"],))


# ------------------------------------------------------------------ kanallar
def kanallar(hemmesi=False):
    c = db.baglan()
    r = c.execute("SELECT * FROM zakaz_kanal %s ORDER BY tertip, id"
                  % ("" if hemmesi else "WHERE aktiw=1")).fetchall()
    c.close()
    return [dict(x) for x in r]


def kanal_gos(ady, arkaly, u):
    ady = (ady or "").strip()[:40]
    if not ady:
        raise ValueError("Kanalyň adyny ýaz.")
    c = db.baglan()
    try:
        r = c.execute("SELECT id FROM zakaz_kanal WHERE ady=?", (ady,)).fetchone()
        if r:          # öň aýrylan bolsa — gaýtadan açylýar
            c.execute("UPDATE zakaz_kanal SET aktiw=1, arkaly=? WHERE id=?", (1 if arkaly else 0, r["id"]))
        else:
            t = c.execute("SELECT IFNULL(MAX(tertip),0)+1 t FROM zakaz_kanal").fetchone()["t"]
            c.execute("INSERT INTO zakaz_kanal(ady,arkaly,tertip) VALUES(?,?,?)", (ady, 1 if arkaly else 0, t))
        c.commit()
    finally:
        c.close()
    db.zurnal_yaz(u.get("ady"), "kanal goşdy", ady)


def kanal_uytget(kid, amal, u):
    """amal: 'poz' (aýyr), 'arkaly' (Kim arkaly? aç/ýap), 'yokary' / 'asak' (tertip)."""
    c = db.baglan()
    try:
        r = c.execute("SELECT * FROM zakaz_kanal WHERE id=?", (kid,)).fetchone()
        if not r:
            raise ValueError("Kanal tapylmady.")
        if amal == "poz":
            # Pozulmaýar, gizlenýär — köne zakazlarda kanal ady galýar.
            c.execute("UPDATE zakaz_kanal SET aktiw=0 WHERE id=?", (kid,))
        elif amal == "arkaly":
            c.execute("UPDATE zakaz_kanal SET arkaly=1-arkaly WHERE id=?", (kid,))
        elif amal in ("yokary", "asak"):
            hemme = [x["id"] for x in c.execute(
                "SELECT id FROM zakaz_kanal WHERE aktiw=1 ORDER BY tertip, id")]
            if kid in hemme:
                i = hemme.index(kid)
                j = i - 1 if amal == "yokary" else i + 1
                if 0 <= j < len(hemme):
                    hemme[i], hemme[j] = hemme[j], hemme[i]
                for t, x in enumerate(hemme):
                    c.execute("UPDATE zakaz_kanal SET tertip=? WHERE id=?", (t, x))
        c.commit()
    finally:
        c.close()
    db.zurnal_yaz(u.get("ady"), "kanal " + amal, r["ady"])


def onki_musderiler():
    """Öňki zakazlardaky müşderiler: ady, soňky telefony, karty (bar bolsa)."""
    c = db.baglan()
    r = c.execute("""SELECT musderi ady, telefon, musderi_kod kod, kanal, arkaly, tazelenen FROM zakaz
                      WHERE IFNULL(musderi,'')<>'' ORDER BY tazelenen""").fetchall()
    c.close()
    d = {}
    for x in r:                       # soňky ýazgy öňküsiniň üstüne ýazýar
        a = x["ady"].strip()
        k = d.setdefault(a.lower(), {"ady": a, "tel": "", "kod": "", "kanal": "", "arkaly": ""})
        for ac, sut in (("tel", "telefon"), ("kod", "kod"), ("kanal", "kanal"), ("arkaly", "arkaly")):
            if x[sut]:
                k[ac] = x[sut]
    return list(d.values())


# ------------------------------------------------------------------ okamak
def ulanyjylar():
    return [{"id": x["id"], "ady": x["name"], "doly_ady": x["name"]} for x in ISGARLER()]


def adamlar():
    """Jogapkär saýlamak üçin: [{'acar','ady'}] — TEK Auto işgärleri + logini ýok adamlar."""
    r = [{"acar": "u:%s" % x["id"], "ady": x["name"]} for x in ISGARLER()]
    c = db.baglan()
    _adam_birlesdir(c)          # täze login açylan bolsa — iki gezek görünmesin
    c.commit()
    r += [{"acar": "a:%d" % x["id"], "ady": x["ady"]}
          for x in c.execute("SELECT id, ady FROM zakaz_adam WHERE aktiw=1 ORDER BY ady")]
    c.close()
    return r


def _acar_adlar(c):
    d = {"u:%s" % x["id"]: x["name"] for x in ISGARLER()}
    d.update({"a:%d" % x["id"]: x["ady"] for x in c.execute("SELECT id, ady FROM zakaz_adam")})
    d[HEMME] = "Hemmämiz"
    return d


def _acarlar(t):
    return [a for a in (t or "").split(",") if a]


def _bezeg(z, adlar):
    """Kart üçin goşmaça meýdanlar: jogapkär ady, köneliş, möhlet geçdimi."""
    z = dict(z)
    z["jg"] = _acarlar(z.get("jogapkarlar"))
    z["jg_adlar"] = [adlar.get(a, "?") for a in z["jg"]]
    z["jogapkar"] = ", ".join(z["jg_adlar"])
    z["yapyk"] = z["tapgyr"] in YAPYK
    z["garas"] = GARASYLYAR.get(z["gornus"], {}).get(z["tapgyr"], "")
    z["acyk"] = not z["yapyk"] and not z["garas"]
    z["etmeli"] = ETMELI.get(z["tapgyr"], "") if z["acyk"] else ""
    gun = 0
    try:
        t = datetime.strptime((z.get("tazelenen") or "")[:16], "%Y-%m-%d %H:%M")
        gun = (datetime.utcnow() + timedelta(hours=4) - t).days
    except ValueError:
        pass
    z["gun"] = gun
    z["renk"] = ""
    if not z["yapyk"]:
        if gun >= GYZYL_GUN:
            z["renk"] = "gyzyl"
        elif gun >= SARY_GUN:
            z["renk"] = "sary"
    z["mohlet_gecdi"] = False
    if z.get("mohlet") and not z["yapyk"]:
        try:
            z["mohlet_gecdi"] = date.fromisoformat(z["mohlet"][:10]) < bu_gun()
        except ValueError:
            pass
    tl = TAPGYR.get(z["gornus"], [])
    z["indiki"] = ""
    if z["tapgyr"] in tl:
        i = tl.index(z["tapgyr"])
        if i + 1 < len(tl):
            z["indiki"] = tl[i + 1]
    return z


def _adlar(c):
    return _acar_adlar(c)


def _men_sert(uid):
    """SQL: bu zakaz maňa degişlimi (meniň adym ýa «Hemmämiz»)."""
    return ("(','||IFNULL(jogapkarlar,'')||',' LIKE ? OR ','||IFNULL(jogapkarlar,'')||',' LIKE ?)",
            ["%%,u:%s,%%" % uid, "%%,%s,%%" % HEMME])


def sanaw(gornus=None, jogapkar_id=None, ara="", yapyk_hem=False):
    c = db.baglan()
    kos, par = ["1=1"], []
    if gornus:
        kos.append("gornus=?"); par.append(gornus)
    if jogapkar_id:
        sert, p = _men_sert(jogapkar_id)
        kos.append(sert); par += p
    if not yapyk_hem:
        kos.append("tapgyr NOT IN (%s)" % ",".join("?" * len(YAPYK))); par += list(YAPYK)
    if ara:
        a = "%" + ara.lower() + "%"
        kos.append("""(LOWER(no) LIKE ? OR LOWER(musderi) LIKE ? OR LOWER(isleg) LIKE ?
                       OR LOWER(telefon) LIKE ? OR LOWER(vin) LIKE ? OR LOWER(lot) LIKE ?)""")
        par += [a] * 6
    r = c.execute(f"""SELECT z.*, (SELECT COUNT(*) FROM zakaz_surat s WHERE s.zakaz_id=z.id) surat_sany,
                       (SELECT COUNT(*) FROM zakaz_setir s WHERE s.zakaz_id=z.id) setir_sany,
                       (SELECT COUNT(*) FROM zakaz_setir s WHERE s.zakaz_id=z.id AND s.tayyar=1) setir_tayyar
                       FROM zakaz z WHERE {' AND '.join(kos)} ORDER BY tazelenen DESC""", par).fetchall()
    adlar = _adlar(c)
    c.close()
    return [_bezeg(x, adlar) for x in r]


def yapylanlar(gornus, gun=60):
    """Soňky N günde ýapylan zakazlar (Tabşyryldy / Utuldy / Ýatyryldy)."""
    c = db.baglan()
    serhet = (datetime.utcnow() + timedelta(hours=4) - timedelta(days=gun)).strftime("%Y-%m-%d")
    r = c.execute("""SELECT * FROM zakaz WHERE gornus=? AND tapgyr IN (%s) AND tazelenen>=?
                      ORDER BY tazelenen DESC""" % ",".join("?" * len(YAPYK)),
                  [gornus] + list(YAPYK) + [serhet]).fetchall()
    adlar = _adlar(c)
    c.close()
    return [_bezeg(x, adlar) for x in r]


def al(zid):
    c = db.baglan()
    r = c.execute("SELECT * FROM zakaz WHERE id=?", (zid,)).fetchone()
    if not r:
        c.close()
        return None, []
    adlar = _adlar(c)
    t = c.execute("SELECT * FROM zakaz_taryh WHERE zakaz_id=? ORDER BY id DESC", (zid,)).fetchall()
    sr = c.execute("SELECT * FROM zakaz_surat WHERE zakaz_id=? ORDER BY id", (zid,)).fetchall()
    st = c.execute("SELECT * FROM zakaz_setir WHERE zakaz_id=? ORDER BY tertip, id", (zid,)).fetchall()
    c.close()
    z = _bezeg(r, adlar)
    z["suratlar"] = [dict(x) for x in sr]
    z["setirler"] = [dict(x) for x in st]
    return z, [dict(x) for x in t]


def _acyk_mi(gornus, tapgyr):
    return tapgyr not in YAPYK and tapgyr not in GARASYLYAR.get(gornus, {})


def acyklar(jogapkar_id=None, ara=""):
    """03.12: diňe biziň elimizdäki zakazlar — möhleti geçen we köne galan ýokarda."""
    r = [z for z in sanaw(jogapkar_id=jogapkar_id, ara=ara) if z["acyk"]]
    r.sort(key=lambda z: (not z["mohlet_gecdi"], z["mohlet"] or "9999",
                          z["renk"] != "gyzyl", z["renk"] != "sary", -z["gun"]))
    return r


def sanlar(jogapkar_id=None):
    """Menýu üçin: maňa berlen AÇYK zakazlaryň sany (garaşylýanlar sanalmaýar)."""
    try:
        c = db.baglan()
        sert, p = _men_sert(jogapkar_id)
        r = c.execute("""SELECT gornus, tapgyr FROM zakaz WHERE %s
                          AND tapgyr NOT IN (%s)""" % (sert, ",".join("?" * len(YAPYK))),
                      p + list(YAPYK)).fetchall()
        c.close()
        return sum(1 for x in r if _acyk_mi(x["gornus"], x["tapgyr"]))
    except Exception:
        return 0


def kone_zakazlar():
    """Hasabat üçin: 3+ gün hereketsiz açyk zakazlar."""
    return [z for z in sanaw(yapyk_hem=False) if z["gun"] >= SARY_GUN]


# ------------------------------------------------------------------ ýazmak
def _taryh(c, zid, u, gornus, tekst):
    c.execute("""INSERT INTO zakaz_taryh(zakaz_id,wagt,ulanyjy_id,ulanyjy,gornus,tekst)
                 VALUES(?,?,?,?,?,?)""",
              (zid, simdi(), u.get("id"), u.get("doly") or u.get("ady"), gornus, tekst))


def _no(c):
    enb = 0
    for r in c.execute("SELECT no FROM zakaz WHERE no LIKE 'Z-%'"):
        try:
            enb = max(enb, int(str(r["no"]).split("-")[-1]))
        except ValueError:
            pass
    return "Z-%04d" % (enb + 1)


MEYDANLAR = ("gornus", "musderi", "telefon", "kanal", "musderi_kod", "isleg", "byujet",
             "masyn_kod", "lot", "vin", "jogapkar_id", "jogapkarlar", "mohlet", "bellik",
             "arkaly")
AT = {"musderi": "Müşderi", "telefon": "Telefon", "kanal": "Kanal", "musderi_kod": "Müşderi karty",
      "isleg": "Isleg", "byujet": "Býujet", "masyn_kod": "Maşyn karty", "lot": "Lot", "arkaly": "Kim arkaly",
      "vin": "VIN", "jogapkar_id": "Jogapkär", "jogapkarlar": "Jogapkär",
      "mohlet": "Möhlet", "bellik": "Bellik",
      "gornus": "Görnüş"}


def _arassala(f):
    d = {}
    for k in MEYDANLAR:
        v = f.get(k)
        d[k] = v.strip() if isinstance(v, str) else (v or "")
    d["gornus"] = d["gornus"] if d["gornus"] in TAPGYR else "Maşyn"
    # Jogapkärler: formda «jg» checkbox-lary (birnäçe) + «taze_adam» (logini ýok täze adam)
    jg = [a.strip() for a in (f.getlist("jg") if hasattr(f, "getlist") else (f.get("jg") or []))]
    jg = [a for a in jg if a == HEMME or (a[:2] == "a:" and a[2:].isdigit())
          or (a[:2] == "u:" and a[2:].isalnum() and len(a) <= 42)]
    taze = (f.get("taze_adam") or "").strip()[:60]
    if taze:
        c = db.baglan()
        c.execute("INSERT OR IGNORE INTO zakaz_adam(ady) VALUES(?)", (taze,))
        c.execute("UPDATE zakaz_adam SET aktiw=1 WHERE ady=?", (taze,))
        c.commit()
        jg.append("a:%d" % c.execute("SELECT id FROM zakaz_adam WHERE ady=?", (taze,)).fetchone()["id"])
        c.close()
    if HEMME in jg:
        jg = [HEMME]
    jg = list(dict.fromkeys(jg))
    d["jogapkarlar"] = ",".join(jg)
    d["jogapkar_id"] = None      # TEK Auto-da diňe «jogapkarlar» ulanylýar
    if d["mohlet"]:
        try:
            date.fromisoformat(d["mohlet"][:10])
            d["mohlet"] = d["mohlet"][:10]
        except ValueError:
            d["mohlet"] = ""
    d["vin"] = (d["vin"] or "").upper().replace(" ", "")
    return d


def doret(f, u):
    d = _arassala(f)
    if not d["musderi"]:
        raise ValueError("Müşderiniň ady hökman.")
    c = db.baglan()
    try:
        no = _no(c)
        w = simdi()
        tap = TAPGYR[d["gornus"]][0]
        cur = c.execute(f"""INSERT INTO zakaz(no,tapgyr,doreden_id,doredilen,tazelenen,
                            {','.join(MEYDANLAR)})
                            VALUES(?,?,?,?,?,{','.join('?' * len(MEYDANLAR))})""",
                        [no, tap, u.get("id"), w, w] + [d[k] for k in MEYDANLAR])
        zid = cur.lastrowid
        _taryh(c, zid, u, "doretdi", f"Zakaz açyldy · {tap}")
        # Formdaky «sanaw» — her setirde bir zat. «2x Far» / «Far x2» mukdar hasaplanýar.
        for i, (ady, muk) in enumerate(_sanaw_parse(f.get("sanaw") or "")):
            c.execute("INSERT INTO zakaz_setir(zakaz_id,ady,mukdar,tertip) VALUES(?,?,?,?)",
                      (zid, ady, muk, i))
        c.commit()
    finally:
        c.close()
    db.zurnal_yaz(u.get("ady"), "zakaz açdy", no)
    return zid


def duzelt(zid, f, u):
    d = _arassala(f)
    if not d["musderi"]:
        raise ValueError("Müşderiniň ady hökman.")
    c = db.baglan()
    try:
        kone = c.execute("SELECT * FROM zakaz WHERE id=?", (zid,)).fetchone()
        if not kone:
            raise ValueError("Zakaz tapylmady.")
        adlar = _adlar(c)
        uyt = []
        for k in MEYDANLAR:
            if k in ("gornus", "jogapkar_id"):
                continue          # görnüş üýtgemeýär; jogapkar_id — jogapkarlar-dan gelýär
            a, b = kone[k], d[k]
            if (a or "") != (b or ""):
                if k == "jogapkarlar":
                    aa = ", ".join(adlar.get(x, "?") for x in _acarlar(a)) or "—"
                    bb = ", ".join(adlar.get(x, "?") for x in _acarlar(b)) or "—"
                    uyt.append(f"Jogapkär: {aa} → {bb}")
                elif k == "bellik":
                    uyt.append("Bellik üýtgedildi")
                else:
                    uyt.append(f"{AT[k]}: {a or '—'} → {b or '—'}")
        if uyt:
            sets = ",".join(f"{k}=?" for k in MEYDANLAR if k != "gornus")
            c.execute(f"UPDATE zakaz SET {sets}, tazelenen=? WHERE id=?",
                      [d[k] for k in MEYDANLAR if k != "gornus"] + [simdi(), zid])
            _taryh(c, zid, u, "duzetdi", " · ".join(uyt))
            c.commit()
    finally:
        c.close()


def tapgyr_uytget(zid, taze, u):
    c = db.baglan()
    try:
        z = c.execute("SELECT * FROM zakaz WHERE id=?", (zid,)).fetchone()
        if not z:
            raise ValueError("Zakaz tapylmady.")
        rugsat = TAPGYR.get(z["gornus"], []) + SONKY.get(z["gornus"], [])
        if taze not in rugsat:
            raise ValueError("Nädogry tapgyr.")
        if taze == z["tapgyr"]:
            return
        c.execute("UPDATE zakaz SET tapgyr=?, tazelenen=? WHERE id=?", (taze, simdi(), zid))
        _taryh(c, zid, u, "tapgyr", f"{z['tapgyr']} → {taze}")
        c.commit()
    finally:
        c.close()
    db.zurnal_yaz(u.get("ady"), "zakaz tapgyry", f"{zid}: {taze}")


def bellik_gos(zid, tekst, u):
    tekst = (tekst or "").strip()
    if not tekst:
        return
    c = db.baglan()
    try:
        if not c.execute("SELECT 1 FROM zakaz WHERE id=?", (zid,)).fetchone():
            raise ValueError("Zakaz tapylmady.")
        c.execute("UPDATE zakaz SET tazelenen=? WHERE id=?", (simdi(), zid))
        _taryh(c, zid, u, "bellik", tekst[:1000])
        c.commit()
    finally:
        c.close()


# ------------------------------------------------------------------ sanaw (zapças sanawy)
def _sanaw_parse(tekst):
    import re
    netije = []
    for s in (tekst or "").splitlines():
        s = s.strip(" -•*\t")
        if not s:
            continue
        muk = 1
        m = re.match(r"^(\d{1,3})\s*[xх×]\s*(.+)$", s, re.I) or re.match(r"^(.+?)\s*[xх×]\s*(\d{1,3})$", s, re.I)
        if m:
            a, b = m.groups()
            muk, s = (int(a), b) if a.isdigit() else (int(b), a)
        netije.append((s[:150], max(1, muk)))
    return netije[:100]


def _setir_zakaz(c, sid):
    r = c.execute("SELECT * FROM zakaz_setir WHERE id=?", (sid,)).fetchone()
    if not r:
        raise ValueError("Setir tapylmady.")
    return r


def setir_gos(zid, tekst, u):
    """Bir ýa birnäçe setir (her setirde bir zat)."""
    zatlar = _sanaw_parse(tekst)
    if not zatlar:
        return
    c = db.baglan()
    try:
        if not c.execute("SELECT 1 FROM zakaz WHERE id=?", (zid,)).fetchone():
            raise ValueError("Zakaz tapylmady.")
        t0 = c.execute("SELECT IFNULL(MAX(tertip),0) m FROM zakaz_setir WHERE zakaz_id=?", (zid,)).fetchone()["m"]
        for i, (ady, muk) in enumerate(zatlar):
            c.execute("INSERT INTO zakaz_setir(zakaz_id,ady,mukdar,tertip) VALUES(?,?,?,?)",
                      (zid, ady, muk, t0 + i + 1))
        c.execute("UPDATE zakaz SET tazelenen=? WHERE id=?", (simdi(), zid))
        _taryh(c, zid, u, "sanaw", "Sanawa goşuldy: " + ", ".join(
            (f"{a} ×{m}" if m > 1 else a) for a, m in zatlar))
        c.commit()
    finally:
        c.close()


def setir_belle(sid, u):
    """✓ goýmak / aýyrmak. Gaýtarýar: (zakaz_id, täze ýagdaý)."""
    c = db.baglan()
    try:
        r = _setir_zakaz(c, sid)
        taze = 0 if r["tayyar"] else 1
        c.execute("UPDATE zakaz_setir SET tayyar=?, tayyar_wagt=?, tayyar_kim=? WHERE id=?",
                  (taze, simdi() if taze else "", (u.get("doly") or u.get("ady")) if taze else "", sid))
        c.execute("UPDATE zakaz SET tazelenen=? WHERE id=?", (simdi(), r["zakaz_id"]))
        _taryh(c, r["zakaz_id"], u, "sanaw", ("✓ " if taze else "✗ ") + r["ady"])
        c.commit()
        return r["zakaz_id"], taze
    finally:
        c.close()


def setir_duzelt(sid, f, u):
    c = db.baglan()
    try:
        r = _setir_zakaz(c, sid)
        ady = (f.get("ady") or "").strip()[:150] or r["ady"]
        try:
            muk = max(1, int(f.get("mukdar") or 1))
        except ValueError:
            muk = r["mukdar"]
        kod = (f.get("kod") or "").strip()[:60]
        bel = (f.get("bellik") or "").strip()[:1000]
        uyt = []
        if ady != r["ady"]:
            uyt.append(f"at: {r['ady']} → {ady}")
        if muk != r["mukdar"]:
            uyt.append(f"sany: {r['mukdar']} → {muk}")
        if kod != (r["kod"] or ""):
            uyt.append(f"kod: {kod or '—'}")
        if bel != (r["bellik"] or ""):
            uyt.append("düşündiriş: " + (bel[:80] or "—"))
        if uyt:
            c.execute("UPDATE zakaz_setir SET ady=?, mukdar=?, kod=?, bellik=? WHERE id=?",
                      (ady, muk, kod, bel, sid))
            c.execute("UPDATE zakaz SET tazelenen=? WHERE id=?", (simdi(), r["zakaz_id"]))
            _taryh(c, r["zakaz_id"], u, "sanaw", f"{r['ady']}: " + " · ".join(uyt))
            c.commit()
        return r["zakaz_id"]
    finally:
        c.close()


def setir_poz(sid, u):
    c = db.baglan()
    try:
        r = _setir_zakaz(c, sid)
        c.execute("DELETE FROM zakaz_setir WHERE id=?", (sid,))
        _taryh(c, r["zakaz_id"], u, "sanaw", "Sanawdan aýryldy: " + r["ady"])
        c.commit()
        return r["zakaz_id"]
    finally:
        c.close()


# ------------------------------------------------------------------ suratlar
def surat_papka():
    import os
    p = os.path.join(os.path.dirname(os.path.abspath(db.DB_PATH)), "zakaz_surat")   # /data/zakaz_surat
    os.makedirs(p, exist_ok=True)
    return p


def surat_gos(zid, maglumat, gornus, u):
    import os, secrets
    gornus = (gornus or "").split(";")[0].strip().lower()
    if gornus not in SURAT_TUR:
        raise ValueError("Diňe surat (JPG, PNG, WEBP) goşup bolýar.")
    if not maglumat:
        raise ValueError("Faýl boş.")
    if len(maglumat) > SURAT_MAX:
        raise ValueError("Surat gaty uly (8 MB-dan köp).")
    c = db.baglan()
    try:
        if not c.execute("SELECT 1 FROM zakaz WHERE id=?", (zid,)).fetchone():
            raise ValueError("Zakaz tapylmady.")
        ad = "z%d_%s%s" % (zid, secrets.token_hex(8), SURAT_TUR[gornus])
        with open(os.path.join(surat_papka(), ad), "wb") as fh:
            fh.write(maglumat)
        c.execute("""INSERT INTO zakaz_surat(zakaz_id,fayl,gornus,wagt,ulanyjy_id,ulanyjy)
                     VALUES(?,?,?,?,?,?)""",
                  (zid, ad, gornus, simdi(), u.get("id"), u.get("doly") or u.get("ady")))
        c.execute("UPDATE zakaz SET tazelenen=? WHERE id=?", (simdi(), zid))
        _taryh(c, zid, u, "surat", "Surat goşuldy")
        c.commit()
    finally:
        c.close()


def surat_al(sid):
    """(faýl ýoly, content-type) ýa None."""
    import os
    c = db.baglan()
    r = c.execute("SELECT * FROM zakaz_surat WHERE id=?", (sid,)).fetchone()
    c.close()
    if not r:
        return None
    yol = os.path.join(surat_papka(), os.path.basename(r["fayl"]))
    return (yol, r["gornus"] or "image/jpeg") if os.path.exists(yol) else None


def surat_poz(sid, u, yonetici=False):
    """Diňe goşan adam ýa ýolbaşçy pozup bilýär. Gaýtarýar: zakaz_id ýa None."""
    import os
    c = db.baglan()
    try:
        r = c.execute("SELECT * FROM zakaz_surat WHERE id=?", (sid,)).fetchone()
        if not r:
            return None
        if not yonetici and str(r["ulanyjy_id"]) != str(u.get("id")):
            raise ValueError("Suraty diňe goşan adam ýa Erkin pozup bilýär.")
        c.execute("DELETE FROM zakaz_surat WHERE id=?", (sid,))
        _taryh(c, r["zakaz_id"], u, "surat", "Surat pozuldy")
        c.commit()
        try:
            os.remove(os.path.join(surat_papka(), os.path.basename(r["fayl"])))
        except OSError:
            pass
        return r["zakaz_id"]
    finally:
        c.close()


def poz(zid, u):
    import os
    c = db.baglan()
    for r in c.execute("SELECT fayl FROM zakaz_surat WHERE zakaz_id=?", (zid,)).fetchall():
        try:
            os.remove(os.path.join(surat_papka(), os.path.basename(r["fayl"])))
        except OSError:
            pass
    c.execute("DELETE FROM zakaz_surat WHERE zakaz_id=?", (zid,))
    c.execute("DELETE FROM zakaz_setir WHERE zakaz_id=?", (zid,))
    z = c.execute("SELECT no FROM zakaz WHERE id=?", (zid,)).fetchone()
    c.execute("DELETE FROM zakaz_taryh WHERE zakaz_id=?", (zid,))
    c.execute("DELETE FROM zakaz WHERE id=?", (zid,))
    c.commit()
    c.close()
    db.zurnal_yaz(u.get("ady"), "zakaz pozdy", z["no"] if z else str(zid))


# ------------------------------------------------------------------ rusça (Mişa)
RU = {
    "Zakazlar": "Заказы",
    "Meniň işlerim": "Мои задачи",
    "Maşyn": "Машина",
    "Zapças": "Запчасти",
    "Başga": "Другое",
    "Näme gerek": "Что нужно",
    "Ylalaşyldy": "Договорились",
    "Kanallar": "Каналы",
    "ýazyp başla — bazada bar bolsa çykar": "начни писать — если есть в базе, появится",
    "Ady ýa telefony": "Имя или телефон",
    "Bazada bar": "Есть в базе",
    "ýazyp gözle: model, VIN, kod": "ищи: модель, VIN, код",
    "sazla": "настроить",
    "Tapgyr (status) — üýtgetmek üçin bas": "Этап (статус) — нажми, чтобы изменить",
    "Tapgyr (status)": "Этап (статус)",
    "Indiki": "Дальше",
    "sanawdan aýyrmalymy?": "убрать из списка?",
    "+ Täze zakaz": "+ Новый заказ",
    "Täze zakaz": "Новый заказ",
    "Gözle": "Поиск",
    "Ýapylanlar": "Закрытые",
    "Açyk zakaz ýok": "Открытых заказов нет",
    "Saňa berlen açyk iş ýok": "Открытых задач нет",
    "Müşderi": "Клиент",
    "Telefon": "Телефон",
    "Kanal": "Канал",
    "Isleýän maşyny": "Какую машину хочет",
    "Näme zapças": "Какие запчасти",
    "Býujet": "Бюджет",
    "Jogapkär": "Ответственный",
    "Möhlet": "Срок",
    "Bellik": "Заметка",
    "Lot": "Лот",
    "Maşyn karty": "Карточка машины",
    "Müşderi karty": "Карточка клиента",
    "Görnüş": "Тип",
    "Tapgyr": "Этап",
    "Sakla": "Сохранить",
    "Ýatyr": "Отмена",
    "Yza": "Назад",
    "Ählisini görkez": "Показать все",
    "Gizle": "Скрыть",
    "Ýatda sakla": "Сохранить",
    "Haýsy maşyn üçin": "Для какой машины",
    "Zapçaslar": "Запчасти",
    "Her setirde bir zat": "Каждая строка — одна позиция",
    "sany": "шт.",
    "Ady": "Имя",
    "Zakaz": "Заказ",
    "Goşmaça maglumat": "Доп. информация",
    "Status we möhlet": "Статус и срок",
    "Düzet": "Изменить",
    "Taryh": "История",
    "Bellik goş": "Добавить заметку",
    "Goş": "Добавить",
    "Başga tapgyr": "Другой этап",
    "Indiki tapgyr": "Следующий этап",
    "gün hereket ýok": "дн. без движения",
    "möhlet geçdi": "срок прошёл",
    "Zakaz açyldy": "Заказ создан",
    "Pozmak": "Удалить",
    "hökman": "обязательно",
    "Täze": "Новый", "Gözlenýär": "Ищем", "Tapyldy": "Найдена", "Auksionda": "На аукционе",
    "Alyndy": "Куплена", "Töleg edildi": "Оплачена", "Konteýnerde": "В контейнере",
    "Ýolda": "В пути", "Geldi": "Прибыла", "Tabşyryldy": "Передана",
    "Utuldy": "Проиграна", "Ýatyryldy": "Отменён",
    "Sargyt alyndy": "Заказ принят", "Satyn alyndy": "Куплено", "Ugradyldy": "Отправлено",
    "Teklip berildi": "Предложение отправлено", "Baha berildi": "Цена отправлена",
    "Töleg alyndy": "Оплата получена", "Açyk zakazlar": "Открытые", "Açyk": "Открытые",
    "Garaşylýar": "Ожидание", "gün": "дн.",
    "ylalaşyldy — töleg garaşylýar": "договорились — ждём оплату",
    "müşderiniň jogabyna garaşylýar": "ждём ответа клиента", "ýolda": "в пути",
    "geldi — tabşyrmaly": "прибыло — передать",
    "gözlege başla": "начать поиск", "tap": "найти", "müşderä teklip ugrat": "отправить предложение",
    "baha tap, müşderä ugrat": "узнать цену, отправить клиенту", "satyn al": "купить",
    "ugrat": "отправить", "auksiony yzarla": "следить за аукционом", "tölegi et": "оплатить",
    "konteýnere ýükle": "загрузить в контейнер",
    "Biziň elimizde açyk iş ýok": "Открытых задач нет",
    "Bular açyk däl — top müşderide ýa ýolda": "Это не открытые — ждём клиента или в пути",
    "Ähli zakazlar": "Все заказы",
    "Hemmesi": "Все",
    "— hiç kim —": "— никто —",
    "Hemmämiz": "Все мы",
    "Hemmesi": "Все",
    "Kim arkaly?": "Через кого?",
    "Kim arkaly": "Через кого",
    "meselem: Merdan, Aman aga": "например: Мердан, Аман ага",
    "Maşynyň VIN-i": "VIN машины",
    "Zakaz ýok": "Заказов нет",
    "Täze adam (logini ýok)": "Новый человек (без логина)",
    "birnäçe saýlap bolýar": "можно выбрать несколько",
    "Suratlar": "Фото",
    "Sanaw": "Список",
    "Zapças sanawy": "Список запчастей",
    "Sanaw (her setirde bir zat)": "Список (каждая строка — одна позиция)",
    "Goşmak: her setirde bir zat": "Добавить: каждая строка — одна позиция",
    "Sany": "Кол-во",
    "Kod (OEM / part №)": "Код (OEM / номер детали)",
    "Düşündiriş": "Описание",
    "Aýyr": "Убрать",
    "+ Surat goş": "+ Добавить фото",
    "Ýüklenýär…": "Загружается…",
    "Surat goşuldy": "Фото добавлено",
}


# ------------------------------------------------------------------ göçürmek (18.12)
def bos_mu():
    c = db.baglan()
    try:
        return c.execute("SELECT COUNT(*) n FROM zakaz").fetchone()["n"] == 0
    finally:
        c.close()


def import_et(d, surat_al, ul_acar):
    """Muhasebe-den gelen ähli zakaz maglumatyny şu baza ýazýar (id we nomerler saklanýar).
    d: /api/app/zakaz_export jogaby · surat_al(sid) -> bytes · ul_acar(muhasebe_ady) -> TEK Auto id ýa None."""
    gur()
    c = db.baglan()
    n = {"zakaz": 0, "taryh": 0, "setir": 0, "surat": 0, "surat_yok": 0}
    try:
        for t in ("zakaz", "zakaz_taryh", "zakaz_surat", "zakaz_setir", "zakaz_kanal", "zakaz_adam"):
            c.execute("DELETE FROM %s" % t)
        for a in d.get("adam") or []:
            c.execute("INSERT INTO zakaz_adam(id,ady,aktiw) VALUES(?,?,?)", (a["id"], a["ady"], a.get("aktiw", 1)))
        for k in d.get("kanal") or []:
            c.execute("INSERT INTO zakaz_kanal(id,ady,arkaly,tertip,aktiw) VALUES(?,?,?,?,?)",
                      (k["id"], k["ady"], k.get("arkaly", 0), k.get("tertip", 0), k.get("aktiw", 1)))
        # muhasebe ulanyjysy -> TEK Auto işgäri; tapylmasa «logini ýok adam» bolýar (ady saklanýar)
        acar = {}
        for x in d.get("ulanyjy") or []:
            aid = ul_acar(x.get("ady") or "")
            if aid is not None:
                acar[x["id"]] = ("u:%s" % aid, aid)
            else:
                ad = (x.get("doly_ady") or x.get("ady") or "?").strip()[:60]
                c.execute("INSERT OR IGNORE INTO zakaz_adam(ady) VALUES(?)", (ad,))
                c.execute("UPDATE zakaz_adam SET aktiw=1 WHERE ady=?", (ad,))
                aid2 = c.execute("SELECT id FROM zakaz_adam WHERE ady=?", (ad,)).fetchone()["id"]
                acar[x["id"]] = ("a:%d" % aid2, None)

        def jg_map(s):
            out = []
            for k in (s or "").split(","):
                if k.startswith("u:") and k[2:].isdigit():
                    k = acar.get(int(k[2:]), ("", None))[0]
                if k and k not in out:
                    out.append(k)
            return ",".join(out)

        def uid(v):
            return acar.get(v, ("", None))[1] if isinstance(v, int) else None

        kol = [r["name"] for r in c.execute("PRAGMA table_info(zakaz)")]
        for z in d.get("zakaz") or []:
            z = dict(z)
            z["jogapkarlar"] = jg_map(z.get("jogapkarlar") or "")
            z["jogapkar_id"] = None
            z["doreden_id"] = uid(z.get("doreden_id"))
            ks = [k for k in z if k in kol]
            c.execute("INSERT INTO zakaz(%s) VALUES(%s)" % (",".join(ks), ",".join("?" * len(ks))), [z[k] for k in ks])
            n["zakaz"] += 1
        for t in d.get("taryh") or []:
            c.execute("INSERT INTO zakaz_taryh(id,zakaz_id,wagt,ulanyjy_id,ulanyjy,gornus,tekst) VALUES(?,?,?,?,?,?,?)",
                      (t["id"], t["zakaz_id"], t["wagt"], uid(t.get("ulanyjy_id")), t.get("ulanyjy"), t.get("gornus"), t.get("tekst")))
            n["taryh"] += 1
        for s in d.get("setir") or []:
            c.execute("""INSERT INTO zakaz_setir(id,zakaz_id,ady,mukdar,kod,bellik,tayyar,tayyar_wagt,tayyar_kim,tertip)
                         VALUES(?,?,?,?,?,?,?,?,?,?)""",
                      (s["id"], s["zakaz_id"], s["ady"], s.get("mukdar", 1), s.get("kod", ""), s.get("bellik", ""),
                       s.get("tayyar", 0), s.get("tayyar_wagt", ""), s.get("tayyar_kim", ""), s.get("tertip", 0)))
            n["setir"] += 1
        pap = surat_papka()
        for s in d.get("surat") or []:
            ad = os.path.basename(s["fayl"])
            yol = os.path.join(pap, ad)
            if not os.path.exists(yol):
                b = surat_al(s["id"])
                if not b:
                    n["surat_yok"] += 1
                    continue
                with open(yol, "wb") as fh:
                    fh.write(b)
            c.execute("INSERT INTO zakaz_surat(id,zakaz_id,fayl,gornus,wagt,ulanyjy_id,ulanyjy) VALUES(?,?,?,?,?,?,?)",
                      (s["id"], s["zakaz_id"], ad, s.get("gornus"), s.get("wagt"), uid(s.get("ulanyjy_id")), s.get("ulanyjy")))
            n["surat"] += 1
        _adam_birlesdir(c)
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()
    return n
