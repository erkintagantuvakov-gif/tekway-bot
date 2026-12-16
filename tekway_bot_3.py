#!/usr/bin/env python3
"""
Dubai Auksion | TEK AUTO MARKET - Telegram Bot v4
  - Sene barlagy (kone maglumat gorkezmeya)
  - Alert ulgamy (duwme + awtomat barlag)
  - USD hasap, unikal kod, WhatsApp deep link
"""
import asyncio
import json
import logging
import os
import hashlib
import re
import threading
import time
from pathlib import Path
from urllib.parse import quote
from datetime import datetime, timezone, timedelta

from telegram import (Update, InlineKeyboardButton, InlineKeyboardMarkup,
                      ReplyKeyboardMarkup, KeyboardButton)
from telegram.error import Forbidden
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    TypeHandler,
    filters,
    ContextTypes,
)

# ============================================================
# SAZLAMALAR
# ============================================================
TOKEN = os.environ.get("BOT_TOKEN", "")
TEKWAY_WHATSAPP = "https://wa.me/971522371195"
TEKWAY_TELEGRAM = "https://t.me/+971522371195"

# ============================================================
# 17.11.2026 (Pawel) — BIR BASYSDA: WhatsApp acylya + Erkine habar
# ------------------------------------------------------------
# Telegram duwmesi ya URL bolya (WhatsApp acya, bot bilmeya),
# ya callback bolya (bot bilya, WhatsApp acanok). Ikisi birden
# BIR duwmede bolanok - bu Telegramyn duzgun.
# Cozgut: duwme BIZIN OZ salgymyza gidya (Railway web):
#     /l/<kod>?u=<uid>
#       -> lead yazylya + Erkine Telegram habar
#       -> derrew WhatsApp-a gecirilya (302 redirect)
# Musderi ucin 1 basys: WhatsApp acylya, habar hem gelya.
# PUBLIC_URL goyulmasa - gonumel wa.me duwmesi ishlar (onki yaly),
# habar gelmez, yone hic zat dowulmeya.
# ============================================================
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")
WEB_PORT = int(os.environ.get("PORT", "8080"))
CARS_DB_FILE = Path("cars_database.json")

# 06.12.2026 (Pawel): GitHub-syz maglumat. Woçer bazany tekautomarket.com serwerine ýükleýär,
# bot ony şol ýerden alýar (her 2 min). Live baza repo-dakydan köne däl bolsa - live ulanylýar.
SITE_URL = os.environ.get("SITE_URL", "https://tekautomarket.com").rstrip("/")
LIVE_DB_FILE = (Path("/data") if Path("/data").exists() else Path(".")) / "live_cars_database.json"
_live_ok = [False]


def _db_max_date(p):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return max((str(c.get("date") or "") for c in json.load(f)), default="")
    except Exception:
        return ""


def _live_db_sync():
    import hmac as _hm, urllib.request as _ur, gzip as _gz
    et = ""
    while True:
        try:
            k = _hm.new(os.environ.get("BOT_TOKEN", "").encode(), b"tek-live", hashlib.sha256).hexdigest()[:32]
            rq = _ur.Request(SITE_URL + "/api/live_db", headers={"X-Tek-Bot": k, "If-None-Match": et,
                                                                "User-Agent": "TEK-bot"})
            try:
                r = _ur.urlopen(rq, timeout=60)
                body = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    body = _gz.decompress(body)
                d = json.loads(body.decode("utf-8"))
                if isinstance(d, list) and d:
                    tmp = LIVE_DB_FILE.with_suffix(".tmp")
                    tmp.write_bytes(body)
                    os.replace(tmp, LIVE_DB_FILE)
                    et = r.headers.get("ETag") or ""
            except Exception as e:
                if "304" not in str(e):
                    logger.warning(f"live_db: {e}")
            if LIVE_DB_FILE.exists():
                _live_ok[0] = _db_max_date(LIVE_DB_FILE) >= _db_max_date(CARS_DB_FILE)
        except Exception as e:
            logger.warning(f"live_db sync: {e}")
        time.sleep(120)


def _db_file():
    return LIVE_DB_FILE if (_live_ok[0] and LIVE_DB_FILE.exists()) else CARS_DB_FILE


def _ci_url(img):
    img = (img or "").replace("\\", "/")
    if img.startswith("car_images/"):
        return SITE_URL + "/ci/" + quote(img[len("car_images/"):])
    return ""

# Alert fayllary - Railway Volume bar bolsa /data
_DATA_DIR = Path("/data") if Path("/data").exists() else Path(".")
ALERTS_FILE = _DATA_DIR / "yatlatmas.json"
# 14.11.2026 (Pawel) — GYZYKLANMA (lead) YAZGYSY.
# On "Su masyny gyzyklanyan" duwmesi gonumel WhatsApp salgysydy:
# bot ona basylanyny BILENOKDY. Kim basyp, sonra yazmadyka - Erkin
# asla gormeyardi, hasabat hem yokdy. Indi: duwme callback, basylan
# bada su fayla yazylya + Erkine Telegramda habar gidya + sonra
# musderia WhatsApp duwmesi gorkezilya.
LEADS_FILE = _DATA_DIR / "leads.json"
SENT_FILE = _DATA_DIR / "sent_alerts.json"
USERS_FILE = _DATA_DIR / "users.json"

# ============================================================
# 29.09.2026 — HOWPSUZ (ATOMIK) ÝAZUW + GÜNDELIK ÄTIÝAÇLYK
# ------------------------------------------------------------
# ⚠️ TAPYLAN HOWP (rewiziýa 29.09):
#   Ähli /data faýllary "open(..., 'w')" bilen ýazylýardy.
#   'w' ilki faýly BOŞADÝAR, soň ýazýar. Eger şol pursatda
#   Railway konteýneri öçse (her gije push edilende ÖÇÝÄR!),
#   users.json ýarym ýa-da BOŞ galýar -> load_users() {} gaýtarýar
#   -> 1951 müşderi BIRDEN ÝITÝÄR. Yzyna getirmek mümkin däl.
#
# Çözgüt:
#   1) Ilki .tmp faýla ýaz, fsync et, soň os.replace bilen çalyş.
#      os.replace ATOMIK — ýa köne faýl, ýa täze faýl. Ýarym ýok.
#   2) users.json we yatlatmas.json her gün 1 gezek kopýalanýar:
#      users_2026-09-29.json ... soňky 7 gün saklanýar.
#   3) Faýl bozulan bolsa — iň täze ätiýaçlykdan awtomat dikeldilýär.
# ============================================================
_YEDEK_DIR = _DATA_DIR / "yedek"
_YEDEK_GUN = 7
_yedek_edilen = {}


def _json_yaz(path, data, indent=None):
    """Atomik ýazuw. Şowsuz bolsa köne faýl ZEPERLENMEÝÄR."""
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        return True
    except Exception as e:
        logger.error("_json_yaz(%s): %s", path.name, e)
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass
        return False


def _yedekle(path):
    """Günde 1 gezek nusga al, 7 günden köne nusgalary poz."""
    try:
        path = Path(path)
        if not path.exists() or path.stat().st_size < 5:
            return
        gun = datetime.now(DUBAI_TZ).strftime("%Y-%m-%d")
        if _yedek_edilen.get(path.name) == gun:
            return
        _YEDEK_DIR.mkdir(parents=True, exist_ok=True)
        nusga = _YEDEK_DIR / f"{path.stem}_{gun}{path.suffix}"
        if not nusga.exists():
            nusga.write_bytes(path.read_bytes())
        _yedek_edilen[path.name] = gun
        kone = sorted(_YEDEK_DIR.glob(f"{path.stem}_*{path.suffix}"))
        for f in kone[:-_YEDEK_GUN]:
            try:
                f.unlink()
            except Exception:
                pass
    except Exception as e:
        logger.warning("_yedekle(%s): %s", path, e)


def _json_oka(path, boş=None):
    """Faýl bozulan bolsa iň täze ätiýaçlykdan dikeldýär."""
    path = Path(path)
    boş = {} if boş is None else boş
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error("BOZULAN FAÝL %s: %s — ätiýaçlyk gözlenýär", path.name, e)
    try:
        nusgalar = sorted(_YEDEK_DIR.glob(f"{path.stem}_*{path.suffix}"))
        for n in reversed(nusgalar):
            try:
                with open(n, "r", encoding="utf-8") as f:
                    d = json.load(f)
                logger.error("DIKELDILDI: %s <- %s (%s ýazgy)", path.name, n.name, len(d))
                return d
            except Exception:
                continue
    except Exception:
        pass
    return boş


# Admin - dine su ulanyjy /stats gorup bilya
ADMIN_ID = 8997411258

USD_RATE = 3.67

# --- Thread B: "Oye cenli baha" (Bugalter formulasy) ---
# HAZIR OCHUK. Sebabi: mashyn heniz utulmadyk, anyk baha yok.
# Bugalter anyk formula berende -> SHOW_HOME_PRICE = True et.
HOME_PRICE_EXTRA_USD = 2300
SHOW_HOME_PRICE = False   # True -> kartada gorkezer

DUBAI_TZ = timezone(timedelta(hours=4))

# 20.09.2026 ERKIN: "gije bir topar bildiriş gelýär, biz ýatýarys.
# Sargytlar we beýleki habarlar 08:45-de gelsin."
# PDF-ler 00:30-02:30 aralygynda işlenýär. Şol wagt çykan ähli awtomat
# habarlar (sargyt, müşderi ýatlatmasy, "maglumat taýýar", parser
# duýduryşy) SAKLANYP DURÝAR we 08:45-den soň iberilýär.
# Bu Pawel-a hem ertir ir bazany barlap-düzetmäge wagt berýär.
HABAR_BASLANYAR = (8, 45)    # Dubaý wagty (sagat, minut) — 20.09 Erkin: 09:30 giç, 08:45 et


def habar_wagtymy():
    """08:45-den soň bolsa True. Gijesine awtomat habar ugradylmaýar."""
    now = datetime.now(DUBAI_TZ)
    return (now.hour, now.minute) >= HABAR_BASLANYAR

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# --- ZAKAZ moduly (Notion -> işgärler). Token ýok bolsa dymýar. ---
try:
    import zakaz as ZK
except Exception as _e:          # modul ýok bolsa bot öňki ýaly işlesin
    ZK = None
    logger.warning("zakaz moduly ýüklenmedi: %s", _e)


# ============================================================
# FUZZY GÖZLEG — ýalňyş / türkmençe / rusça ýazga çydamly
# (Erkiniň esasy derdi, board 12.08)
#   "kamry"  -> Camry      "hunday"  -> Hyundai
#   "karola" -> Corolla    "камри"   -> Camry
# ============================================================
import difflib

# türkmen we rus harplary -> latyn
_TM_TRANS = str.maketrans({
    "ý": "y", "Ý": "y", "ş": "s", "Ş": "s", "ç": "c", "Ç": "c",
    "ň": "n", "Ň": "n", "ä": "a", "Ä": "a", "ö": "o", "Ö": "o",
    "ü": "u", "Ü": "u", "ž": "z", "Ž": "z", "ı": "i", "İ": "i",
})
_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def _norm(s):
    """Ýazgyny deňeşdirmäge taýýarla: kiçi harp, diakritika ýok, diňe harp/san."""
    s = (s or "").strip().lower().translate(_TM_TRANS)
    s = "".join(_CYR.get(ch, ch) for ch in s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _norm_kod(s):
    """Model KODLARYNY birmenzesh et: 'F-150', 'F 150', 'f150' -> 'f150'.

    ⚠️ 31.10.2026 — ERKIN TAPDY (hakyky mysal):
        musderi "F150"  yazdy -> bot 1 masyn gorkezdi
        musderi "F-150" yazdy -> bot 5 masyn gorkezdi
    Sebabi: _norm() defisi BOSLUGA owurya ("f-150" -> "f 150"),
    sonun uchin "f150" bilen "f 150" DURLI setir bolup galyardy.

    Bu funksiya dine HARP(1-3) + SAN birleshmesini yelmeshdirya:
        "f 150" -> "f150",  "es 350" -> "es350",  "cx 5" -> "cx5",
        "rav 4" -> "rav4",  "x 5"    -> "x5"
    Beyleki sozlere degmeyar, sonun uchin "gle" -> "wrangler" yaly
    nadogry gabat gelmeler emele gelenok.
    """
    s = _norm(s)
    onki = None
    while s != onki:
        onki = s
        s = re.sub(r"\b([a-z]{1,3}) (\d)", r"\1\2", s)
    return s


# Adam ýazýan görnüş -> hakyky at.  Çepdäki söz NORMALIZE edilen bolmaly.
SYNONYMS = {
    # --- markalar ---
    "hunday": "hyundai", "hunda": "hyundai", "hyunday": "hyundai",
    "hendai": "hyundai", "handai": "hyundai", "hyndai": "hyundai",
    "henday": "hyundai", "hyenday": "hyundai", "hunday i": "hyundai",
    "tayota": "toyota", "toyata": "toyota", "toyot": "toyota",
    "nisan": "nissan", "nissa": "nissan", "nissan": "nissan",
    "kiya": "kia", "kija": "kia",
    "honda": "honda", "honde": "honda",
    "mersedes": "mercedes", "merc": "mercedes", "mers": "mercedes",
    "mercedes benz": "mercedes", "benz": "mercedes",
    "lexsus": "lexus", "leksus": "lexus", "leks": "lexus",
    "shevrole": "chevrolet", "shevrolye": "chevrolet", "chevrole": "chevrolet", "shevrolet": "chevrolet",
    "bmv": "bmw", "beemwe": "bmw",
    "folksvagen": "volkswagen", "folkswagen": "volkswagen", "vw": "volkswagen",
    "mazde": "mazda", "forud": "ford",
    # --- modeller ---
    "kamry": "camry", "kamri": "camry", "camri": "camry", "kemri": "camry",
    "karola": "corolla", "korolla": "corolla", "karolla": "corolla",
    "elantre": "elantra", "elantara": "elantra", "elentra": "elantra",
    "sonate": "sonata", "sanata": "sonata",
    "tuson": "tucson", "taksan": "tucson", "tukson": "tucson",
    "santafe": "santa fe", "santa fe": "santa fe", "santafey": "santa fe",
    "sorenta": "sorento", "sorrento": "sorento",
    "sportaj": "sportage", "sportage": "sportage",
    "altime": "altima", "altyma": "altima",
    "sentre": "sentra", "sentr": "sentra",
    "rogu": "rogue", "rog": "rogue",
    "kiks": "kicks",
    "seltas": "seltos",
    "forte": "forte", "fortey": "forte",
    "karnival": "carnival", "carnaval": "carnival",
    "sivik": "civic", "civik": "civic",
    "akkord": "accord", "akord": "accord",
    "malibu": "malibu", "malybu": "malibu",
    "prius": "prius", "priyus": "prius",
    "land kruzer": "land cruiser", "landkruzer": "land cruiser",
    "kruzak": "land cruiser", "krizer": "land cruiser",
    "prado": "prado", "parado": "prado",
    "hayls": "hilux", "hilaks": "hilux", "haylaks": "hilux",
    "rav": "rav4", "rav 4": "rav4", "raf4": "rav4",
    "haylender": "highlander", "haylander": "highlander",
    "avalon": "avalon", "awalon": "avalon",
    "maksima": "maxima",
    "aksent": "accent", "aksant": "accent",
    "tellurayd": "telluride",
    # --- 29.09.2026: RUSÇA ÝAZYLYŞLAR ---
    # Rus müşderi köpelýär. Kiril latyna öwrülenden soň käbir söz
    # meňzeşlik barlagyndan geçenokdy ("Спортейдж" -> "sporteydj",
    # meňzeşlik 0.70, çäk bolsa 0.78). Aşakdaky sanaw hakyky rus
    # ýazylyşyndan AWTOMAT hasaplandy (_norm bilen barlanan).
    "akcent": "accent", "akkord": "accord", "benc": "mercedes",
    "ekvinoks": "equinox", "eskaleyd": "escalade",
    "folksvagen": "volkswagen", "forranner": "4runner",
    "haylender": "highlander", "henday": "hyundai", "hunday": "hyundai",
    "kadenza": "cadenza", "kamri": "camry", "kaptiva": "captiva",
    "karnival": "carnival", "kashkay": "qashqai", "korolla": "corolla",
    "kreta": "creta", "kruzak": "land cruiser",
    "land kruzer": "land cruiser", "lend kruzer": "land cruiser",
    "leksus": "lexus", "maksima": "maxima", "mersedes": "mercedes",
    "mersedes benc": "mercedes", "odissey": "odyssey",
    "padjero": "pajero", "palisad": "palisade", "pasfaynder": "pathfinder",
    "patrul": "patrol", "pikanto": "picanto", "rav 4": "rav4",
    "rendj rover": "range rover", "renj rover": "range rover",
    "sekvoya": "sequoia", "sekvoyya": "sequoia", "shevrole": "chevrolet",
    "sid": "ceed", "siena": "sienna", "sivik": "civic",
    "sporteydj": "sportage", "taho": "tahoe", "takoma": "tacoma",
    "travers": "traverse", "tuareg": "touareg", "tukson": "tucson",
    "tussan": "tucson",
}


def build_vocab(cars):
    """Bazadaky ähli marka/model sözlerini ýygna."""
    vocab = {}
    for c in cars:
        b = _norm(c.get("brand"))
        m = _norm(c.get("model"))
        for t in ([b] if b else []) + (m.split() if m else []):
            if len(t) >= 3:
                vocab[t] = vocab.get(t, 0) + 1
        if b and m:
            first = m.split()[0]
            if len(first) >= 3:
                key = f"{b} {first}"
                vocab[key] = vocab.get(key, 0) + 1
    return vocab


def fuzzy_find(query, cars, dine_takyk=False):
    """(tapylan_soz, masynlar) gaytarya. Tapmasa (None, []).

    dine_takyk=True  -> DINE sinonim/kiril owrulmesi ishleya,
                        MENZESHLIK (difflib) barlagy ISHLEMEYA.

    ⚠️ 30.09.2026 — NAM UCHIN BU GEREK (Erkin tapdy):
      Menzeshlik barlagy GOZLEG uchin gowy: adam yazya, bot
      "sen sheyle yazdyn, men muny tapdym" diyip GORKEZYA.
      Emma YATLATMA-da ol ALDAYA: bot "senin gozlan
      EXPEDITION masynyn geldi" diyip yazya-da, ashagynda
      BASGA masyn gorkezya.
      Hakyky mysal (30.09 bazasy):
          "CRUZE"   -> Hyundai Santa Cruz     (0.78 menzeshlik)
          "STINGER" -> Corvette Stingray
      Musderi ynamy gidya. Sonun uchin yatlatmada dine
      sinonim/kiril owrulmesi ulanylya - ol 100% ynamly.
    """
    q = _norm(query)
    if not q:
        return None, []

    # 19.08 DUZEDIS — GYSGA MODEL ATLARY
    # Onki kada: 3 harpdan gysga sorag ret edilyardi.
    # Netije: "k5", "x5", "q5", "cx5", "gt" YALY HAKYKY MODELLER
    # hic haçan tapylmaýardy. K5 bolsa in kop soralýan modelleriň biri.
    # Indi: harp+san gornushi (k5, x5, q7, cx9, i8...) gonuden gozlenya.
    if len(q) < 3:
        if re.fullmatch(r'[a-z]{1,2}\d{1,2}', q):
            # 31.10: "cx5" <-> "Cx-5", "x5" <-> "X 5" hem tapylsyn
            _re_q = re.compile(rf'\b{re.escape(q)}\b')
            found = [c for c in cars
                     if _re_q.search(_norm_kod(f"{c.get('brand','')} {c.get('model','')}"))
                     or _re_q.search(_norm(f"{c.get('brand','')} {c.get('model','')}"))]
            if found:
                return q.upper(), found
        return None, []

    # ============================================================
    # 31.10.2026 — GONI GABAT GELME (Erkin tapdy)
    # ------------------------------------------------------------
    # Hakyky mysal:  "F150"  -> 1 masyn,  "F-150" -> 5 masyn.
    # Sebabi 1: _norm() defisi bosluga owurya -> "f 150" != "f150".
    # Sebabi 2: sorag SYNONYMS-de yok bolsa, difflib vocab-dan
    #   in menzesh sozi alyardy. "f 150" uchin ol "150" bolyardy,
    #   netijede Lexus IS 250 / Mercedes GLB 250 yaly masynlar
    #   chykyardy - musderi uchin dushnuksiz.
    # Chozgut: sorag hakyky MARKA ya MODEL ady bolsa, difflib-e
    #   asla gechilmeyar. Model adynyn dine ILKINJI 2 sozi
    #   barlanya - "awd", "fwd", "turbo" yaly bezeg sozleri
    #   bilen gabat gelmez yaly.
    # ============================================================
    qk = _norm_kod(query)
    if len(qk) >= 2:
        _re_q = re.compile(rf"\b{re.escape(qk)}\b")
        goni = []
        for c in cars:
            if qk == _norm_kod(c.get("brand", "")):
                goni.append(c); continue
            m1 = " ".join(_norm(c.get("model", "")).split()[:2])
            m2 = " ".join(_norm_kod(c.get("model", "")).split()[:2])
            if _re_q.search(m1) or _re_q.search(m2):
                goni.append(c)
        if goni:
            return qk.upper(), goni

    # 1. Göni sinonim
    target = SYNONYMS.get(q)

    # 2. Sözme-söz sinonim (mysal "gara kamry" -> "camry")
    if not target:
        for w in q.split():
            if w in SYNONYMS:
                target = SYNONYMS[w]
                break

    # 31.10.2026: KOD GORNUSHLI SORAG DIFFLIB-E BERILMEYA.
    # "f250" yazylanda vocab-dan "250" tapylyp, Lexus Is 250 we
    # Mercedes Glb 250 chykyardy. San takyk gabat gelmeli - chaklama yok.
    # Yokardaky goni gozleg tapmadyk bolsa, diymek bazada beyle masyn yok.
    if not target and re.search(r"\d", qk):
        return None, []

    # 3. Meňzeşlik boýunça (ýalňyş harp, ýitirilen harp)
    if not target and not dine_takyk:
        vocab = build_vocab(cars)
        if not vocab:
            return None, []
        best, score = None, 0.0
        # ⚠️ 30.09.2026 — DINE SANDAN DURAN BOLEK NYSHANA BOLMALY DAL.
        #   Erkin: "Lexus es 350 diyip yazamda basga-basga masynlar cykyar."
        #   Sebabi: "350" hem bolek hokmunde deneshdirilyardi we
        #   vocab-da "350" bar (Gle 350, Rx 350, Is 350...). Netije:
        #   nyshana "350" bolup, MERCEDES Gle 350-em, LEXUS Rx 350-em
        #   gelyardi. San marka-model boyunca PAYLASYLYAN - ol hic zat
        #   anyklamaya. Indi sandan duran bolek gecirilya.
        for cand in vocab:
            for piece in [q] + q.split():
                if len(piece) < 3 or piece.isdigit():
                    continue
                r = difflib.SequenceMatcher(None, piece, cand).ratio()
                # sozun basy den gelse - bal gos
                if cand.startswith(piece[:3]) or piece.startswith(cand[:3]):
                    r += 0.06
                if r > score:
                    best, score = cand, r
        if score >= 0.78:
            target = best

    if not target:
        return None, []

    tn = _norm(target)
    # ⚠️ 30.09.2026 — GYSGA NYSHANA SOZ SERHEDI BILEN GOZLENYA.
    #   On "in" ulanylyardy, yagny bolek hem bolsa gabat gelyardi:
    #       "gle" -> "Jeep WranGLEr"  ← nadogry
    #       "rio" -> "PatRIOt"
    #   5 harpdan gysga nyshanada indi doly soz gerek.
    if len(tn) < 5:
        _re_tn = re.compile(rf"\b{re.escape(tn)}\b")
        found = [c for c in cars
                 if _re_tn.search(_norm(f"{c.get('brand','')} {c.get('model','')}"))]
    else:
        found = [c for c in cars
                 if tn in _norm(f"{c.get('brand','')} {c.get('model','')}")]
    # ---- 31.10.2026: KOD GORNUSHI (F150 == F-150) ----
    # Yokardaky gozleg _norm() boyuncha gidya, ol defisi bosluga owurya.
    # Sonun uchin "f150" soragy "f 150" yazylan masynlary tapmayardy.
    # Bu yerde kod gornushi boyuncha YENE bir gezek gozlenya we
    # netijeler BIRLESHDIRILYA (hic zat yitenok, dine gosulya).
    tnk = _norm_kod(target)
    if tnk and tnk != tn:
        _re_k = re.compile(rf"\b{re.escape(tnk)}\b")
        goshmaca = [c for c in cars
                    if _re_k.search(_norm_kod(f"{c.get('brand','')} {c.get('model','')}"))]
        if goshmaca:
            _bar = {id(c) for c in found}
            found = found + [c for c in goshmaca if id(c) not in _bar]

    if not found:
        # sinonim marka bolsa - dine markadan gozle
        found = [c for c in cars if tn in _norm(c.get("brand", ""))]
    if not found:
        return None, []
    return target, found


# ============================================================
# HOWPSUZLYK KÖMEKÇILERI  (14.08 doly barlag)
# ============================================================
def esc(s):
    """Markdown belgilerini zyýansyzlandyr.

    Sebäp: müşderi `*` ýa `_` ýazsa, ýa OCR model adyna şol belgini goşsa,
    Telegram "Markdown parse error" berýär we HABAR ASLA IBERILMEÝÄR.
    """
    s = str(s or "")
    for ch in ("\\", "_", "*", "[", "]", "`"):
        s = s.replace(ch, "\\" + ch)
    return s


def code_ok(s):
    """`code` bellik ICINDE ulanmak ucin howpsuz tekst.

    20.08: esc() "\\_" goşýardy, Telegram-yn köne Markdown-y bolsa
    entity içinde gaçyrmagy kabul edenok -> habar iberilmeýär.
    Kod belliginde diňe backtick howply — şony aýyrmak ýeterlik.
    """
    return str(s or "").replace("`", "'")


async def _send_md_safe(msg, text, limit=3500, reply_markup=None):
    """Uzyn teksti SETIR araçäginde bölüp iberýär.

    20.08 sapagy — bot näme üçin dymýardy:
      1) Tekst 3800 harpdan bölünende Markdown belgisi ORTASYNDAN kesilýärdi
         (açylan `*` bir bölekde, ýapylany beýlekide) -> "Can't parse entities".
      2) Ýalňyşlyk tutulmaýardy -> habar ASLA iberilmeýärdi, bot dymýardy.

    Indi: setir araçäginde bölünýär, Markdown başartmasa şol bölek
    bellik-siz gaýtadan iberilýär. Bot hiç haçan dymmaly däl.
    """
    parts, cur = [], ""
    for line in str(text).split("\n"):
        if len(cur) + len(line) + 1 > limit and cur:
            parts.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        parts.append(cur)

    for i, p in enumerate(parts):
        # Duwme paneli DIŇE sonky bolege dakylya (24.08)
        rm = reply_markup if i == len(parts) - 1 else None
        try:
            await msg.reply_text(p, parse_mode="Markdown", reply_markup=rm)
        except Exception as e:
            logger.error(f"Markdown basartmady, bellik-siz iberilya: {e}")
            try:
                await msg.reply_text(re.sub(r'[*_`\\]', '', p),
                                     reply_markup=rm)
            except Exception as e2:
                logger.error(f"Habar asla iberilmedi: {e2}")


def cb_data(prefix, text, limit=60):
    """callback_data üçin howpsuz kesme.

    Telegram çägi 64 BAÝT. Rus/türkmen harplary 2 baýt —
    40 harp = 80 baýt -> BadRequest -> düwme döremeýär.
    """
    out = prefix
    for ch in str(text or ""):
        if len((out + ch).encode("utf-8")) > limit:
            break
        out += ch
    return out


# ============================================================
# 29.09.2026 — ŞU GÜNKI AUKSIONLAR: SANAW -> DÜWME  (Erkin)
# ------------------------------------------------------------
# Erkin: "şu günki auksionlar diýenimde diňe spisok çykýar.
#         üstüne basanda göni şol auksiondaky maşynlar görkezilsin."
#
# Mesele: müşderi sanawy görüp, soň markany ELDE ýazmalydy.
# Indi: her auksionyň gapdalynda düwme — basýar, maşynlar gelýär.
#
# ⚠️ callback_data Telegram-da IŇ KÖP 64 BAÝT. Auksion ady +
#    şahamça käwagt ondan uzyn (KHAT AL JAZEERA CARS AUCTION —
#    Sajaa). Şonuň üçin ada däl-de, ondan ýasalan 10 harplyk
#    DURNUKLY AÇAR iberilýär. Bot yzyna bazadan gözläp tapýar.
#    Açar hemişe şol bir at+şahamça üçin şol bir netijäni berýär,
#    şonuň üçin bot gaýtadan açylsa hem köne düwmeler işleýär.
# ============================================================
def auk_acar(a, sh=""):
    """Auksion + şahamça üçin gysga durnukly açar."""
    _t = f"{(a or '').strip()}|{(sh or '').strip()}".upper()
    return hashlib.md5(_t.encode("utf-8")).hexdigest()[:10]


def auk_gysga(a, sh=""):
    """Düwmäniň ýazgysy üçin gysgaldylan at."""
    ad = (a or "").strip()
    ad = re.sub(r'\s*AUCTIONS?\s*$', '', ad, flags=re.I).strip()
    if sh:
        ad = f"{ad} — {sh}"
    return ad or (a or "?")


# Soňky netije (sahypalama üçin). Diňe ýatda, restartda ýitýär — zyýany ýok.
_last_results = {}
MAX_PHOTO_BATCH = 10       # bir gezekde näçe surat
PHOTO_DELAY = 0.35         # suratlaryň arasy (Telegram flood goragy)


# ============================================================
# TEKLIPLER — şu günki bazadan alynýar
# Sebäp (Erkin, 13.08): "Hilux" ýaly ÝOK maşyny teklip etsek,
# müşderi hemişe "tapylmady" görýär -> negatiw duýgy.
# Şoň üçin diňe HAKYKATDAN BAR maşynlar teklip edilýär.
# ============================================================
_JUNK_MODEL = {"cars", "auction", "industrial", "area", "fwd", "awd", "base",
               "below", "avg", "new", "used", "sel", "le", "se", "lx", "ex"}
# Iki sozli modeller - birinji soz yeterlik dal ("Santa" -> "Santa Fe")
_TWO_WORD = {"santa", "land", "grand", "range", "model"}


def _model_name(model):
    parts = (model or "").split()
    if not parts:
        return ""
    if parts[0].lower() in _TWO_WORD and len(parts) > 1:
        return f"{parts[0]} {parts[1]}"
    return parts[0]


def suggest_models(cars, n=6, per_brand=2):
    """Şu gün iň köp bolan modelleri gaýtarýar: ['Camry', 'Elantra', ...]"""
    cnt = {}
    for c in cars:
        m = (c.get("model") or "").strip()
        b = (c.get("brand") or "").strip()
        if not m or not b:
            continue
        first = _model_name(m)
        if len(first) < 2 or first.split()[0].lower() in _JUNK_MODEL:
            continue
        key = (b.title(), first.title())
        cnt[key] = cnt.get(key, 0) + 1

    out, used = [], {}
    for (b, m), _ in sorted(cnt.items(), key=lambda x: -x[1]):
        if used.get(b, 0) >= per_brand:
            continue
        used[b] = used.get(b, 0) + 1
        out.append(m)
        if len(out) >= n:
            break
    return out or ["Camry", "Elantra", "Sonata"]


def suggest_text(cars, n=4):
    s = suggest_models(cars, n)
    return ", ".join(f"*{x}*" for x in s)


def suggest_keyboard(cars, n=6):
    """Basyp gözlär ýaly düwmeler."""
    s = suggest_models(cars, n)
    rows, row = [], []
    for m in s:
        row.append(InlineKeyboardButton(f"🚗 {m}", callback_data=f"find:{m[:30]}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(rows) if rows else None


# ============================================================
# GÖZLEG ÝAZGYSY — näme gözlenýär, näme tapylmaýar
# Maksat: sinonim sanawyny hakyky müşderi ýazgysyna görä ösdürmek
# ============================================================
SEARCH_FILE = _DATA_DIR / "searches.json"


def _load_searches():
    try:
        d = json.loads(SEARCH_FILE.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    d.setdefault("found", {})    # göni tapylan:  "camry": 12
    d.setdefault("fuzzy", {})    # düzedilen:     "kamry>camry": 5
    d.setdefault("none", {})     # TAPYLMADY:     "hilux": 8   <- iň gymmatly
    d.setdefault("last", [])     # soňky 300 gözleg
    return d


def log_search(query, kind, matched=None, n=0):
    """kind: 'found' | 'fuzzy' | 'none'"""
    try:
        q = (query or "").strip()[:40]
        if not q or q.startswith("/"):
            return
        d = _load_searches()
        if kind == "fuzzy" and matched:
            key = f"{q.lower()}>{matched}"
            d["fuzzy"][key] = d["fuzzy"].get(key, 0) + 1
        elif kind == "none":
            d["none"][q.lower()] = d["none"].get(q.lower(), 0) + 1
        else:
            d["found"][q.lower()] = d["found"].get(q.lower(), 0) + 1

        d["last"].append({
            "t": datetime.now(DUBAI_TZ).strftime("%d.%m %H:%M"),
            "q": q, "k": kind, "n": n,
        })
        d["last"] = d["last"][-300:]

        # sanawlar çäksiz ösmesin
        for sec in ("found", "fuzzy", "none"):
            if len(d[sec]) > 400:
                d[sec] = dict(sorted(d[sec].items(), key=lambda x: -x[1])[:300])

        _json_yaz(SEARCH_FILE, d)
    except Exception as e:
        logger.error(f"log_search: {e}")


# ============================================================
# SENE BARLAGY
# ============================================================
def get_today():
    return datetime.now(DUBAI_TZ).strftime("%Y%m%d")


def db_is_fresh(cars):
    if not cars:
        return False
    today = get_today()
    dates = set(str(c.get("date", "")) for c in cars)
    if not dates:
        return False
    return max(dates) == today


NOT_READY_MSG = (
    "⏳ *Bugünki auksion maglumaty entek taýýar däl*\n\n"
    "Adatça her gün irden **07:00-10:00** aralygynda täzelenýär.\n"
    "Biraz soňra ýene synanyşyň.\n\n"
    "📱 Gyssagly sorag bolsa habarlaşyň:"
)


# ============================================================
# DIL (tm / ru) + ÝYL SÜZGÜJI          23.09.2026 — Erkin
# ------------------------------------------------------------
# Erkin: "boty diňe TM müşderiler üçin däl-de beýleki ýurtlar
#         üçinem edesim gelýär. rus dilinde. bota giren wagty
#         ýyl saýlap bilsinler."
#
# Nähili işleýär:
#   1) Ilkinji /start  -> dil soralýar (tm / ru)
#   2) Soň            -> "haýsy ýyldan başlap görkezeýin?"
#   3) Saýlaw users.json-da saklanýar (lang, min_year) — hemişelik.
#   4) Menýuda "🌐 Dil" we "📅 Ýyl" düwmeleri — islendik wagt üýtget.
#
# Süzgüç DIŇE görkezilende işleýär — baza doly durýar.
# KOD boýunça gözleg süzgüje BAGLY DÄL: müşderi TikTok-dan kod bilen
# gelse, ýyl süzgüji sebäpli "tapylmady" diýmeli däl.
# ============================================================
DEFAULT_LANG = "tm"
# 23.09 (agşam): parser indi ÄHLI ýyllary baza salýar, şonuň üçin
# süzgüçde köne ýyllar hem bar. 0 = çäk ýok.
YYL_WARIANTLAR = [0, 2010, 2015, 2018, 2021, 2023, 2025]


def user_lang(uid):
    """Ulanyjynyň dili. Saýlamadyk bolsa None."""
    try:
        u = load_users().get(str(uid)) or {}
        l = u.get("lang")
        return l if l in ("tm", "ru", "en") else None
    except Exception:
        return None


def lang_of(uid):
    """Dil, saýlanmadyk bolsa türkmençe."""
    return user_lang(uid) or DEFAULT_LANG


def user_min_year(uid):
    try:
        u = load_users().get(str(uid)) or {}
        return int(u.get("min_year") or 0)
    except Exception:
        return 0


def set_user_pref(uid, **kw):
    try:
        users = load_users()
        uid = str(uid)
        users.setdefault(uid, {})
        users[uid].update(kw)
        save_users(users)
    except Exception as e:
        logger.error("set_user_pref: %s", e)


# 30.09.2026 — "Ähli ýyllary görkez" düwmesi basylanda müşderi
# soragyny GAÝTADAN ÝAZMAZ ÝALY, soňky sorag RAM-da saklanýar.
# Diňe soňky 60 adam — ýat dolmasyn (send_batch-daky ýaly kada).
_son_gozleg = {}


def suzgucle(cars, uid):
    """Ulanyjynyň saýlan ýylyndan pes maşynlary aýyrýar."""
    y = user_min_year(uid)
    if not y:
        return cars
    out = []
    for c in cars:
        try:
            if int(c.get("year") or 0) >= y:
                out.append(c)
        except Exception:
            out.append(c)
    return out


_RU_MASYN = ("машина", "машины", "машин")
_RU_AUKSION = ("аукцион", "аукциона", "аукционов")
_RU_AYLAR = ["января", "февраля", "марта", "апреля", "мая", "июня",
             "июля", "августа", "сентября", "октября", "ноября", "декабря"]
_RU_GUNLER = ["понедельник", "вторник", "среда", "четверг",
              "пятница", "суббота", "воскресенье"]


def _ru_plural(n, forms):
    """1 машина · 2 машины · 5 машин"""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return forms[0]
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return forms[1]
    return forms[2]


def w_car(lang, n):
    if lang == "ru":
        return _ru_plural(n, _RU_MASYN)
    if lang == "en":
        return "car" if int(n) == 1 else "cars"
    return "maşyn"


def w_auc(lang, n):
    if lang == "ru":
        return _ru_plural(n, _RU_AUKSION)
    if lang == "en":
        return "auction" if int(n) == 1 else "auctions"
    return "auksion"


def T(lang, key, **kw):
    d = TEXTS.get(key) or {}
    s = d.get(lang) or d.get("tm") or key
    try:
        return s.format(**kw) if kw else s
    except Exception:
        return s


def dil_duwmeler():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🇹🇲 Türkmençe", callback_data="lang:tm")],
        [InlineKeyboardButton("🇷🇺 Русский", callback_data="lang:ru")],
        [InlineKeyboardButton("🇬🇧 English", callback_data="lang:en")],
    ])


def yyl_duwmeler(lang):
    rows = []
    for y in YYL_WARIANTLAR:
        label = T(lang, "yyl_hemmesi") if not y else T(lang, "yyl_dan", y=y)
        rows.append([InlineKeyboardButton(label, callback_data=f"yyl:{y}")])
    return InlineKeyboardMarkup(rows)


def esasy_menyu(lang):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(T(lang, "menu_search"), callback_data="search")],
        [InlineKeyboardButton(T(lang, "menu_auction"), callback_data="auction")],
        [InlineKeyboardButton(T(lang, "menu_alerts"), callback_data="myalerts")],
        [InlineKeyboardButton(T(lang, "menu_year"), callback_data="setyear"),
         InlineKeyboardButton(T(lang, "menu_country"), callback_data="setcountry"),
         InlineKeyboardButton(T(lang, "menu_lang"), callback_data="setlang")],
        [InlineKeyboardButton(T(lang, "menu_contact"), callback_data="contact")],
    ])


TEXTS = {
    # --- dil / ýyl ---
    "choose_lang": {
        "tm": "🌐 *Dil saýlaň / Выберите язык*",
        "ru": "🌐 *Dil saýlaň / Выберите язык*",
    },
    "yyl_hemmesi": {"tm": "Ähli ýyllar", "ru": "Все годы"},
    "yyl_dan": {"tm": "{y}-den ýokary", "ru": "От {y} года"},
    "choose_year": {
        "tm": "📅 *Haýsy ýyldan başlap görkezeýin?*\n\n"
              "_Soň islendik wagt menýudan üýtgedip bilersiňiz._",
        "ru": "📅 *С какого года показывать машины?*\n\n"
              "_Позже можно изменить в меню в любой момент._",
    },
    "year_saved_all": {
        "tm": "✅ Ähli ýyllar görkeziler.",
        "ru": "✅ Показываю машины всех годов.",
    },
    "year_saved": {
        "tm": "✅ Indi diňe *{y}* we ondan täze maşynlar görkeziler.",
        "ru": "✅ Теперь показываю только машины *{y}* года и новее.",
    },
    "lang_saved": {
        "tm": "✅ Dil: *Türkmençe*",
        "ru": "✅ Язык: *Русский*",
    },
    # --- menýu ---
    "menu_search": {"tm": "🚗 Maşyn gözle", "ru": "🚗 Поиск машины"},
    "menu_auction": {"tm": "🏢 Auksion gözle", "ru": "🏢 Поиск по аукциону"},
    "menu_alerts": {"tm": "🔔 Ýatlatmalarym", "ru": "🔔 Мои напоминания"},
    "menu_contact": {"tm": "📱 Habarlaşmak", "ru": "📱 Связаться"},
    "menu_lang": {"tm": "🌐 Dil", "ru": "🌐 Язык"},
    "menu_year": {"tm": "📅 Ýyl", "ru": "📅 Год"},
    # --- start / help ---
    "start": {
        "tm": "🚗 *Dubai Auksion | TEK AUTO MARKET*\n\n"
              "Salam! Men şu günki Dubaý auksionlarynyň maşynlaryny gözlemäge kömek edýärin.\n\n"
              "📌 Nähili ulanmaly:\n"
              "• Maşyn adyny ýaz — meselem: {ex}\n"
              "• Auksion adyny ýaz — meselem: *Marhaba*, *Nojoom*\n"
              "• Ýalňyş ýazsaň-da düşünýärin (`kamry`, `hunday`)\n"
              "• Maşyn tapylmasa — düwme bilen ýatlatma goý\n"
              "• /help — ähli komandalar",
        "ru": "🚗 *Dubai Auksion | TEK AUTO MARKET*\n\n"
              "Здравствуйте! Я помогаю искать машины на сегодняшних аукционах Дубая и Шарджи.\n\n"
              "📌 Как пользоваться:\n"
              "• Напишите марку или модель — например: {ex}\n"
              "• Или название аукциона — например: *Marhaba*, *Nojoom*\n"
              "• Понимаю и с ошибками, и по-русски (`камри`, `хендай`)\n"
              "• Если машины нет — поставьте напоминание кнопкой\n"
              "• /help — все команды",
    },
    "help": {
        "tm": "📋 *Komandalar:*\n\n"
              "🚗 *Maşyn gözlemek:* {ex}\n"
              "🏢 *Auksion gözlemek:* {exa}\n"
              "🔎 Ýalňyş ýazsaň-da düşünýärin: `kamry`, `hunday`\n"
              "🆔 *Kod boýunça:* `0813-013`\n\n"
              "🔔 *Ýatlatma:* maşyn tapylmasa — düwmä bas\n"
              "📋 */myalerts* — ýatlatmalarym\n"
              "❌ */delalert Camry* — ýatlatmany poz\n"
              "❌ */delalert all* — hemmesini poz\n\n"
              "📊 */today* — şu günki ýagdaý\n"
              "🌐 */dil* — dili üýtget\n"
              "📅 */yyl* — ýyl süzgüji\n"
              "🌍 */yurt* — ýurt\n"
              "📱 */contact* — habarlaş",
        "ru": "📋 *Команды:*\n\n"
              "🚗 *Поиск машины:* {ex}\n"
              "🏢 *Поиск аукциона:* {exa}\n"
              "🔎 Понимаю с ошибками и по-русски: `камри`, `хендай`\n"
              "🆔 *По коду:* `0813-013`\n\n"
              "🔔 *Напоминание:* если машины нет — нажмите кнопку\n"
              "📋 */myalerts* — мои напоминания\n"
              "❌ */delalert Camry* — удалить напоминание\n"
              "❌ */delalert all* — удалить все\n\n"
              "📊 */today* — что сегодня на аукционах\n"
              "🌐 */dil* — сменить язык\n"
              "📅 */yyl* — фильтр по году\n"
              "🌍 */yurt* — страна\n"
              "📱 */contact* — связаться",
    },
    "not_ready": {
        "tm": "⏳ *Bugünki auksion maglumaty entek taýýar däl*\n\n"
              "Adatça her gün irden **07:00-10:00** aralygynda täzelenýär.\n"
              "Biraz soňra ýene synanyşyň.\n\n"
              "📱 Gyssagly sorag bolsa habarlaşyň:",
        "ru": "⏳ *Данные сегодняшних аукционов ещё не готовы*\n\n"
              "Обычно они обновляются каждое утро с **07:00 до 10:00** (время Дубая).\n"
              "Попробуйте чуть позже.\n\n"
              "📱 Если вопрос срочный — напишите нам:",
    },
    # --- today ---
    "today_title": {
        "tm": "📅 *Şu günki auksionlar*\n\n",
        "ru": "📅 *Сегодняшние аукционы:*\n\n",
    },
    "today_cars": {"tm": "{n} maşyn", "ru": "{n} {w}"},
    "today_total": {
        "tm": "✅ Jemi: *{n} maşyn*  ·  {a} auksion",
        "ru": "✅ Всего: *{n} {w}*  ·  {a} {wa}",
    },
    # 29.09: duwmeler goshuldy - musderi name etmelidigini bilsin
    "today_tap": {
        "tm": "\n\n👇 Auksionyň üstüne bas — maşynlar görkeziler",
        "ru": "\n\n👇 Нажмите на аукцион — покажу машины",
    },
    "today_empty_year": {
        "tm": "📭 Siziň ýyl süzgüjiňize ({y}+) görä şu gün maşyn ýok.\n\n"
              "Süzgüji üýtgetmek: /yyl",
        "ru": "📭 По вашему фильтру ({y}+) сегодня машин нет.\n\n"
              "Изменить фильтр: /yyl",
    },
    # --- kart ---
    "cap_time_both": {
        "tm": "🕐 Auksion: {d}, {t} (Dubaý wagty)",
        "ru": "🕐 Аукцион: {d}, {t} (время Дубая)",
    },
    "cap_time_date": {"tm": "📅 Auksion: {d}", "ru": "📅 Аукцион: {d}"},
    "cap_time_time": {
        "tm": "🕐 Auksion: {t} (Dubaý wagty)",
        "ru": "🕐 Аукцион: {t} (время Дубая)",
    },
    "cap_price": {
        "tm": "💰 Başlanýan bahasy: *{usd:,} USD* ({aed} AED)",
        "ru": "💰 Стартовая цена: *{usd:,} USD* ({aed} AED)",
    },
    "cap_home": {
        "tm": "🏠 Öýe çenli: ~*{usd:,} USD*-dan",
        "ru": "🏠 С доставкой: ~*{usd:,} USD*",
    },
    "cap_code": {"tm": "🆔 Kod: `{code}`", "ru": "🆔 Код: `{code}`"},
    "wa_btn": {
        "tm": "🚗 Şu maşyny gyzyklanýan",
        "ru": "🚗 Интересует эта машина",
    },
    "lead_ok": {
        "tm": "✅ Gyzyklanmaňyz bellige alyndy.\n\n"
              "Indi WhatsApp-da ýazyşalyň — düwmä basyň 👇",
        "ru": "✅ Ваш интерес записан.\n\n"
              "Теперь напишите нам в WhatsApp — нажмите кнопку 👇",
    },
    "lead_gone": {
        "tm": "📭 Bu maşyn indi bazada ýok (baza täzelendi).\n\n"
              "WhatsApp-a ýazyp sorap bilersiňiz 👇",
        "ru": "📭 Этой машины больше нет в базе (база обновилась).\n\n"
              "Можете спросить в WhatsApp 👇",
    },
    "wa_hello": {
        "tm": "Salam! Şu maşyny gyzyklanýan:",
        "ru": "Здравствуйте! Меня интересует эта машина:",
    },
    "wa_code": {"tm": "🆔 Kod: {code}", "ru": "🆔 Код: {code}"},
    "wa_price": {
        "tm": "💰 Başlanýan bahasy: {usd:,} USD ({aed} AED)",
        "ru": "💰 Стартовая цена: {usd:,} USD ({aed} AED)",
    },
    # 25.11.2026 (Pawel) — KONE SSYLKA MESELESI.
    #   Musderi duwma basanda WhatsApp teksti ONUN telefonynda DRAFT
    #   bolup galyar — ol ony 3 gun sonam iberip bilyar (24.11-de
    #   21.11-in masyny geldi). Bot ol wagt "indi bazada yok" diyip
    #   bilenok, sebabi tekst eyyam yasalan. Sonun ucin tekstin
    #   ozune senesi yazylya.
    "wa_expire": {
        "tm": "⚠️ Bu baha diňe {d} auksiony üçin. Başga günde baha üýtgeýär.",
        "ru": "⚠️ Эта цена только для аукциона {d}. В другой день цена меняется.",
    },
    # --- sanaw ---
    "batch_shown": {
        "tm": "📋 *{sent}/{total}* görkezildi.  Ýene *{left}* maşyn bar.\n\n"
              "_Has takyk ýazsaň az çykar — meselem `Camry 2023`._",
        "ru": "📋 Показано *{sent}/{total}*.  Ещё *{left}* машин.\n\n"
              "_Напишите точнее — например `Camry 2023`._",
    },
    "batch_more": {"tm": "⬇️ Ýene {n} görkez", "ru": "⬇️ Показать ещё {n}"},
    "batch_wa": {"tm": "📱 WhatsApp-a ýaz", "ru": "📱 Написать в WhatsApp"},
    "batch_all": {
        "tm": "✅ Hemmesi görkezildi — *{n}* maşyn.",
        "ru": "✅ Показаны все — *{n}* {w}.",
    },
    # --- gözleg ---
    "found": {
        "tm": "🚗 *'{q}'* — {n} maşyn tapyldy:",
        "ru": "🚗 *'{q}'* — найдено {n} {w}:",
    },
    "found_fuzzy": {
        "tm": "🔎 *{s}* diýip düşündim — {n} maşyn tapyldy:",
        "ru": "🔎 Понял как *{s}* — найдено {n} {w}:",
    },
    "not_found": {
        "tm": "📭 *'{q}'* şu gün ýok.\n\nÇykanda habar bermegimi isleýäňizmi?",
        "ru": "📭 *'{q}'* сегодня нет.\n\nСообщить, когда появится?",
    },
    "not_found_year": {
        "tm": "📭 *'{q}'* şu gün ýok — ýa-da siziň ýyl süzgüjiňizden ({y}+) pes.\n\n"
              "Süzgüji üýtgetmek: /yyl",
        "ru": "📭 *'{q}'* сегодня нет — или машина старше вашего фильтра ({y}+).\n\n"
              "Изменить фильтр: /yyl",
    },
    # 30.09.2026 — sorag doly tapylmady, dine bir bolegi tapyldy.
    "found_partial": {
        "tm": "📭 *'{q}'* takyk tapylmady.\n\n"
              "🔎 *{s}* boýunça {n} maşyn bar — şolary görkezýärin:",
        "ru": "📭 *'{q}'* точно не найдено.\n\n"
              "🔎 По *{s}* есть {n} {w} — показываю их:",
    },
    # 30.09.2026 — gozleg tapdy, yone ULANYJYNYN YYL SUZGUJI aýyrdy.
    "found_but_year": {
        "tm": "🔎 *'{q}'* — şu gün *{n}* sany bar.\n\n"
              "⚠️ Ýöne olaryň ählisi siziň ýyl süzgüjiňizden (*{y}+*) köne:\n"
              "_{ys}_\n\n"
              "Görmek üçin süzgüji aýryp bilersiňiz 👇",
        "ru": "🔎 *'{q}'* — сегодня есть *{n}* шт.\n\n"
              "⚠️ Но все они старше вашего фильтра (*{y}+*):\n"
              "_{ys}_\n\n"
              "Чтобы увидеть — снимите фильтр 👇",
    },
    "show_all_years_btn": {
        "tm": "📅 Ähli ýyllary görkez",
        "ru": "📅 Показать все годы",
    },
    "alert_btn": {
        "tm": "🔔 '{q}' çykanda habar ber",
        "ru": "🔔 Сообщить, когда появится '{q}'",
    },
    "code_found": {"tm": "🆔 *{code}* — tapyldy:", "ru": "🆔 *{code}* — найдено:"},
    "code_old": {
        "tm": "🆔 *{code}* — tapyldy\n\n"
              "⚠️ Bu maşyn *{d}* auksionyndan. Şol auksion geçdi.\n"
              "Goşmaça soragyňyz bolsa WhatsApp-a ýazyň 👇",
        "ru": "🆔 *{code}* — найдено\n\n"
              "⚠️ Эта машина с аукциона *{d}*. Тот аукцион уже прошёл.\n"
              "Если есть вопросы — напишите в WhatsApp 👇",
    },
    "code_none": {
        "tm": "📭 *{code}* kody bilen maşyn tapylmady.\n\n"
              "Kody ýene bir gezek barlaň — kartda ýazylan görnüşde ýazyň.",
        "ru": "📭 Машина с кодом *{code}* не найдена.\n\n"
              "Проверьте код — напишите его так, как указано на карточке.",
    },
    "auction_none": {
        "tm": "📭 {a}-da şu gün maşyn ýok.",
        "ru": "📭 На {a} сегодня машин нет.",
    },
    "auction_found": {
        "tm": "🏢 *{a}* — {n} maşyn tapyldy:",
        "ru": "🏢 *{a}* — найдено {n} {w}:",
    },
    "search_prompt": {
        "tm": "🚗 *Haýsy maşyny gözleýäň?*\n\n"
              "Adyny ýaz ýa aşakdakylardan bir düwmä bas.\n"
              "_Şu gün iň köp bar bolanlar:_",
        "ru": "🚗 *Какую машину ищете?*\n\n"
              "Напишите название или нажмите кнопку ниже.\n"
              "_Сегодня больше всего:_",
    },
    "auction_prompt": {
        "tm": "🏢 *Haýsy auksiony gözleýäň?*\n\nŞu gün bar bolanlar:\n",
        "ru": "🏢 *Какой аукцион ищете?*\n\nСегодня работают:\n",
    },
    "auction_prompt_end": {
        "tm": "\nAdyny ýaz — meselem: `Marhaba`",
        "ru": "\nНапишите название — например: `Marhaba`",
    },
    "more_lost": {
        "tm": "🔄 Gözleg ýatdan çykdy. Maşyn adyny täzeden ýazaý.",
        "ru": "🔄 Поиск устарел. Напишите название машины ещё раз.",
    },
    "contact_title": {
        "tm": "📱 *TEK AUTO MARKET* bilen habarlaş:",
        "ru": "📱 Связаться с *TEK AUTO MARKET*:",
    },
    # --- ýatlatma ---
    "alert_set": {
        "tm": "✅ Ýatlatma goýuldy: *{q}*\n\n"
              "Şol maşyn çykanda size habar bererin.\nÝatlatmalar: /myalerts",
        "ru": "✅ Напоминание сохранено: *{q}*\n\n"
              "Сообщу, когда эта машина появится.\nМои напоминания: /myalerts",
    },
    "alert_exists": {
        "tm": "ℹ️ *{q}* üçin ýatlatma eýýäm bar.",
        "ru": "ℹ️ Напоминание для *{q}* уже есть.",
    },
    "alerts_empty": {
        "tm": "🔔 Sizde ýatlatma ýok.\n\nMaşyn gözläniňizde tapylmasa — düwme bilen goýup bilersiňiz.",
        "ru": "🔔 У вас нет напоминаний.\n\nЕсли машина не найдена — поставьте напоминание кнопкой.",
    },
    "alerts_title": {
        "tm": "🔔 *Siziň ýatlatmalaryňyz:*\n\n",
        "ru": "🔔 *Ваши напоминания:*\n\n",
    },
    "alerts_del": {
        "tm": "\n❌ Pozmak: `/delalert <ady>`",
        "ru": "\n❌ Удалить: `/delalert <название>`",
    },
    "alert_hit": {
        "tm": "🔔 *Ýatlatma!*\n\nSiziň gözlän maşynyňyz *{q}* şu gün auksionda bar!\nJemi: *{n}* sany",
        "ru": "🔔 *Напоминание!*\n\nМашина, которую вы искали — *{q}* — сегодня на аукционе!\nВсего: *{n}* шт.",
    },
    # 30.09.2026 — ÝATLATMA SÖZI BILEN TAPYLAN SÖZ DEŇ DÄL BOLSA.
    # Mysal: müşderi "Камри" ýazypdyr, bazada "Camry". Öň habarda
    # diňe "Камри" ýazylýardy, kartda bolsa "Toyota Camry" — müşderi
    # "bot başga maşyn görkezýär" diýip düşünýärdi. Indi ikisem bar.
    "alert_hit_alias": {
        "tm": "🔔 *Ýatlatma!*\n\nSiz *{q}* diýip ýazypdyňyz — "
              "bazada ol *{s}*.\nŞu gün auksionda *{n}* sany bar!",
        "ru": "🔔 *Напоминание!*\n\nВы искали *{q}* — "
              "в базе это *{s}*.\nСегодня на аукционе *{n}* шт.!",
    },
    # 29.09.2026 REWIZ — ÖŇ DIŇE TÜRKMENÇE ÝAZYLAN MÜŞDERI HABARLARY.
    # Rus müşderi /alert ýazsa türkmençe jogap alýardy.
    "alert_help": {
        "tm": "🔔 `/alert Camry` — Camry çykanda habar ber\n\n"
              "Ýa-da maşyn gözläniňizde tapylmasa — düwmä basyň.",
        "ru": "🔔 `/alert Camry` — сообщу, когда появится Camry\n\n"
              "Или нажмите кнопку, если машина не нашлась при поиске.",
    },
    "delalert_help": {
        "tm": "❌ `/delalert Camry` — şony pozar\n`/delalert all` — hemmesini",
        "ru": "❌ `/delalert Camry` — удалит это\n`/delalert all` — удалит все",
    },
    "alerts_cleared": {
        "tm": "✅ Ähli ýatlatmalar pozuldy.",
        "ru": "✅ Все уведомления удалены.",
    },
    "alert_deleted": {
        "tm": "✅ Pozuldy: *{q}*",
        "ru": "✅ Удалено: *{q}*",
    },
    "alert_notfound": {
        "tm": "❌ *{q}* tapylmady.",
        "ru": "❌ *{q}* не найдено.",
    },
    "err_generic": {
        "tm": "⚠️ Bir zat ýalňyş gitdi — ýazgy alyndy, düzediler.\n"
              "_Gaýtadan synanyşyp gör._",
        "ru": "⚠️ Что-то пошло не так — мы записали ошибку и исправим.\n"
              "_Попробуйте ещё раз._",
    },
    "daily_off": {
        "tm": "🔕 Gündelik habar öçürildi.\n\n"
              "Bot öňküsi ýaly işleýär — islän wagtyňyz marka ýazyp "
              "maşyn gözläp bilersiňiz.\n\n"
              "Yzyna açmak: /habar\\_ac",
        "ru": "🔕 Ежедневная рассылка отключена.\n\n"
              "Бот работает как прежде — в любой момент напишите марку "
              "и найдёте машину.\n\n"
              "Включить обратно: /habar\\_ac",
    },
    "daily_on": {
        "tm": "🔔 Gündelik habar yzyna açyldy.\n\n"
              "Her gün ir bilen şol günki auksionlar barada gysgaça habar bererin.",
        "ru": "🔔 Ежедневная рассылка включена.\n\n"
              "Каждое утро буду коротко сообщать об аукционах этого дня.",
    },
    "staff_panel": {
        "tm": "👔 *TEK topary* — düwmeler aşakda taýýar.",
        "ru": "👔 *Команда TEK* — кнопки внизу экрана.",
    },
    "menu_country": {"tm": "🌍 Ýurt", "ru": "🌍 Страна"},
    # --- gündelik habar ---
    "daily_title": {
        "tm": "🌅 *Şu günki auksionlar*",
        "ru": "🌅 *Сегодняшние аукционы*",
    },
    "daily_cars": {
        "tm": "🚗 *{n} maşyn*  ·  {a} auksion",
        "ru": "🚗 *{n} {w}*  ·  {a} {wa}",
    },
    "daily_top": {"tm": "🔥 Iň köp: {s}", "ru": "🔥 Больше всего: {s}"},
    "daily_tail": {
        "tm": "_Marka ýa model ýaz — men tapyp bereýin._",
        "ru": "_Напишите марку или модель — я найду._",
    },
    "daily_btn_today": {"tm": "📅 Auksionlary gör", "ru": "📅 Показать аукционы"},
    "daily_btn_search": {"tm": "🔎 Maşyn gözle", "ru": "🔎 Найти машину"},
}


# ============================================================
# IŇLIS DILI + ÝURT SAÝLAMAK        23.09.2026 (agşam) — Erkin
# ------------------------------------------------------------
# Erkin: "start basanlarynda ilki 3 sany dil çyksa we her dile
#         basanlarynda ýurt saýlar ýaly etsek."
#
# Näme üçin ýurt soralýar:
#   1) Türkmenistana 2021-den köne maşyn girmeýär -> TM saýlan adama
#      awtomat 2021+ goýulýar, ýyl soralmaýar (bir düwme az).
#   2) Beýleki ýurtlara çäk ýok -> olara ÄHLI ýyllar açylýar.
#   3) Erkine statistika: müşderiler nireden gelýär.
# Ulanyjy soň menýudan ýyly hem, ýurdy hem üýtgedip bilýär.
# ============================================================
YURTLAR = [
    ("TM", {"tm": "🇹🇲 Türkmenistan", "ru": "🇹🇲 Туркменистан", "en": "🇹🇲 Turkmenistan"}),
    ("KZ", {"tm": "🇰🇿 Gazagystan", "ru": "🇰🇿 Казахстан", "en": "🇰🇿 Kazakhstan"}),
    ("RU", {"tm": "🇷🇺 Russiýa", "ru": "🇷🇺 Россия", "en": "🇷🇺 Russia"}),
    ("KG", {"tm": "🇰🇬 Gyrgyzystan", "ru": "🇰🇬 Кыргызстан", "en": "🇰🇬 Kyrgyzstan"}),
    ("AZ", {"tm": "🇦🇿 Azerbaýjan", "ru": "🇦🇿 Азербайджан", "en": "🇦🇿 Azerbaijan"}),
    ("AE", {"tm": "🇦🇪 BAE (Dubaý)", "ru": "🇦🇪 ОАЭ (Дубай)", "en": "🇦🇪 UAE (Dubai)"}),
    ("XX", {"tm": "🌍 Başga ýurt", "ru": "🌍 Другая страна", "en": "🌍 Another country"}),
]

# ⚠️ 29.09.2026 — Erkin: "Eýran we Özbegistany aýyr, ýerine
#    Gyrgyzystan we Azerbaýjan goý."
#    Olar DÜWMEDEN aýryldy, emma şu aşakda GALÝAR. Sebäbi: öň
#    "Özbegistan" saýlan müşderiniň ýazgysy bazada dur. Ol sanawdan
#    bütinleý pozulsa, bot ony "ýurt saýlanmadyk" hasaplap, adamdan
#    ÝENE ýurt sorardy — müşderi üçin bir bökdençlik.
#    Indi köne saýlaw ykrar edilýär, ýöne täze adam olary görmeýär.
YURT_KONE = [
    ("UZ", {"tm": "🇺🇿 Özbegistan", "ru": "🇺🇿 Узбекистан", "en": "🇺🇿 Uzbekistan"}),
    ("IR", {"tm": "🇮🇷 Eýran", "ru": "🇮🇷 Иран", "en": "🇮🇷 Iran"}),
]
YURT_ATLARY = {k: v for k, v in (YURTLAR + YURT_KONE)}

# TM -> 2021+ (gümrük düzgüni), galanlara çäk ýok
YURT_MIN_YEAR = {"TM": 2021}


def user_country(uid):
    try:
        u = load_users().get(str(uid)) or {}
        c = u.get("country")
        return c if c in YURT_ATLARY else None
    except Exception:
        return None


def yurt_duwmeler(lang):
    rows, row = [], []
    for kod, atlar in YURTLAR:
        row.append(InlineKeyboardButton(atlar.get(lang) or atlar["tm"],
                                        callback_data=f"yurt:{kod}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(rows)


TEXTS_EN = {
    "choose_lang": "🌐 Dil saýlaň / Выберите язык / Choose language",
    "yyl_hemmesi": "All years",
    "yyl_dan": "From {y}",
    "choose_year": "📅 *From which year should I show cars?*\n\n"
                   "_You can change this any time from the menu._",
    "year_saved_all": "✅ Showing cars of all years.",
    "year_saved": "✅ Now showing only cars from *{y}* and newer.",
    "lang_saved": "✅ Language: *English*",
    "choose_country": "🌍 *Which country are you from?*\n\n"
                      "_This sets which cars I show you by default._",
    "country_saved_tm": "✅ Turkmenistan.\n\n"
                        "Showing cars from *2021* and newer — older ones cannot be imported.\n"
                        "You can change it with the 📅 button.",
    "country_saved": "✅ {c}\n\nShowing cars of *all years*. "
                     "You can narrow it with the 📅 button.",
    "menu_search": "🚗 Find a car",
    "menu_auction": "🏢 Find by auction",
    "menu_alerts": "🔔 My alerts",
    "menu_contact": "📱 Contact us",
    "menu_lang": "🌐 Language",
    "menu_year": "📅 Year",
    "menu_country": "🌍 Country",
    "start": "🚗 *Dubai Auksion | TEK AUTO MARKET*\n\n"
             "Hello! I help you find cars at today's Dubai and Sharjah auctions.\n\n"
             "📌 How to use:\n"
             "• Type a make or model — for example: {ex}\n"
             "• Or an auction name — for example: *Marhaba*, *Nojoom*\n"
             "• Typos are fine (`camri`, `hunday`)\n"
             "• No match? Set an alert with one button\n"
             "• /help — all commands",
    "help": "📋 *Commands:*\n\n"
            "🚗 *Find a car:* {ex}\n"
            "🏢 *Find an auction:* {exa}\n"
            "🔎 Typos are fine: `camri`, `hunday`\n"
            "🆔 *By code:* `0813-013`\n\n"
            "🔔 *Alert:* if a car is not listed — press the button\n"
            "📋 */myalerts* — my alerts\n"
            "❌ */delalert Camry* — delete an alert\n"
            "❌ */delalert all* — delete all\n\n"
            "📊 */today* — what is on today\n"
            "🌐 */dil* — change language\n"
            "📅 */yyl* — year filter\n"
            "🌍 */yurt* — country\n"
            "📱 */contact* — contact us",
    "not_ready": "⏳ *Today's auction data is not ready yet*\n\n"
                 "It is usually updated every morning between **07:00 and 10:00** (Dubai time).\n"
                 "Please try again a little later.\n\n"
                 "📱 Urgent question? Write to us:",
    "today_title": "📅 *Today's auctions:*\n\n",
    "today_cars": "{n} {w}",
    "today_total": "✅ Total: *{n} {w}*  ·  {a} {wa}",
    "today_tap": "\n\n👇 Tap an auction to see its cars",
    "today_empty_year": "📭 No cars match your year filter ({y}+) today.\n\n"
                        "Change the filter: /yyl",
    "cap_time_both": "🕐 Auction: {d}, {t} (Dubai time)",
    "cap_time_date": "📅 Auction: {d}",
    "cap_time_time": "🕐 Auction: {t} (Dubai time)",
    "cap_price": "💰 Starting bid: *{usd:,} USD* ({aed} AED)",
    "cap_home": "🏠 Delivered: ~*{usd:,} USD*",
    "cap_code": "🆔 Code: `{code}`",
    "wa_btn": "🚗 I am interested in this car",
    "lead_ok": "✅ Your interest is saved.\n\nNow write to us on WhatsApp 👇",
    "lead_gone": "📭 This car is no longer in the database.\n\nAsk us on WhatsApp 👇",
    "wa_hello": "Hello! I am interested in this car:",
    "wa_code": "🆔 Code: {code}",
    "wa_price": "💰 Starting bid: {usd:,} USD ({aed} AED)",
    "wa_expire": "⚠️ This price is only for the {d} auction. It changes on other days.",
    "batch_shown": "📋 Showing *{sent}/{total}*.  *{left}* more cars.\n\n"
                   "_Be more specific to narrow it down — for example `Camry 2023`._",
    "batch_more": "⬇️ Show {n} more",
    "batch_wa": "📱 Write on WhatsApp",
    "batch_all": "✅ All shown — *{n}* {w}.",
    "found": "🚗 *'{q}'* — found {n} {w}:",
    "found_fuzzy": "🔎 I read that as *{s}* — found {n} {w}:",
    "not_found": "📭 *'{q}'* is not listed today.\n\nShall I tell you when it appears?",
    "not_found_year": "📭 *'{q}'* is not listed today — or it is older than your filter ({y}+).\n\n"
                      "Change the filter: /yyl",
    "alert_btn": "🔔 Tell me when '{q}' appears",
    "code_found": "🆔 *{code}* — found:",
    "code_old": "🆔 *{code}* — found\n\n"
                "⚠️ This car is from the *{d}* auction, which is already over.\n"
                "Any questions? Write to us on WhatsApp 👇",
    "code_none": "📭 No car found with code *{code}*.\n\n"
                 "Please check the code — type it exactly as on the card.",
    "auction_none": "📭 No cars at {a} today.",
    "auction_found": "🏢 *{a}* — found {n} {w}:",
    "search_prompt": "🚗 *Which car are you looking for?*\n\n"
                     "Type its name or tap a button below.\n"
                     "_Most listed today:_",
    "auction_prompt": "🏢 *Which auction?*\n\nRunning today:\n",
    "auction_prompt_end": "\nType the name — for example: `Marhaba`",
    "more_lost": "🔄 That search expired. Please type the car name again.",
    "contact_title": "📱 Contact *TEK AUTO MARKET*:",
    "alert_set": "✅ Alert saved: *{q}*\n\n"
                 "I will message you when this car appears.\nMy alerts: /myalerts",
    "alert_exists": "ℹ️ You already have an alert for *{q}*.",
    "alerts_empty": "🔔 You have no alerts.\n\nIf a car is not listed — set an alert with the button.",
    "alerts_title": "🔔 *Your alerts:*\n\n",
    "alerts_del": "\n❌ Delete: `/delalert <name>`",
    "alert_hit": "🔔 *Alert!*\n\nThe car you were looking for — *{q}* — is at today's auction!\nTotal: *{n}*",
    "daily_title": "🌅 *Today's auctions*",
    "daily_cars": "🚗 *{n} {w}*  ·  {a} {wa}",
    "daily_top": "🔥 Most listed: {s}",
    "daily_tail": "_Type a make or model — I will find it._",
    "daily_btn_today": "📅 Show auctions",
    "daily_btn_search": "🔎 Find a car",
    "found_partial": "📭 *'{q}'* was not found exactly.\n\n"
                     "🔎 There are {n} {w} for *{s}* — showing those:",
    "found_but_year": "🔎 *'{q}'* — there are *{n}* today.\n\n"
                      "⚠️ But all of them are older than your year filter (*{y}+*):\n"
                      "_{ys}_\n\n"
                      "Tap below to remove the filter 👇",
    "show_all_years_btn": "📅 Show all years",
    "alert_hit_alias": "🔔 *Alert!*\n\nYou asked for *{q}* — "
                       "in our database it is *{s}*.\n"
                       "Today's auction has *{n}*!",
    "alert_help": "🔔 `/alert Camry` — I'll notify you when a Camry shows up\n\n"
                  "Or press the button when a search finds nothing.",
    "delalert_help": "❌ `/delalert Camry` — removes it\n`/delalert all` — removes all",
    "alerts_cleared": "✅ All alerts removed.",
    "alert_deleted": "✅ Removed: *{q}*",
    "alert_notfound": "❌ *{q}* not found.",
    "err_generic": "⚠️ Something went wrong — it's logged and will be fixed.\n"
                   "_Please try again._",
    "daily_off": "🔕 Daily update turned off.\n\n"
                 "The bot still works — type a brand any time to search.\n\n"
                 "Turn back on: /habar\\_ac",
    "daily_on": "🔔 Daily update turned back on.\n\n"
                "Every morning I'll send a short note about that day's auctions.",
    "staff_panel": "👔 *TEK team* — buttons are ready below.",
}

for _k, _v in TEXTS_EN.items():
    TEXTS.setdefault(_k, {})["en"] = _v

# türkmen/rus dillerine "ýurt" düwmesiniň ýazgysy
TEXTS.setdefault("menu_country", {}).update({"tm": "🌍 Ýurt", "ru": "🌍 Страна"})
TEXTS.setdefault("choose_country", {}).update({
    "tm": "🌍 *Siz haýsy ýurtdan?*\n\n_Bu haýsy maşynlaryň görkezilýändigini kesgitleýär._",
    "ru": "🌍 *Из какой вы страны?*\n\n_От этого зависит, какие машины я показываю._",
})
TEXTS.setdefault("country_saved_tm", {}).update({
    "tm": "✅ Türkmenistan.\n\n*2021* we ondan täze maşynlar görkeziler — "
          "ondan köne maşyn Türkmenistana girmeýär.\n"
          "Isleseň 📅 düwmesinden üýtgedip bilersiň.",
    "ru": "✅ Туркменистан.\n\nПоказываю машины *2021* года и новее — "
          "более старые в Туркменистан не ввозятся.\n"
          "Изменить можно кнопкой 📅.",
})
TEXTS.setdefault("country_saved", {}).update({
    "tm": "✅ {c}\n\n*Ähli ýyllar* görkeziler. "
          "Isleseň 📅 düwmesinden çäklendirip bilersiň.",
    "ru": "✅ {c}\n\nПоказываю машины *всех годов*. "
          "Сузить можно кнопкой 📅.",
})



# ============================================================
# AUCTION KODLARY + USD
# ============================================================
AUCTION_CODES = {
    "Al Qaryah Auctions": "AQ",
    "Burj Khaibar Cars Auction": "BK",
    "West Cars Auctions": "WEST",
    "Marhaba Auctions": "MAR",
    "Marhaba Auction": "MAR",
    "Marhaba Auctions (Sajaa)": "MARS",
    "Fadak Cars Auction": "FAD",
    "Nojoom Cars Auction": "NCA",
    "Al Nukhbah Cars Auction": "NUKH",
    "Gulf Cars Auction": "GULF",
    "Al Buraq Cars Auction": "BUR",
    "Al Bashayera Auction": "BASH",
    "KHAT AL JAZEERA CARS AUCTION": "KHAT",
    "HAJI MOHD Cars Auctions": "HAJI",
    "Emirates Auction": "EM",
}


def _code_sort_key(c):
    """!! kod_ber.py-daky sort_key bilen DEŇ bolmaly !!
    Birini üýtgetseň — beýlekisini hem üýtget, ýogsa kodlar deň bolmaz."""
    return (
        c.get("price") or 10 ** 9,
        (c.get("brand") or "").upper(),
        (c.get("model") or "").upper(),
        (c.get("auction") or "").upper(),
        c.get("page") or 0,
        (c.get("image_path") or ""),
    )


def ensure_codes(cars):
    """Bazada "code" ýok bolsa — şu ýerde hasaplaýar.

    14.08 mesele: kod_ber işlemän galdy -> kartda 0814-055,
    botda HAJI-0814-056 -> müşderi tapmady.
    Indi bot kod ýok bolsa-da EDIL ŞOL kadadan hasaplaýar,
    şoň üçin kart bilen hemişe deň bolýar.
    """
    if not cars or all(c.get("code") for c in cars):
        return cars
    days = {}
    for c in cars:
        days.setdefault(str(c.get("date", "")), []).append(c)
    for day, group in days.items():
        if len(day) != 8:
            continue
        mmdd = day[4:6] + day[6:8]
        for i, c in enumerate(sorted(group, key=_code_sort_key), 1):
            if not c.get("code"):
                c["code"] = f"{mmdd}-{i:03d}"
    return cars


def get_car_code(car):
    """Günüň umumy kody: MMDD-NNN (mysal 0814-055).

    Auksion prefiksi ÝOK (Filipiň haýşy 14.08) — kart bilen deň bolmaly.
    """
    code = car.get("code")
    if code:
        return str(code)
    # Bu ýere düşse — load_cars() ensure_codes çagyrmandyr.
    date_str = str(car.get("date", ""))
    ds = date_str[4:8] if len(date_str) == 8 else "0000"
    try:
        ps = f"{int(car.get('page', 0)):03d}"
    except (ValueError, TypeError):
        ps = "000"
    return f"{ds}-{ps}"


def aed_to_usd(aed):
    try:
        return int(round(int(aed) / USD_RATE))
    except (ValueError, TypeError):
        return 0


# ============================================================
# DÜWMELER
# ============================================================
def contact_keyboard():
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("📱 WhatsApp", url=TEKWAY_WHATSAPP),
        InlineKeyboardButton("✈️ Telegram", url=TEKWAY_TELEGRAM),
    ]])


def _wa_nireden(uid, lang=DEFAULT_LANG):
    """WhatsApp tekstine "nireden geldi" setiri.

    12.10.2026 — Erkin: "WhatsApp-a habar gelende haýsy ýurtdan
    ýazylandygyny bilemok."  Telefon belgisi doly jogap bermeýär:
    +7 Russiýa-da, Gazagystan-da bolup bilýär; türkmen müşderi
    Dubaýdan +971 bilen ýazyp biler.  Bot bolsa müşderiniň ÖZI
    saýlan ýurduny bilýär — şony tekste goşýas.

    13.10.2026 — Erkin: setir kodyn asagynda durany yaramady
    ("muny halamadym - onki yaly et"). Indi:
      - setir habaryn IN SONUNA goyulya (habar onki yaly basdalya)
      - dine yurt ady galya, dil we #uid ayryldy (olar /stats-da bar)

    Netije (müşderiniň öz dilinde):
        🇹🇲 Türkmenistan
    """
    if not uid:
        return ""
    try:
        kod = user_country(uid)
        if kod:
            at = (YURT_ATLARY.get(kod) or {}).get(lang) \
                 or (YURT_ATLARY.get(kod) or {}).get("tm") or kod
        else:
            at = "🌍"
        return at
    except Exception:
        return ""


def wa_text_for_car(car, lang=DEFAULT_LANG, uid=None):
    """WhatsApp-a gidyan taýýar tekst (kod, masyn, auksion, baha, surat)."""
    year = car.get("year", "")
    brand = car.get("brand", "")
    model = car.get("model", "")
    auction = car.get("auction", "")
    price = car.get("price", 0)
    code = get_car_code(car)

    text = T(lang, "wa_hello") + "\n"
    text += T(lang, "wa_code", code=code) + "\n"
    text += f"🚗 {year} {brand} {model}\n"
    text += f"🏢 {auksion_ady_yer(car)}\n"
    _ws = _auksion_wagt_setiri(car, lang=lang)
    if _ws:
        text += _ws + "\n"
    if price:
        usd = aed_to_usd(price)
        text += T(lang, "wa_price", usd=usd, aed=price) + "\n"
    # 25.11.2026: senesi tekstin ozunde dursun (yokardaky bellige seret)
    _sn = auksion_senesi(car)
    if _sn:
        text += T(lang, "wa_expire", d=_sn) + "\n"
    # ⚠️ 30.09.2026 — SURAT SALGYSY DIŇE REPODA BAR BOLSA
    #   Surat Telegram-a göçürilse (telegram_file_id bar bolsa) ol
    #   GitHub-a ÝÜKLENMEÝÄR — şonuň üçin salgy ölen bolardy.
    #   Işgär maşyny kod boýunça botdan tapyp bilýär.
    img = car.get("image_path", "")
    if img and not (car.get("telegram_file_id") or "").strip():
        text += f"📸 {_ci_url(img)}"

    # 13.10.2026 (Erkin): yurt setiri habaryn IN SONUNDA, ayratyn setir.
    # 12.10-da ol kodyn asagyndady - Erkin halamady. Indi habar onki
    # gornushi yaly basdalya, yurt bolsa in sonunda dur.
    _yurt = _wa_nireden(uid, lang)
    if _yurt:
        if not text.endswith("\n"):
            text += "\n"
        text += _yurt

    return text


def wa_keyboard_for_car(car, lang=DEFAULT_LANG, uid=None):
    """WhatsApp salgysy bolan duwme (lead yazylandan SON gorkezilya)."""
    text = wa_text_for_car(car, lang, uid)
    wa_url = f"https://api.whatsapp.com/send/?phone=971522371195&text={quote(text)}"
    return InlineKeyboardMarkup([[
        InlineKeyboardButton(T(lang, "wa_btn"), url=wa_url),
    ]])


# ============================================================
# 20.11.2026 (Pawel) — "MÜŞDERÄ UGRAT" (diňe admin)
# ------------------------------------------------------------
# Erkin: "men bir masyny basga musdera ugratjak bolsam ilki
# telegramdan galareya skacat edyan, son WhatsApp-dan iberyan".
# 4-5 adim.
#
# INDI: kartyn asagynda (DINE Erkin goryar) "Musderia ugrat"
# duwmesi. Basanda WhatsApp acylya, "kime iberjek" sanawy
# cykya - musderini saylayan, tekst TAYYAR dur.
#
# Nam ucin surat DAL-de ssylka: wa.me ssylkasy dine TEKST
# gotereyar, surat gotereyan API tolegli (Meta onayy gerek).
# Emma WhatsApp ssylkanyn OZI suratyn onizlemesini gorkezya -
# musderi masyny goryar. Erkin "ssylka bolsa-da bolyar" diydi.
#
# Telefon ucin "wa.me/?text=..." (nomer YOK) - WhatsApp "kime?"
# diyip sorayar. Nomer yazmaly dal.
# ============================================================
def wa_ugrat_tekst(car, lang=DEFAULT_LANG):
    """Musderia gidyan teklip teksti (Erkin iberyar)."""
    year = car.get("year", "")
    brand = car.get("brand", "")
    model = car.get("model", "")
    price = car.get("price", 0)
    kod = get_car_code(car)

    t = f"\U0001F697 {year} {brand} {model}\n"
    t += f"\U0001F3E2 {auksion_ady_yer(car)}\n"
    _ws = _auksion_wagt_setiri(car, lang=lang)
    if _ws:
        t += _ws + "\n"
    if price:
        t += f"\U0001F4B0 Başlangyç baha: {aed_to_usd(price):,} USD ({price:,} AED)\n"
    else:
        t += "\U0001F4B0 Başlangyç baha: auksionda belli bolar\n"
    t += f"\U0001F194 Kod: {kod}\n"

    img = (car.get("image_path") or "").replace("\\", "/")
    if img and not (car.get("telegram_file_id") or "").strip():
        t += "\U0001F4F8 " + _ci_url(img) + "\n"
    t += "\nTEK AUTO MARKET · Dubaý auksionlary"
    return t


def ugrat_duwmesi(car, lang=DEFAULT_LANG):
    """20.11 (Erkin): url duwme GONI bir WhatsApp-a gecip gidyardi.

    Erkinin telefonynda IKI WhatsApp bar, ustesine kate imo-dan hem
    iberyar. Android "haysy programma?" diyip soranok - default-y
    ulanya. Shonun ucin indi duwme TEKSTI BERYAR: bot tayyar teksti
    kod blogunda iberyar, Telegramda ona bir gezek basanda TEKST
    GOCURILYAR. Son islendik yere (WhatsApp 1, WhatsApp 2, imo,
    Instagram) yelmeshdirip bolya.
    Çalt yol gerek bolsa - jogabyn asagynda WhatsApp duwmesi hem bar.
    """
    return InlineKeyboardButton("\U0001F4CB Teksti al",
                                callback_data=f"ugrat:{get_car_code(car)}")


async def _ugrat_callback(q, context, d):
    """Admin 'Teksti al' duwmesine basdy - tayyar teksti goyberyar."""
    if str(q.from_user.id) != str(ADMIN_ID):
        try:
            await q.answer("Bu duwme dine admin ucin", show_alert=True)
        except Exception:
            pass
        return
    kod = d[6:]
    car = None
    try:
        for c in load_cars():
            if get_car_code(c) == kod:
                car = c
                break
    except Exception as e:
        logger.error(f"ugrat: baza okalmady: {e}")
    if not car:
        await q.message.reply_text("\U0001F4ED Bu maşyn bazada ýok.")
        return
    t = wa_ugrat_tekst(car, "tm")
    # Kod blogy: Telegramda ustune basanda TEKST GOCURILYAR
    await q.message.reply_text(
        "\U0001F4CB *Teksti nusgalamak üçin üstüne bas:*\n\n```\n" + t + "\n```",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "\U0001F4F2 Göni WhatsApp-da aç",
                url="https://api.whatsapp.com/send/?text=" + quote(t)),
        ]]))


def auction_keyboard_for_car(car, lang=DEFAULT_LANG, uid=None):
    """Masyn kartynyn duwmesi.

    14.11.2026 (Pawel) — ON: gonumel WhatsApp salgysy (url duwme).
    Telegram url duwmelerin basylanyny bota AYTMAYAR — sonun ucin:
      - kim basyp sonra yazmadyka gorunmeyardi,
      - haysy masyna nace gyzyklanma bolany hic yerde yazylmayardy.
    INDI: callback duwme -> bot yazga alya, Erkine habar berya, sonra
    musderia WhatsApp duwmesini gorkezya. Musderia 1 artykmac basmak
    dusya - onun yerine her gyzyklanma hasaba alynya.
    """
    # 20.11.2026: admin ucin "Musderia ugrat" duwmesi gosulya.
    # Musderiler ony GORMEYAR - dine ADMIN_ID.
    if uid is not None and str(uid) == str(ADMIN_ID):
        try:
            return InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    T(lang, "wa_btn"),
                    url="https://api.whatsapp.com/send/?phone=971522371195&text="
                        + quote(wa_text_for_car(car, lang, uid)))],
                [ugrat_duwmesi(car, lang)],
            ])
        except Exception as e:
            logger.error(f"ugrat duwmesi yasalmady: {e}")

    # 17.11.2026 (Erkin) — ONKI YALY GAYDYP GELDI.
    # 14.11: callback duwme (bot yazga alyardy, emma musderi 2 gezek
    #        basmaly bolyardy -> Erkin halamady).
    # 17.11: serwer arkaly gecirme (1 basys + habar) -> Erkin halamady,
    #        Railway-de domen sazlamak amatsyz.
    # INDI: gonumel WhatsApp salgysy. 1 basys, WhatsApp acylya,
    #       tekst tayyar. Hic hili aralyk adim yok.
    return wa_keyboard_for_car(car, lang, uid=uid)


# ============================================================
# BAZA
# ============================================================
# 27.09.2026 REWIZ — BAZA KESHI.
# On: her duwme basylanda 680 KB JSON faylyny okap, JSON-a owurýärdi.
# Gunde 1769 masyn + onlarca ulanyjy -> Railway-de nahili yuk.
# Indi: fayl UYTGEMESE keshden berilya (mtime+olcheg barlanya).
# Watcher taze baza push edende mtime uytgeya -> kesh ozi tazelenya.
_cars_cache = None
_cars_stamp = None


def load_cars():
    global _cars_cache, _cars_stamp
    _f = _db_file()
    if not _f.exists():
        return []
    try:
        st = _f.stat()
        stamp = (str(_f), st.st_mtime_ns, st.st_size)
        if _cars_cache is not None and _cars_stamp == stamp:
            return _cars_cache
        with open(_f, "r", encoding="utf-8") as f:
            cars = ensure_codes(json.load(f))
        _cars_cache, _cars_stamp = cars, stamp
        return cars
    except Exception as e:
        logger.error(f"DB okalmady: {e}")
        return _cars_cache or []


def load_yatlatmas():
    return _json_oka(ALERTS_FILE, {})


def save_yatlatmas(y):
    try:
        _yedekle(ALERTS_FILE)
        _json_yaz(ALERTS_FILE, y, indent=2)
    except Exception as e:
        logger.error(f"yatlatmas yazylmady: {e}")


def load_sent():
    if SENT_FILE.exists():
        try:
            with open(SENT_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_sent(s):
    try:
        _json_yaz(SENT_FILE, s, indent=2)
    except Exception as e:
        logger.error(f"sent yazylmady: {e}")




def load_users():
    return _json_oka(USERS_FILE, {})


def save_users(u):
    _yedekle(USERS_FILE)
    _json_yaz(USERS_FILE, u, indent=2)


def track_user(update, query_text=""):
    """Her habar gelende ulanyjyny hasaba al"""
    try:
        u = update.effective_user
        if not u:
            return
        uid = str(u.id)
        users = load_users()
        now = datetime.now(DUBAI_TZ).strftime("%Y-%m-%d %H:%M")
        today = get_today()

        if uid not in users:
            users[uid] = {
                "name": (u.full_name or "")[:60],
                "username": u.username or "",
                "first_seen": now,
                "last_seen": now,
                "searches": 0,
                "days": [],
            }
        users[uid]["last_seen"] = now
        users[uid]["name"] = (u.full_name or "")[:60]
        if u.username:
            users[uid]["username"] = u.username
        if query_text:
            users[uid]["searches"] = users[uid].get("searches", 0) + 1
        days = users[uid].get("days", [])
        if today not in days:
            days.append(today)
            users[uid]["days"] = days[-60:]  # sonky 60 gun

        # Gozleg sozleri
        if query_text:
            q = users[uid].get("queries", [])
            q.append(query_text[:30])
            users[uid]["queries"] = q[-50:]

        save_users(users)
    except Exception as e:
        logger.error(f"track_user: {e}")

# ============================================================
# SURAT UGRATMAK
# ============================================================
def auksion_ady_yer(car):
    """
    Auksion ady + shahamchasy: "Marhaba Auctions - Souq Al Haraj"
    Marhaba 4 shahamchada ishleya, hersi ayry yer we ayry sagat.
    Mushderi nira gitmelidigini bilmeli.
    """
    ady = (car.get("auction") or "").strip()
    yer = (car.get("auction_branch") or "").strip()
    if yer and yer.upper() not in ady.upper():
        return f"{ady} - {yer}"
    return ady


def auksion_sagady(car):
    """Auksionyn bashlanyan sagady (Dubay wagty). Bolmasa bosh setir."""
    w = (car.get("auction_time") or "").strip()
    return w


def auksion_senesi(car):
    """Auksionyn senesi: '26.08.2026'. Bolmasa bosh setir.

    ⚠️ 26.08 — Erkin: "Dubay wagty bar, emma SENE yok".
    Mushderä WhatsApp-a gidyan tekstde dine sagat bardy. Adam ony
    gije okasa "ertirmi, sho gunmi" bilenokdy — hakykatda ol masyn
    ESHOL GUN oynalyp gutarypdy. Sene indi hokman gorkezilya.
    """
    d = str(car.get("date") or "").strip()
    if len(d) == 8 and d.isdigit():
        return f"{d[6:8]}.{d[4:6]}.{d[0:4]}"
    return ""


def _auksion_wagt_setiri(car, esc_fn=None, lang=DEFAULT_LANG):
    """'26.08.2026, 17:45 (Dubaý wagty)' — sene we sagat birlikde."""
    e = esc_fn or (lambda x: x)
    sn, wg = auksion_senesi(car), auksion_sagady(car)
    if sn and wg:
        return T(lang, "cap_time_both", d=e(sn), t=e(wg))
    if sn:
        return T(lang, "cap_time_date", d=e(sn))
    if wg:
        return T(lang, "cap_time_time", t=e(wg))
    return ""


def build_caption(car, lang=DEFAULT_LANG):
    name = esc(f"{car.get('year')} {car.get('brand')} {car.get('model')}")
    cap = f"🚗 *{name}*\n"
    cap += f"🏢 {esc(auksion_ady_yer(car))}\n"
    _ws = _auksion_wagt_setiri(car, esc, lang=lang)
    if _ws:
        cap += _ws + "\n"
    if car.get("price"):
        usd = aed_to_usd(car.get("price"))
        cap += T(lang, "cap_price", usd=usd, aed=car.get("price")) + "\n"
        if SHOW_HOME_PRICE:
            cap += T(lang, "cap_home", usd=usd + HOME_PRICE_EXTRA_USD) + "\n"
    cap += T(lang, "cap_code", code=get_car_code(car))
    return cap


# ============================================================
# TELEGRAM FILE_ID KESHI  (27.09.2026)
# ------------------------------------------------------------
# Mesele: bot her gezek surady DISKDEN Telegram-a ayratyn
# yukleyardi. Bir masyn 50 gezek gorkezilse -> 50 gezek yukleme.
# Netije: hayal jogap + Telegram "flood control" jerimesi.
#
# Cozgut: Telegram her surady 1-nji gezek alanda "file_id" berya.
# Sol id-ni saklasak, 2-nji gezekden sonra surat YUKLENENOK -
# Telegram ozi oz serwerinden bereya (takmynan 10 esse calt).
#
# Nira saklanya? /data/file_ids.json - Railway wolumy.
#   cars_database.json her gije GitHub-dan calsyrylya, sonun ucin
#   file_id-ni baza yazsak her gije yitardi. Wolum bolsa galya.
#
# Ac: image_path ("car_images/20260927/XXX.jpg").
# 5 gunden kone gunler awtomat pozulya (baza bilen den).
# ============================================================
# ============================================================
# 29.09.2026 — SARGYT HABARYNDA "MAŞYNLARY GÖRKEZ" DÜWMESI
# ------------------------------------------------------------
# Erkin: "Eýýup üçin 9 maşyn tapyldy diýip ýazýar, ol ýerde diňe
#         kod bar. Men ol maşynlary görjek bolsam, ýeke-ýeke kod
#         ýazyp gözlemeli bolýan."
#
# Indi habaryň aşagynda düwme — basýar, şol maşynlar surat bilen
# gelýär. Kod ýazmak gerek däl.
#
# ⚠️ Näme üçin kodlar AÝRY FAÝLDA?
#    callback_data 64 baýt. Bir kod 9 harp, 7 kod = 70 harp —
#    sygmaýar. Şonuň üçin düwmä diňe SARGYT kody ýazylýar
#    (mysal "sar:ST-9"), kod sanawy bolsa şu faýlda durýar.
#    /data-da — bot täzeden açylsa hem düwme işlemegini dowam edýär.
# ============================================================
SARGYT_SONKY_FILE = _DATA_DIR / "sargyt_sonky.json"
_sargyt_sonky = {}


def _sargyt_sonky_yukle():
    global _sargyt_sonky
    try:
        if SARGYT_SONKY_FILE.exists():
            _sargyt_sonky = json.loads(SARGYT_SONKY_FILE.read_text(encoding="utf-8"))
            if not isinstance(_sargyt_sonky, dict):
                _sargyt_sonky = {}
    except Exception as e:
        logger.error("sargyt_sonky okalmady: %s", e)
        _sargyt_sonky = {}


def _sargyt_sonky_yaz():
    try:
        _json_yaz(SARGYT_SONKY_FILE, _sargyt_sonky)
    except Exception as e:
        logger.error("sargyt_sonky yazylmady: %s", e)


_sargyt_sonky_yukle()


FID_FILE = _DATA_DIR / "file_ids.json"
FID_SAKLA_GUN = 5
_fid_map = {}
_fid_uytgedi = False
_fid_yazgy_wagt = 0.0
FID_YAZGY_ARA = 60      # sekunt: fayla yygy-yygydan yazmazlyk ucin


def _fid_yukle():
    global _fid_map
    try:
        if FID_FILE.exists():
            _fid_map = json.loads(FID_FILE.read_text(encoding="utf-8"))
            if not isinstance(_fid_map, dict):
                _fid_map = {}
    except Exception as e:
        logger.error(f"file_ids.json okalmady: {e}")
        _fid_map = {}


def _fid_yatda_sakla(mejbury=False):
    """Kesh fayla yazylya. Her suratda dal - in kop 60 sekuntda 1 gezek."""
    global _fid_uytgedi, _fid_yazgy_wagt
    if not _fid_uytgedi:
        return
    if not mejbury and (time.time() - _fid_yazgy_wagt) < FID_YAZGY_ARA:
        return
    _fid_yazgy_wagt = time.time()
    try:
        # kone gunleri ayyr: "car_images/YYYYMMDD/..."
        cak = (datetime.now() - timedelta(days=FID_SAKLA_GUN)).strftime("%Y%m%d")
        taze = {}
        for k, v in _fid_map.items():
            bol = k.split("/")
            gun = bol[1] if len(bol) > 2 and len(bol[1]) == 8 and bol[1].isdigit() else None
            if gun is None or gun >= cak:
                taze[k] = v
        _json_yaz(FID_FILE, taze)
        _fid_map.clear()
        _fid_map.update(taze)
        _fid_uytgedi = False
    except Exception as e:
        logger.error(f"file_ids.json yazylmady: {e}")


def _fid_al(car):
    """Bazadaky ya keshdaki file_id. Tapylmasa bos setir."""
    fid = (car.get("telegram_file_id") or "").strip()
    if fid:
        return fid
    return _fid_map.get(car.get("image_path") or "", "")


def _fid_belle(car, message):
    """Telegram-dan gelen jogapdan file_id-ni cykar we kesha yaz."""
    global _fid_uytgedi
    try:
        ip = car.get("image_path") or ""
        if not ip or not message or not getattr(message, "photo", None):
            return
        fid = message.photo[-1].file_id
        if fid and _fid_map.get(ip) != fid:
            _fid_map[ip] = fid
            _fid_uytgedi = True
    except Exception:
        pass


_fid_yukle()


async def send_car_with_photo(update_or_message, car, keyboard=None, lang=DEFAULT_LANG,
                              gosmaca=""):
    """gosmaca: kartyn ashagyna goshmaca setir (29.09 - baha gozegciligi
    sebabi kartyn OZUNDE gorunsin, ayry habar bolup cat-y hapalamasyn)."""
    msg = update_or_message if hasattr(update_or_message, "reply_text") else update_or_message.message
    caption = build_caption(car, lang)
    if gosmaca:
        caption += "\n" + gosmaca
    try:
        _uid = msg.chat_id
    except Exception:
        _uid = None
    kb = keyboard or auction_keyboard_for_car(car, lang, uid=_uid)

    file_id = _fid_al(car)
    if file_id:
        try:
            await msg.reply_photo(photo=file_id, caption=caption, parse_mode="Markdown", reply_markup=kb)
            return
        except Exception as e:
            # file_id koneldi (Telegram ony pozupdyr) -> keshden ayyr
            logger.error(f"file_id surat: {e}")
            _fid_map.pop(car.get("image_path") or "", None)

    image_path = car.get("image_path", "")
    if image_path and Path(image_path).exists():
        try:
            with open(image_path, "rb") as photo:
                _m = await msg.reply_photo(photo=photo, caption=caption,
                                           parse_mode="Markdown", reply_markup=kb)
            _fid_belle(car, _m)          # indiki gezek yuklenmez
            _fid_yatda_sakla()
            return
        except Exception as e:
            logger.error(f"Surat ugratmady: {e}")
    # 06.12: surat botda ýok bolsa - serwerden (tekautomarket.com/ci/...) Telegram özi alýar
    _u = _ci_url(image_path)
    if _u:
        try:
            _m = await msg.reply_photo(photo=_u, caption=caption, parse_mode="Markdown", reply_markup=kb)
            _fid_belle(car, _m)
            _fid_yatda_sakla()
            return
        except Exception as e:
            logger.error(f"Surat URL: {e}")

    await msg.reply_text(caption, parse_mode="Markdown", reply_markup=kb)


async def send_batch(msg, uid, cars_list, title="", lang=None):
    """Suratlary 10-lyk toparlar bilen iberýär.

    Sebäp: "Al Qaryah" gözlense 136 maşyn -> 136 habar.
    Telegram sekuntda 1 habar goýberýär -> bot 2+ minut doňýar,
    hatda "flood control" jerimesi düşýär.
    """
    if lang is None:
        lang = lang_of(uid)
    st = _last_results.get(uid) or {}
    if title:
        st = {"title": title, "cars": cars_list, "sent": 0}
    cars_list = st.get("cars", [])
    start = st.get("sent", 0)
    chunk = cars_list[start:start + MAX_PHOTO_BATCH]

    for car in chunk:
        try:
            await send_car_with_photo(msg, car, lang=lang)
            await asyncio.sleep(PHOTO_DELAY)
        except Exception as e:
            logger.error(f"send_batch: {e}")

    st["sent"] = start + len(chunk)
    _last_results[uid] = st

    # 19.08: bu ýat (RAM) hiç haçan arassalanmaýardy. Her müşderiniň
    # doly netije sanawy saklanýardy -> müşderi köpelse bot ýady dolýar.
    # Indi diňe soňky 60 müşderi saklanýar (sahypalama üçin şol ýeterlik).
    if len(_son_gozleg) > 60:
        for _k in list(_son_gozleg.keys())[:-60]:
            _son_gozleg.pop(_k, None)
    if len(_last_results) > 60:
        for _k in list(_last_results.keys())[:-60]:
            _last_results.pop(_k, None)

    galan = len(cars_list) - st["sent"]
    if galan > 0:
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton(T(lang, "batch_more", n=min(galan, MAX_PHOTO_BATCH)),
                                 callback_data="more")
        ], [
            InlineKeyboardButton(T(lang, "batch_wa"), url=TEKWAY_WHATSAPP)
        ]])
        await msg.reply_text(
            T(lang, "batch_shown", sent=st["sent"], total=len(cars_list), left=galan),
            parse_mode="Markdown", reply_markup=kb)
    elif len(cars_list) > MAX_PHOTO_BATCH:
        await msg.reply_text(
            T(lang, "batch_all", n=len(cars_list), w=w_car(lang, len(cars_list))),
            parse_mode="Markdown", reply_markup=contact_keyboard())


async def send_car_to_chat(bot, chat_id, car, lang=None):
    if lang is None:
        lang = lang_of(chat_id)
    caption = build_caption(car, lang)
    kb = auction_keyboard_for_car(car, lang, uid=chat_id)
    image_path = car.get("image_path", "")
    _fid = _fid_al(car)
    if _fid:
        try:
            await bot.send_photo(chat_id=chat_id, photo=_fid, caption=caption,
                                 parse_mode="Markdown", reply_markup=kb)
            return
        except Exception as e:
            logger.error(f"Alert file_id: {e}")
            _fid_map.pop(image_path, None)
    try:
        if image_path and Path(image_path).exists():
            with open(image_path, "rb") as photo:
                _m = await bot.send_photo(chat_id=chat_id, photo=photo, caption=caption,
                                          parse_mode="Markdown", reply_markup=kb)
            _fid_belle(car, _m)
            _fid_yatda_sakla()
            return
    except Exception as e:
        logger.error(f"Alert surat: {e}")
    _u = _ci_url(image_path)
    if _u:
        try:
            _m = await bot.send_photo(chat_id=chat_id, photo=_u, caption=caption,
                                      parse_mode="Markdown", reply_markup=kb)
            _fid_belle(car, _m)
            _fid_yatda_sakla()
            return
        except Exception as e:
            logger.error(f"Alert surat URL: {e}")
    await bot.send_message(chat_id=chat_id, text=caption, parse_mode="Markdown", reply_markup=kb)


# ============================================================
# KOMANDALAR
# ============================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    track_user(update)
    # Ishgar bolsa — hemishelik duwme panelini gorkez (24.08)
    try:
        if _zk_rugsat(update.effective_user.id):
            _l = lang_of(update.effective_user.id)
            await update.message.reply_text(
                T(_l, "staff_panel"), parse_mode="Markdown",
                reply_markup=ishgar_klawiatura(_l, update.effective_user.id))
    except Exception:
        pass
    uid = update.effective_user.id

    # 23.09: ilkinji gezek gelen adam ilki DIL, soň ÝURT saýlaýar.
    if user_lang(uid) is None:
        await update.message.reply_text(
            T(DEFAULT_LANG, "choose_lang"), parse_mode="Markdown",
            reply_markup=dil_duwmeler())
        return
    if user_country(uid) is None:
        _l = lang_of(uid)
        await update.message.reply_text(
            T(_l, "choose_country"), parse_mode="Markdown",
            reply_markup=yurt_duwmeler(_l))
        return

    await esasy_ekran(update.message, uid)


async def esasy_ekran(msg, uid):
    """Dil we ýyl saýlanandan soňky esasy ekran."""
    lang = lang_of(uid)
    cars0 = suzgucle(load_cars(), uid)
    ex = suggest_text(cars0, 3)
    await msg.reply_text(
        T(lang, "start", ex=ex),
        parse_mode="Markdown", reply_markup=esasy_menyu(lang),
    )
    if not db_is_fresh(load_cars()):
        await msg.reply_text(T(lang, "not_ready"), parse_mode="Markdown",
                             reply_markup=contact_keyboard())
    # 27.09.2026 REWIZ: bu yerde "context" yokdy -> NameError.
    # try/except ony yuvdyardy, shonun ucin gorunmeyardi, yone
    # yatlatma barlagy esasy ekrandan HIC HACAN ishlanokdy.
    try:
        asyncio.create_task(check_alerts(msg.get_bot()))
    except Exception:
        pass


async def dil_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/dil · /lang — dili üýtgetmek."""
    await update.message.reply_text(T(DEFAULT_LANG, "choose_lang"),
                                    parse_mode="Markdown", reply_markup=dil_duwmeler())


async def yurt_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/yurt · /country — ýurdy üýtgetmek."""
    lang = lang_of(update.effective_user.id)
    await update.message.reply_text(T(lang, "choose_country"), parse_mode="Markdown",
                                    reply_markup=yurt_duwmeler(lang))


async def yyl_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/yyl · /year — ýyl süzgüjini üýtgetmek."""
    lang = lang_of(update.effective_user.id)
    await update.message.reply_text(T(lang, "choose_year"), parse_mode="Markdown",
                                    reply_markup=yyl_duwmeler(lang))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = lang_of(update.effective_user.id)
    cars = suzgucle(load_cars(), update.effective_user.id)
    ex = ", ".join(f"`{x}`" for x in suggest_models(cars, 3))
    auks = sorted({c.get("auction", "").split()[0] for c in cars if c.get("auction")})[:3]
    exa = ", ".join(f"`{x}`" for x in auks) or "`Marhaba`"
    await update.message.reply_text(
        T(lang, "help", ex=ex, exa=exa), parse_mode="Markdown",
    )
    # işgärlere goşmaça — müşderi bu bölümi görmeýär
    if _zk_rugsat(update.effective_user.id) and _zk_bar():
        await update.message.reply_text(
            "👔 *TEK topary üçin:*\n\n"
            "📋 */sargyt* — açyk sargytlar\n"
            "🔎 */sargyt ST-4* — şol sargydy aç\n"
            "🔄 */sargyt tazele* — Notion-dan täzeden oka",
            parse_mode="Markdown")


async def today_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _u = getattr(update, "effective_user", None) or getattr(update, "from_user", None)
    uid = _u.id if _u else 0
    lang = lang_of(uid)
    msg = update.message
    cars = load_cars()
    if not cars or not db_is_fresh(cars):
        await msg.reply_text(T(lang, "not_ready"), parse_mode="Markdown", reply_markup=contact_keyboard())
        return
    cars = suzgucle(cars, uid)
    if not cars:
        await msg.reply_text(T(lang, "today_empty_year", y=user_min_year(uid)),
                             parse_mode="Markdown")
        return
    # ⚠️ 24.08 — ŞAHAMÇALAR AÝRY SANALÝAR.
    # Erkin: "şu gün 3 auksion bar, näme üçin ikisini görkezýär?"
    # Sebäbi: Marhaba-nyň IKI şahamçasy (Souq Al Haraj we IND 12)
    # ikisi hem "Marhaba Auctions" ady bilen gelýär — bir setire
    # goşulýardy. Emma olar AÝRY auksion: aýry ýer, aýry sagat.
    # Indi: at + şahamça boýunça toparlanýar, sagady hem görkezilýär.
    counts = {}
    for c in cars:
        a = c.get("auction", "Näbelli")
        sh = (c.get("auction_branch") or "").strip()
        w = (c.get("auction_time") or "").strip()
        acar = (a, sh, w)
        counts[acar] = counts.get(acar, 0) + 1

    # Sagat boýunça tertip — gün nähili gidýär, şeýle görünsin
    def _tertip(x):
        (a, sh, w), n = x
        return (w or "99:99", -n)

    # ============================================================
    # 29.09.2026 (2-nji düzediş) — TEKST SANAWY AÝRYLDY
    # Erkin: "ýokarky sanaw we aşaky düwmeler şol bir zady
    #         gaýtalaýar, ekran gaty uzyn bolýar."
    # Indi: ýokarda DIŇE jemi (näçe maşyn, näçe auksion),
    #       galan ähli maglumat DÜWMÄNIŇ ÖZÜNDE —
    #       at, şahamça, sagat, maşyn sany.
    # ============================================================
    text = T(lang, "today_title")
    text += T(lang, "today_total", n=len(cars), a=len(counts),
              w=w_car(lang, len(cars)), wa=w_auc(lang, len(counts)))
    text += T(lang, "today_tap")
    hatarlar = []
    _duwme_acar = set()
    for (a, sh, w), n in sorted(counts.items(), key=_tertip):
        # Bir auksionyn iki sagady bolsa (seyrek) ikinji duwme
        # gaytalanmasyn - acar birmenzes bolsa atlanya.
        _k = auk_acar(a, sh)
        if _k in _duwme_acar:
            continue
        _duwme_acar.add(_k)
        _yaz = f"🏢 {auk_gysga(a, sh)}"
        if w:
            _yaz += f" · 🕐 {w}"
        _yaz += f" · {n} 🚗"
        hatarlar.append([InlineKeyboardButton(_yaz, callback_data=f"tda:{_k}")])
    await msg.reply_text(text, parse_mode="Markdown",
                         reply_markup=InlineKeyboardMarkup(hatarlar) if hatarlar else None)


async def contact_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(T(lang_of(update.effective_user.id), "contact_title"),
                                    parse_mode="Markdown", reply_markup=contact_keyboard())


async def id_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /id — Telegram ID gorkezya.

    Nam uchin gerek: zakaz sistemasy uchin Railway-a STAFF_IDS
    (ishgarlerin ID-leri) we TOPAR_CHAT_ID (topar grupbasy) yazmaly.
    Ol sanlary bashga yol bilen almak kyn - shonun uchin shu komanda.

    Howpsuz: adam dine OZ ID-sini goryar, bashgalarynkyny dal.
    """
    ch = update.effective_chat
    us = update.effective_user
    t = "🆔 *Telegram ID*\n\n"
    t += f"👤 Seniň ID-ň: `{us.id}`\n"
    if us.username:
        t += f"    @{esc(us.username)}\n"
    if ch and ch.type in ("group", "supergroup", "channel"):
        t += f"\n👥 Bu grupbanyň ID-si: `{ch.id}`\n"
        t += f"    {esc(ch.title or '')}\n"
        t += "\n_Grupba ID-si `TOPAR_CHAT_ID` üçin._"
    else:
        t += "\n_Grupbanyň ID-sini almak üçin — boty grupba goş, şol ýerde /id ýaz._"
    await update.message.reply_text(t, parse_mode="Markdown")


async def alert_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            T(lang_of(update.effective_user.id), "alert_help"),
            parse_mode="Markdown")
        return
    q = " ".join(context.args).upper()
    uid = str(update.effective_user.id)
    y = load_yatlatmas()
    y.setdefault(uid, [])
    lang = lang_of(uid)
    if q not in y[uid]:
        y[uid].append(q)
        save_yatlatmas(y)
        await update.message.reply_text(T(lang, "alert_set", q=esc(q)), parse_mode="Markdown")
    else:
        await update.message.reply_text(T(lang, "alert_exists", q=esc(q)), parse_mode="Markdown")


async def myalerts_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = str(update.effective_user.id)
    lang = lang_of(uid)
    my = load_yatlatmas().get(uid, [])
    if not my:
        await update.message.reply_text(T(lang, "alerts_empty"))
        return
    text = T(lang, "alerts_title")
    for i, a in enumerate(my, 1):
        text += f"{i}. {a}\n"
    text += T(lang, "alerts_del")
    await update.message.reply_text(text, parse_mode="Markdown")


async def delalert_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lang = lang_of(update.effective_user.id)
    if not context.args:
        await update.message.reply_text(
            T(lang, "delalert_help"), parse_mode="Markdown")
        return
    uid = str(update.effective_user.id)
    y = load_yatlatmas()
    my = y.get(uid, [])
    arg = " ".join(context.args).upper()
    if arg == "ALL":
        y[uid] = []
        save_yatlatmas(y)
        await update.message.reply_text(T(lang, "alerts_cleared"))
        return
    if arg in my:
        my.remove(arg)
        y[uid] = my
        save_yatlatmas(y)
        await update.message.reply_text(T(lang, "alert_deleted", q=esc(arg)),
                                        parse_mode="Markdown")
    else:
        await update.message.reply_text(T(lang, "alert_notfound", q=esc(arg)),
                                        parse_mode="Markdown")




async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Bot statistikasy - dine ADMIN ucin"""
    uid = update.effective_user.id
    if uid != ADMIN_ID:
        await update.message.reply_text("⛔ Bu komanda diňe admin üçin.")
        return

    users = load_users()
    if not users:
        await update.message.reply_text("📊 Entek ulanyjy ýok.")
        return

    today = get_today()
    from datetime import timedelta as _td
    now = datetime.now(DUBAI_TZ)
    week_days = set((now - _td(days=i)).strftime("%Y%m%d") for i in range(7))
    month_days = set((now - _td(days=i)).strftime("%Y%m%d") for i in range(30))

    total = len(users)
    today_active = sum(1 for u in users.values() if today in u.get("days", []))
    week_active = sum(1 for u in users.values() if week_days & set(u.get("days", [])))
    month_active = sum(1 for u in users.values() if month_days & set(u.get("days", [])))
    total_searches = sum(u.get("searches", 0) for u in users.values())

    # In kop gozlenen sozler
    from collections import Counter
    qc = Counter()
    for u in users.values():
        for q in u.get("queries", []):
            qc[q.upper()] += 1

    # Yatlatmalar
    y = load_yatlatmas()
    alert_users = sum(1 for v in y.values() if v)
    alert_total = sum(len(v) for v in y.values())

    # --- TAZE gelen ulanyjylar (first_seen boyunca) ---
    def _first_day(u):
        fs = str(u.get("first_seen", ""))
        return fs[:10].replace("-", "")     # "2026-08-14 09:12" -> "20260814"

    new_today = sum(1 for u in users.values() if _first_day(u) == today)
    new_week = sum(1 for u in users.values() if _first_day(u) in week_days)
    new_month = sum(1 for u in users.values() if _first_day(u) in month_days)

    # 12.10.2026 — Erkin: "haýsy ýurtdan gelýändigini bilmek peýdaly".
    # Ýurt eýýäm users.json-da bar (müşderi /start-da özi saýlaýar),
    # diňe hiç ýerde görkezilmeýärdi. TikTok reklamasy haýsy ýurtdan
    # adam getirýändigini görmek üçin gerek.
    yurt_jemi, yurt_bugun, yurt_hepde = Counter(), Counter(), Counter()
    for u in users.values():
        k = u.get("country") or "—"
        yurt_jemi[k] += 1
        _d = set(u.get("days", []))
        if today in _d:
            yurt_bugun[k] += 1
        if week_days & _d:
            yurt_hepde[k] += 1

    txt = "📊 *BOT STATISTIKASY*\n\n"
    txt += f"👥 *Jemi ulanyjy:* {total}\n\n"
    txt += "🆕 *Täze gelenler:*\n"
    txt += f"   Bugün: *{new_today}*\n"
    txt += f"   Şu hepde: *{new_week}*\n"
    txt += f"   Şu aý: *{new_month}*\n\n"
    txt += "🟢 *Aktiw (girip gören):*\n"
    txt += f"   Bugün: {today_active}\n"
    txt += f"   Şu hepde: {week_active}\n"
    txt += f"   Şu aý: {month_active}\n\n"
    txt += f"🔍 Jemi gözleg: {total_searches}\n"
    txt += f"🔔 Ýatlatma goýan: {alert_users} ({alert_total} sany)\n"

    if yurt_jemi:
        txt += "\n🌍 *Ýurtlar* — jemi · hepde · bugün\n"
        for k, n in yurt_jemi.most_common():
            if k == "—":
                at = "❓ Saýlanmadyk"
            else:
                at = (YURT_ATLARY.get(k) or {}).get("tm", k)
            txt += f"   {at} — *{n}* · {yurt_hepde.get(k, 0)} · {yurt_bugun.get(k, 0)}\n"

    if qc:
        txt += "\n🔝 *Iň köp gözlenen:*\n"
        for w, n in qc.most_common(10):
            txt += f"   {w} — {n}\n"

    txt += "\n📋 /users — ulanyjylaryň sanawy"
    await update.message.reply_text(txt, parse_mode="Markdown")


# ============================================================
# 29.09.2026 — /users INTERFEÝSI  (Erkin, 3-nji düzediş)
# ------------------------------------------------------------
# Erkin: "users diýip ýazamda spisok görünmegini islämok.
#         Diňe näçe users bardygyny göreýin, akkuratnyja bolsun.
#         Spisogy bir knopka basamda çyksyn. Owadanja interfeýs."
#
# Netije — IKI GATLAK:
#   1) /users  -> DIŇE san karty (sanaw ýok)
#   2) düwme   -> sanaw, 10-dan, ◀ ▶ bilen, "⬅ Yza" bilen karta dolanýar
#
# ⚠️ San karty ``` blok içinde — Telegram ony MONOSPACE edip görkezýär,
#    şonuň üçin sanlar bir hatarda dur (owadan görünýär).
#    Blok içinde * we _ bellik däl, ýagny at gaçyrmak gerek däl.
# ⚠️ Düwme basylanda TÄZE HABAR IBERILMEÝÄR — şol bir habar üýtgedilýär.
# ============================================================
USERS_SAHYPA = 10


def _users_sanlar():
    """Statistika sanlary - bir ýerde hasaplanýar."""
    users = load_users()
    today = get_today()
    from datetime import timedelta as _td
    now = datetime.now(DUBAI_TZ)
    hepde = set((now - _td(days=i)).strftime("%Y%m%d") for i in range(7))
    ay = set((now - _td(days=i)).strftime("%Y%m%d") for i in range(30))

    def _ilkinji(u):
        return str(u.get("first_seen", ""))[:10].replace("-", "")

    v = users.values()
    y = load_yatlatmas()
    return {
        "jemi": len(users),
        "akt_gun": sum(1 for u in v if today in u.get("days", [])),
        "akt_hep": sum(1 for u in v if hepde & set(u.get("days", []))),
        "akt_ay": sum(1 for u in v if ay & set(u.get("days", []))),
        "taze_gun": sum(1 for u in v if _ilkinji(u) == today),
        "taze_hep": sum(1 for u in v if _ilkinji(u) in hepde),
        "taze_ay": sum(1 for u in v if _ilkinji(u) in ay),
        "gozleg": sum(u.get("searches", 0) for u in v),
        "yatlat": sum(1 for k in y.values() if k),
    }


def _san(n):
    """1951 -> '1 951' (okamak aňsat)."""
    return f"{n:,}".replace(",", " ")


def _users_stat():
    """Esasy kart — /users şuny görkezýär."""
    d = _users_sanlar()
    if not d["jemi"]:
        return "📊 Entek ulanyjy ýok.", None
    # ⚠️ Blogyň içinde EMOJI ULANYLANOK — emoji monospace däl,
    #    goýulsa sanlar bir hatardan süýşýär we kart bozulýar.
    _c = "  ──────────────────────\n"
    g = "```\n"
    g += f"  JEMI ULANYJY  {_san(d['jemi']):>8}\n"
    g += _c
    g += f"  Aktiw  bugün  {_san(d['akt_gun']):>8}\n"
    g += f"         hepde  {_san(d['akt_hep']):>8}\n"
    g += f"         aý     {_san(d['akt_ay']):>8}\n"
    g += _c
    g += f"  Täze   bugün  {_san(d['taze_gun']):>8}\n"
    g += f"         hepde  {_san(d['taze_hep']):>8}\n"
    g += f"         aý     {_san(d['taze_ay']):>8}\n"
    g += _c
    g += f"  Jemi gözleg   {_san(d['gozleg']):>8}\n"
    g += f"  Ýatlatma      {_san(d['yatlat']):>8}\n"
    g += "```"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Ulanyjylaryň sanawy", callback_data="usr:l:last:0")],
        [InlineKeyboardButton("🔝 Iň köp gözlenen", callback_data="usr:q"),
         InlineKeyboardButton("🔄 Täzele", callback_data="usr:stat")],
    ])
    return "👥 *ULANYJYLAR*\n\n" + g, kb


def _users_sahypa(sahypa=0, tertip="last"):
    """Sanaw sahypasy — diňe düwme basylanda görkezilýär."""
    users = load_users()
    if not users:
        return "📊 Entek ulanyjy ýok.", None

    if tertip == "top":
        items = sorted(users.items(), key=lambda x: -x[1].get("searches", 0))
        tert_ady = "🔍 iň köp gözlän"
    else:
        items = sorted(users.items(), key=lambda x: x[1].get("last_seen", ""),
                       reverse=True)
        tert_ady = "🕐 soňky gelen"

    sahypalar = max(1, (len(items) + USERS_SAHYPA - 1) // USERS_SAHYPA)
    sahypa = max(0, min(sahypa, sahypalar - 1))
    bas = sahypa * USERS_SAHYPA
    bolek = items[bas:bas + USERS_SAHYPA]

    t = f"👥 *Sanaw*  ·  _{tert_ady}_\n\n"
    for i, (_uid, u) in enumerate(bolek, bas + 1):
        ad = esc(u.get("name", "?"))[:18]
        un = f" @{esc(u['username'])[:14]}" if u.get("username") else ""
        _ls = str(u.get("last_seen", ""))[:10].split("-")
        sg = f"{_ls[2]}.{_ls[1]}" if len(_ls) == 3 else ""
        t += f"{i}. {ad}{un} — 🔍{u.get('searches', 0)} · {sg}\n"
    t += f"\n_{bas+1}–{min(bas+USERS_SAHYPA, len(items))} / {len(items)}_"

    nav = []
    if sahypa > 0:
        nav.append(InlineKeyboardButton("◀", callback_data=f"usr:l:{tertip}:{sahypa-1}"))
    nav.append(InlineKeyboardButton(f"{sahypa+1}/{sahypalar}", callback_data="usr:noop"))
    if sahypa < sahypalar - 1:
        nav.append(InlineKeyboardButton("▶", callback_data=f"usr:l:{tertip}:{sahypa+1}"))

    calys = (InlineKeyboardButton("🕐 Soňky gelen", callback_data="usr:l:last:0")
             if tertip == "top" else
             InlineKeyboardButton("🔍 Iň köp gözlän", callback_data="usr:l:top:0"))
    return t, InlineKeyboardMarkup([
        nav, [calys],
        [InlineKeyboardButton("⬅ Yza", callback_data="usr:stat")],
    ])


def _users_gozlegler():
    """Iň köp gözlenen sözler."""
    from collections import Counter
    qc = Counter()
    for u in load_users().values():
        for q in u.get("queries", []):
            qc[q.upper()] += 1
    if not qc:
        t = "🔝 *Iň köp gözlenen*\n\n_Entek gözleg ýok._"
    else:
        t = "🔝 *Iň köp gözlenen*\n\n```\n"
        for i, (w, n) in enumerate(qc.most_common(12), 1):
            t += f"  {i:>2}. {w[:18]:<18} {_san(n):>5}\n"
        t += "```"
    return t, InlineKeyboardMarkup([
        [InlineKeyboardButton("⬅ Yza", callback_data="usr:stat")]])


async def top_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/top — in kop ulanyan musderiler (dine admin).

    14.11.2026 (Pawel) — Erkin: "imenno haysy ulanyjy kop ulananyny
    aytmady". /users-de ol maglumat bardy, yone IKI duwme basmaly we
    name gozleyani gorkezilmeyardi. Bu komanda bir gezekde berya:
    kim, nace gozleg, nace gun giren, sonky haçan, NAME gozleyar.
    Sol sanaw - in gyzgyn musderi sanawy.
    """
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Bu komanda diňe admin üçin.")
        return
    from collections import Counter
    users = load_users()
    if not users:
        await update.message.reply_text("📊 Entek ulanyjy ýok.")
        return
    y = load_yatlatmas()
    items = sorted(users.items(), key=lambda x: -x[1].get("searches", 0))[:15]

    t = "🔝 *IŇ KÖP ULANÝANLAR*\n_(gözleg sany boýunça)_\n\n"
    for i, (uid, u) in enumerate(items, 1):
        if not u.get("searches"):
            break
        ad = esc(u.get("name", "?"))[:20]
        un = f" @{esc(u['username'])[:15]}" if u.get("username") else ""
        gun = len(u.get("days", []))
        _ls = str(u.get("last_seen", ""))[:10].split("-")
        sg = f"{_ls[2]}.{_ls[1]}" if len(_ls) == 3 else "—"
        yat = len(y.get(str(uid), []) or [])
        t += f"*{i}. {ad}*{un}\n"
        t += f"    🔍 {u.get('searches', 0)} gözleg · 📅 {gun} gün · 🕐 {sg}\n"
        qc = Counter(q.upper() for q in (u.get("queries") or []))
        if qc:
            t += "    🚗 " + esc(", ".join(w for w, _ in qc.most_common(3))) + "\n"
        if yat:
            t += f"    🔔 {yat} ýatlatma\n"
        t += "\n"
    t += "_Bu adamlar maşyn gözläp ýör — iň mümkin müşderiler._"
    await update.message.reply_text(t[:4000], parse_mode="Markdown")


async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ulanyjylar - dine ADMIN. Diňe san karty, sanaw düwmede."""
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Bu komanda diňe admin üçin.")
        return
    t, kb = _users_stat()
    await _send_md_safe(update.message, t, reply_markup=kb)


# ============================================================
# ALERT BARLAG (background)
# ============================================================
# ⚠️ 30.09.2026 — IKI BARLAG BIR WAGTDA ISHLEMESIN (Erkin tapdy)
#   handle_message HER habarda check_alerts-i arka planda
#   isledyardi, alert_loop bolsa her 10 minutda. Netije: IKI-UC
#   barlag BIR WAGTDA ishleyardi we habarlar BIRI-BIRINE GIRYARDI:
#       "Senin gozlan EXPEDITION geldi"   <- 1-nji barlagdan
#       [Toyota Camry karty]              <- 2-nji barlagdan
#   Musderi "bot masynlary garysdyryar" diyip goryar.
#   Sonun ustune "sent" faylyny ikisem ayry okayardy ->
#   ayny alert IKI GEZEK gidip bilyardi.
#   Indi: bir wagtda DINE BIR barlag. Beylekisi dymyp gecya.
_alert_gulp = None


def _alert_gulp_al():
    global _alert_gulp
    if _alert_gulp is None:
        _alert_gulp = asyncio.Lock()
    return _alert_gulp


async def check_alerts(bot):
    gulp = _alert_gulp_al()
    if gulp.locked():
        logger.info("check_alerts: onki barlag isleyar - gecirildi")
        return
    async with gulp:
        await _check_alerts_ic(bot)


async def _check_alerts_ic(bot):
    try:
        cars = load_cars()
        if not cars:
            logger.info("check_alerts: DB bos")
            return
        if not db_is_fresh(cars):
            logger.info(f"check_alerts: DB kone (today={get_today()})")
            return
        if not habar_wagtymy():
            logger.info("check_alerts: gije - 08:45-e cenli saklanyar")
            return
        y = load_yatlatmas()
        if not y:
            logger.info(f"check_alerts: yatlatma yok ({ALERTS_FILE})")
            return
        logger.info(f"check_alerts: {len(y)} ulanyjy, {len(cars)} masyn")
        sent = load_sent()
        today = get_today()

        for uid, keywords in y.items():
            ulang = lang_of(uid)
            u_cars = suzgucle(cars, uid)
            for kw in (keywords or []):
                kwu = kw.upper()
                matches = [c for c in u_cars
                           if kwu in f"{c.get('brand','')} {c.get('model','')}".upper()]
                # ⚠️ 29.09.2026 REWIZ — TAPYLAN UÝLY ÝALŇYŞLYK:
                #   Ýatlatma DIŇE gönümel deňeşdirilýärdi. Rus müşderi
                #   "Камри" gözläp düwmä bassa, ýatlatma "КАМРИ" bolup
                #   ýazylýardy — baza bolsa latyn ("CAMRY").
                #   Netije: şol ýatlatma HIÇ HAÇAN işlemeýärdi, müşderi
                #   boş ýere garaşýardy. Indi gözlegdäki ýaly fuzzy
                #   (kiril + ýalňyş ýazuw) barlagy hem edilýär.
                _tapylan = None
                if not matches:
                    try:
                        # dine_takyk: sinonim/kiril HAWA, menzeshlik YOK.
                        # Sebabi fuzzy_find dokumentasiyasynda.
                        _tapylan, matches = fuzzy_find(kw, u_cars, dine_takyk=True)
                    except Exception as _fe:
                        logger.warning("alert fuzzy (%s): %s", kw, _fe)
                        matches = []
                if not matches:
                    continue
                key = f"{uid}|{kwu}|{today}"
                if sent.get(key):
                    continue
                try:
                    # Tapylan soz sorag bilen den dal bolsa (mysal
                    # "Камри" -> "camry") - HABARDA IKISEM yazylya.
                    # Yogsam tekst bir zat, kart baska zat bolup gorunya.
                    if _tapylan and _norm(_tapylan) != _norm(kw):
                        _tekst = T(ulang, "alert_hit_alias", q=esc(kw),
                                   s=esc(str(_tapylan).title()), n=len(matches))
                    else:
                        _tekst = T(ulang, "alert_hit", q=kw, n=len(matches))
                    await bot.send_message(
                        chat_id=int(uid), text=_tekst, parse_mode="Markdown")
                    for car in matches[:5]:
                        await send_car_to_chat(bot, int(uid), car, lang=ulang)
                    sent[key] = True
                    save_sent(sent)
                    logger.info(f"Alert: {uid} / {kw} / {len(matches)}")
                except Exception as e:
                    logger.error(f"Alert iberilmedi {uid}/{kw}: {e}")
    except Exception as e:
        logger.error(f"check_alerts: {e}")


async def alert_loop(app):
    await asyncio.sleep(60)
    while True:
        try:
            await check_alerts(app.bot)
        except Exception as e:
            logger.error(f"alert_loop: {e}")
        await asyncio.sleep(600)


# ============================================================
# BAHA GÖZEGÇILIGI — AWTOMAT   (29.09.2026 — Erkin makullady)
# ------------------------------------------------------------
# Erkin: "Baha barlagyny awtomat edeýinmi?" -> "Howa."
#
# ⚠️ MESELE
#   Bahalar surata seredip okalýar (OCR). Käwagt ýalňyş okaýar:
#       "135,000" -> 35000   (bir sifr düşýär)
#       "82,000"  -> 2000
#       "65,000"  -> 6500
#   Müşderi ýalňyş baha görse — biz ýalan maglumat berdik.
#   1 296 maşyny elden barlamak mümkin däl.
#
# ⚠️ NÄME ÜÇIN BOTDA, KOMPÝUTERDE DÄL
#   `baha_barla.py` her suraty gaýtadan OCR edýär — 5-10 minut.
#   Ony watcher-e goşsak, gijeki push şonça haýallaýar we
#   180 sekuntlyk çäge sygmaýar. Şonuň üçin BOTDA diňe SAN
#   DÜZGÜNLERI işleýär — OCR gerek däl, 1 sekunt, howp ýok.
#   OCR-li doly barlag `9_BAHALARY_BARLA.bat` bolup galýar.
#
# 29.09 hakyky synag: 1 296 maşyndan 33 sanysy güman edildi (2%).
#
# NÄHILI GÖRÜNÝÄR
#   Erkine günde BIR habar gelýär (sanaw ýok, gysga):
#       ⚠️ Baha gözegçiligi — 33 maşyn güman edilýär
#       [🚗 Görkez]  <- basanda kartlar surat bilen gelýär
#   Sanawy habaryň içine ýazmaýarys — Erkin uzyn sanawy halamaýar.
# ============================================================
BAHA_GOZEG_FILE = _DATA_DIR / "baha_gozeg.json"
BAHA_IN_AZ = 1000            # sundan arzan = güman
BAHA_IN_KOP = 400000         # sundan gymmat = güman
BAHA_ESSE = 6.0              # topar ortaçasyndan näçe esse tapawut
BAHA_TOPAR_IN_AZ = 8         # deňeşdirmek üçin toparda iň az näçe maşyn
BAHA_MAX_KART = 40           # bir gezekde iň köp näçe kart iberilsin

_baha_kesh = {}              # {sene: [(kod, sebap), ...]} — RAM


def baha_subhe(cars, sene):
    """Şol günüň güman edilýän bahalaryny gaýtarýar: [(car, [sebap])].

    ⚠️ TOPAR = AUKSION + ÝYL (3-lük). Diňe auksion boýunça
    deňeşdirmek ÝALŇYŞ: bir auksionda 2024 BMW X7 (179 000) hem,
    2013 Kia (3 000) hem bar — ikisi-de HAKYKY.
    """
    gun = [c for c in cars if str(c.get("date")) == str(sene)]
    if not gun:
        return []

    def _topar(c):
        try:
            y = int(c.get("year") or 0)
        except Exception:
            y = 0
        return (c.get("auction") or "?", y // 3)

    top = {}
    for c in gun:
        if c.get("price"):
            top.setdefault(_topar(c), []).append(c["price"])
    orta = {}
    for k, v in top.items():
        if len(v) >= BAHA_TOPAR_IN_AZ:
            v = sorted(v)
            n = len(v)
            orta[k] = v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2

    # ⚠️ 01.10.2026 — "BAHA ÝOK" HEMIŞE ÝALŇYŞLYK DÄL (Erkin tapdy).
    #   Marhaba 01.10-da 205 maşyny "Starting Bid: 0" bilen goýdy —
    #   surady özüm açyp gördüm, hakykatdanam nol. Bu auksionyň
    #   düzgüni (no reserve), OCR ýalňyşlygy däl.
    #   Eger bir auksionyň ýarysyndan köpüsi nolly bolsa — bu
    #   düzgün, duýduryş gerek däl. Ýekeje-ikije nol bolsa — ol
    #   hakykatdan OCR ýalňyşlygy bolup biler, duýdurylýar.
    _auk_jemi, _auk_nol = {}, {}
    for c in gun:
        a = c.get("auction") or "?"
        _auk_jemi[a] = _auk_jemi.get(a, 0) + 1
        if not c.get("price"):
            _auk_nol[a] = _auk_nol.get(a, 0) + 1
    _nolsuz_auk = {a for a, n in _auk_nol.items()
                   if n * 2 > _auk_jemi.get(a, 1)}

    netije = []
    for c in gun:
        try:
            p = int(c.get("price") or 0)
        except Exception:
            p = 0
        sebap = []
        if p == 0:
            if (c.get("auction") or "?") not in _nolsuz_auk:
                sebap.append("baha ýok")
        else:
            if p < BAHA_IN_AZ:
                sebap.append(f"gaty arzan (<{BAHA_IN_AZ})")
            if p > BAHA_IN_KOP:
                sebap.append(f"gaty gymmat (>{BAHA_IN_KOP})")
            m = orta.get(_topar(c))
            if m:
                if p > m * BAHA_ESSE:
                    sebap.append(f"ortaçadan ÝOKARY ({p / m:.0f} esse)")
                elif p * BAHA_ESSE < m:
                    sebap.append(f"ortaçadan PES ({m / p:.0f} esse)")
            if p % 50 != 0:
                sebap.append("togalak san däl")
        if sebap:
            netije.append((c, sebap))

    # iň howplusy ýokarda: "baha ýok" > "ortaçadan" > galany
    def _agram(s):
        if "baha ýok" in s[1]:
            return 0
        if any("ortaça" in x for x in s[1]):
            return 1
        return 2

    netije.sort(key=_agram)
    return netije


async def baha_gozeg_loop(app):
    """Her gün BIR gezek Erkine güman edilýän bahalar barada habar."""
    await asyncio.sleep(180)
    while True:
        try:
            cars = load_cars()
            today = get_today()
            if cars and db_is_fresh(cars) and habar_wagtymy():
                try:
                    st = json.loads(BAHA_GOZEG_FILE.read_text(encoding="utf-8"))
                except Exception:
                    st = {}
                if st.get("gun") != today:
                    subhe = baha_subhe(cars, today)
                    # ⚠️ ILKI BELLIK, SOŇ UGRAT — habar ugratmak birnäçe
                    #    sekunt dowam edýär, loop ýene gelse IKI GEZEK gitmez.
                    _json_yaz(BAHA_GOZEG_FILE, {"gun": today, "san": len(subhe)})
                    _baha_kesh[today] = [(get_car_code(c), s) for c, s in subhe]
                    if subhe:
                        nm = {}
                        for _c, ss in subhe:
                            for x in ss:
                                k = x.split(" (")[0]
                                nm[k] = nm.get(k, 0) + 1
                        setirler = "\n".join(
                            f"   • {v} sany — {k}"
                            for k, v in sorted(nm.items(), key=lambda a: -a[1]))
                        kb = InlineKeyboardMarkup([[InlineKeyboardButton(
                            f"🚗 Şu {min(len(subhe), BAHA_MAX_KART)} maşyny görkez",
                            callback_data=f"bsh:{today}")]])
                        await app.bot.send_message(
                            ADMIN_ID,
                            f"⚠️ *Baha gözegçiligi — {today[6:8]}.{today[4:6]}*\n\n"
                            f"{len(subhe)} maşynyň bahasy güman edilýär "
                            f"({len(subhe) * 100 // max(len([c for c in cars if str(c.get('date')) == today]), 1)}%)\n\n"
                            f"{setirler}\n\n"
                            f"_Doly OCR barlagy: 9\\_BAHALARY\\_BARLA.bat_",
                            parse_mode="Markdown", reply_markup=kb)
                        logger.info("Baha gozegciligi: %d subheli", len(subhe))
        except Exception as e:
            logger.error("baha_gozeg_loop: %s", e)
        await asyncio.sleep(1800)


# ============================================================
# MAGLUMAT GOZEGÇILIGI — Erkine duýduryş
# Sagat 10:00 bolup şu günki maşyn gelmedik bolsa — admin-e habar.
# (board 12.08, 3-nji priýoritet)
# ============================================================
DATA_WARN_HOUR = 7           # sagat näçede duýdursyn (Dubaý wagty)
# 22.08: on 10:00-dy. Maglumat adatça 01:00-da taýýar bolýar,
# şonuň üçin 10:00 gaty giç — Erkin meseläni bizden öň tapýardy.
# Indi 07:00-da duýdurýar.
WARN_FILE = _DATA_DIR / "data_warn.json"


def _load_warn():
    try:
        return json.loads(WARN_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_warn(d):
    try:
        _json_yaz(WARN_FILE, d)
    except Exception as e:
        logger.error(f"warn save: {e}")


def load_report(day):
    """Günlik hasabat: haýsy PDF işlendi, näçe maşyn çykdy."""
    p = Path(f"gun_hasabat_{day}.json")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []


def report_lines(day, cars):
    """Auksion + ŞAHA boýunça setirler. Hasabat ýok bolsa bazadan hasaplaýar.

    20.09: öň her PDF bölegi aýry setir bolýardy ("31 auksion").
    28.10 (Erkin): Marhaba bir günde 2 şahadan gelende ikisi bir setire
    birleşýärdi — müşderi 17:00 diýip pikir edip 18:30-daky şaha giç galyp
    bilerdi. Indi her şaha aýry setir, sagady bilen, başlaýan wagty boýunça
    tertiplenen.
    """
    rep = load_report(day)
    cnt, times = {}, {}
    for c in cars:
        if str(c.get("date")) == day:
            a = (c.get("auction") or "?").strip()
            sh = (c.get("auction_branch") or "").strip()
            k = (a, sh)
            cnt[k] = cnt.get(k, 0) + 1
            w = (c.get("auction_time") or "").strip()
            if w and k not in times:
                times[k] = w

    pages = {}
    for r in rep:
        a = str(r.get("auction", "?")).strip()
        if a.upper().startswith("PUSH"):
            continue
        pages[a] = pages.get(a, 0) + (r.get("pages") or 0)
        if not any(k[0] == a for k in cnt):
            cnt[(a, "")] = 0

    # bir auksion näçe şahada - sahypa sanyny diňe bir şahaly bolsa görkez
    saha_sany = {}
    for a, sh in cnt:
        saha_sany[a] = saha_sany.get(a, 0) + 1

    out = []
    for (a, sh), n in sorted(cnt.items(),
                             key=lambda it: (times.get(it[0], "99:99"), -it[1])):
        mark = "⚠️" if n == 0 else "🏢"
        ad = auk_gysga(a, sh)[:40]
        w = times.get((a, sh), "")
        wagt = f" · {w}" if w else ""
        sah = ""
        if saha_sany.get(a, 1) == 1 and pages.get(a):
            sah = f"  _({pages[a]} sah.)_"
        out.append(f"{mark} {esc(ad + wagt)} — *{n}* maşyn{sah}")
    return out


ADMIN_ALERTS_FILE = Path("admin_alerts.json")      # repo-dan gelya
SENT_ADMIN_FILE = _DATA_DIR / "sent_admin_alerts.json"


async def check_parser_alerts(bot):
    """PDF işlenip 0 maşyn çykan bolsa — Erkine habar ber.

    14.08 KHAT sapagy: auksion şablonyny üýtgetdi, 243 sahypadan 0 maşyn
    çykdy we HIÇ KIM BILMEDI. Indi şeýle ýagdaýda derrew habar gelýär.
    """
    try:
        if not ADMIN_ALERTS_FILE.exists():
            return
        alerts = json.loads(ADMIN_ALERTS_FILE.read_text(encoding="utf-8"))
        try:
            sent = set(json.loads(SENT_ADMIN_FILE.read_text(encoding="utf-8")))
        except Exception:
            sent = set()

        # 18.08 DUZEDIS — ÝALAN DUÝDURYŞ
        # Mesele: auksion 0 maşyn berýär -> duýduryş ýazylýar. Soň Pawel
        # düzedip gaýtadan işleýär, 92 maşyn goşulýar. Emma köne duýduryş
        # faýlda galýar we bot restart bolanda ÝENE iberilýär.
        # Erkin "auksion işlenmedi" diýen habary alýar, aslynda maşynlar bar.
        # Indi: iberilmezden öň BAZA barlanýar — şol gün şol auksionda
        # maşyn bar bolsa, duýduryş ugradylmaýar (çözülen hasaplanýar).
        def _cozulenmi(a):
            try:
                pdf = str(a.get("pdf", ""))
                dat = str(a.get("date", ""))
                if not dat:
                    return False
                stem = re.sub(r'[^\w]', '_', pdf.rsplit(".", 1)[0])
                for c in load_cars():
                    if c.get("date") != dat:
                        continue
                    # a) şol PDF-den surat bar
                    if stem and stem in str(c.get("image_path", "")):
                        return True
                    # b) ýa-da şol auksion ady indi bazada bar
                    if c.get("auction") and c["auction"] == a.get("auction"):
                        return True
            except Exception:
                pass
            return False

        # 14.11.2026 DUZEDIS (Pawel) — HER GUN GAYTALANYAN HABAR
        # Mesele: Railway her push-dan son bot-y gaytadan achya, sonda
        # SENT_ADMIN_FILE (wagtlaycha diskde) yitya we ENE AHLI kone
        # duyduryshlar gaytadan ugradylya. "GITHUB-A GITMEDI" duyduryshy
        # bolsa hic haçan "cozulen" hasaplanmaya (ol auksion dal), shonun
        # ucin awgustdan bari her gun Erkine gelip durdy.
        # Indi: 2 gunden kone duydurysh ugradylmaya - dymyp yapylya.
        # Shu gunki hakyky mesele (auksion islenmedi) onki yaly gelya.
        _bu_gun = datetime.now().strftime("%Y%m%d")
        _chak = (datetime.now() - timedelta(days=2)).strftime("%Y%m%d")

        yeni = []
        for a in alerts:
            if not a.get("id") or a["id"] in sent:
                continue
            if str(a.get("date", "")) < _chak:
                sent.add(a["id"])          # kone - dymyp yap
                continue
            if _cozulenmi(a):
                sent.add(a["id"])          # dymyp ýap - eýýäm düzeldilipdir
                logger.info(f"alert cozulen - ugradylmady: {a['id']}")
                continue
            yeni.append(a)
        if not yeni and sent:
            _json_yaz(SENT_ADMIN_FILE, sorted(sent))

        for a in yeni:
            d = str(a.get("date", ""))
            ds = f"{d[6:8]}.{d[4:6]}" if len(d) == 8 else d
            txt = (
                f"🔴 *AUKSION IŞLENMEDI*\n\n"
                f"🏢 {esc(a.get('auction', '?'))}\n"
                f"📅 {ds}\n"
                f"📄 {esc(a.get('pdf', ''))}\n\n"
                f"⚠️ {esc(a.get('msg', ''))}\n\n"
                f"Sebäbi köplenç: *auksion PDF şablonyny üýtgedipdir* — "
                f"tekst okalmaýar.\n"
                f"Şu auksionyň maşynlary botda ÝOK. Pawel-a aýt."
            )
            r = a.get("reasons") or {}
            if r:
                txt += "\n\n_Aýrylan sebäpler:_\n"
                for k, v in list(r.items())[:4]:
                    txt += f"• {esc(k)} — {v}\n"
            try:
                await bot.send_message(ADMIN_ID, txt, parse_mode="Markdown")
                sent.add(a["id"])
            except Exception as e:
                logger.error(f"parser alert ugradylmady: {e}")

        if yeni:
            _json_yaz(SENT_ADMIN_FILE, sorted(sent))
    except Exception as e:
        logger.error(f"check_parser_alerts: {e}")


async def data_watch_loop(app):
    """Her 15 minutda barlaýar. Bir günde bir gezek habar iberýär."""
    await asyncio.sleep(90)
    while True:
        try:
            now = datetime.now(DUBAI_TZ)
            today = get_today()
            st = _load_warn()

            if st.get("day") != today:
                st = {"day": today, "warned": False, "ok": False}

            cars = load_cars()
            fresh = db_is_fresh(cars)

            # Parser duyduryşlary (0 masyn cykan auksionlar)
            # 20.09: gije ugradylmaýar - 08:45-den soň.
            if habar_wagtymy():
                await check_parser_alerts(app.bot)

            # 1) Maglumat geldi -> bir gezek "taýýar" habary
            #    20.09: diňe 08:45-den soň (gije ýatýarlar).
            if fresh and not st.get("ok") and habar_wagtymy():
                st["ok"] = True
                _save_warn(st)
                try:
                    await app.bot.send_message(
                        ADMIN_ID,
                        f"✅ *Maglumat taýýar*\n\n"
                        f"📅 {today[6:8]}.{today[4:6]}  ·  "
                        f"🕐 {now.strftime('%H:%M')} (Dubaý)\n"
                        f"🚗 *{len(cars)} maşyn*  ·  "
                        f"{len(report_lines(today, cars))} auksion\n\n"
                        + "\n".join(report_lines(today, cars))
                        + "\n\n_Jikme-jik: /hasabat_",
                        parse_mode="Markdown")
                except Exception as e:
                    logger.error(f"data ok msg: {e}")

            # 2) Sagat 10:00 boldy, maglumat ýok -> duýduryş
            elif (not fresh and not st.get("warned")
                  and now.hour >= DATA_WARN_HOUR):
                st["warned"] = True
                _save_warn(st)
                try:
                    await app.bot.send_message(
                        ADMIN_ID,
                        f"🔴 *DUÝDURYŞ — bugün maglumat ýok*\n\n"
                        f"Sagat *{now.strftime('%H:%M')}* (Dubaý), "
                        f"şu günki auksion maşynlary heniz gelmedi.\n\n"
                        f"Müşderiler häzir *«entek taýýar däl»* ýazgysyny görýär.\n\n"
                        f"Barla:\n"
                        f"• PDF-ler `In` papka atyldymy?\n"
                        f"• Watcher işleýärmi?\n"
                        f"• GitHub-a iberildimi?\n\n"
                        f"Bazadaky soňky sene: `{max((str(c.get('date','')) for c in cars), default='ýok')}`",
                        parse_mode="Markdown")
                except Exception as e:
                    logger.error(f"data warn msg: {e}")
            else:
                _save_warn(st)

        except Exception as e:
            logger.error(f"data_watch_loop: {e}")
        await asyncio.sleep(900)   # 15 minut


async def post_init(app):
    asyncio.create_task(alert_loop(app))
    asyncio.create_task(data_watch_loop(app))
    asyncio.create_task(gundelik_habar_loop(app))
    asyncio.create_task(reklama_loop(app))   # 16.12 saýt reklamasy
    asyncio.create_task(baha_gozeg_loop(app))
    # 20.11.2026: yarym galan zakaz sorag-jogaplary diskden okalya
    # (Railway restart-dan son dowam etsin)
    try:
        _zg_oka()
        if _ZG:
            logger.info("Zakaz sorag-jogaby dowam edyar: %d adam", len(_ZG))
    except Exception as _e:
        logger.warning("zg_oka: %s", _e)
    if ZK is not None and ZK.isleyarmi():
        ZK._hb_oka()          # 26.08: onki habarlar diskden okalya
        _tz_oka()
        asyncio.create_task(zakaz_gozegcilik(app))
        _alyj = (ZK.TOPAR_CHAT_ID or ", ".join(sorted(ZK.STAFF_IDS)) or "—")
        logger.info("ZAKAZ moduly isjen (Notion baglandy)")
        logger.info("SARGYT awtomat habary -> %s (her 30 min)", _alyj)
    else:
        logger.info("ZAKAZ moduly ochuk (NOTION_TOKEN yok)")
    logger.info("Alert loop isledildi (her 10 min)")
    logger.info(f"Maglumat gozegciligi isledildi (duyduryş sagat {DATA_WARN_HOUR}:00)")
    logger.info(f"Gundelik habar isledildi (her gun sagat {HABAR_SAGAT}:00)")

    # ⚠️ 24.08 — TELEGRAMYN "MENU" DUWMESI.
    # Erkin: "panel gitdi, her sapar /start yazmalymy?"
    # Ashakdaky duwme paneli Telegram kate yygnaya (yazyp bashlanda).
    # Emma yazgy meydanynyn CHEP tarapyndaky gok "Menu" duwmesi
    # HIC HACAN yitmeya. Ishgarlere shol menyuda "Sargytlar" chykar.
    try:
        from telegram import BotCommand, BotCommandScopeChat, BotCommandScopeDefault

        # Mushderiler uchin — sada.
        # 29.09.2026 REWIZ: on menyu DINE TURKMENCHEDI. Rus musderi
        # Telegramyn gok "Menu" duwmesine basanda "Başla / Kömek"
        # gorýardi we dushunenokdy. Indi Telegram ulanyjynyn OZ
        # dil sazlamasyna gora gorkezya (language_code).
        _MENYU = {
            None: [("start", "Başla"), ("today", "Şu günki auksionlar"),
                   ("lang", "Dil / Язык / Language"),
                   ("help", "Kömek"), ("contact", "Habarlaşmak")],
            "ru": [("start", "Старт"), ("today", "Аукционы сегодня"),
                   ("lang", "Dil / Язык / Language"),
                   ("help", "Помощь"), ("contact", "Связаться")],
            "en": [("start", "Start"), ("today", "Today's auctions"),
                   ("lang", "Dil / Язык / Language"),
                   ("help", "Help"), ("contact", "Contact us")],
        }
        for _lc, _cmds in _MENYU.items():
            try:
                await app.bot.set_my_commands(
                    [BotCommand(c, t) for c, t in _cmds],
                    scope=BotCommandScopeDefault(),
                    language_code=_lc)
            except Exception as e:
                logger.warning("Menyu (%s) goyulmady: %s", _lc, e)

        # ============================================================
        # 20.11.2026 (Erkin) — "Sargyt komandanam ayyr, ahli zat
        # knopkada bolsun."
        # Menyuda /sargyt we /today ayryldy - olar eyyam panelde
        # duwme: "📋 Sargytlar", "➕ Zakaz goş", "🔄 Täzele", "📅 Şu gün".
        #
        # /start GALYAR - ol HOWPSUZLYK duwmesi: panel ýitse
        # (Telegram ony kate ýygnaýar) yzyna getirmegin yeke-tak
        # yoly. Komandalaryn OZI hem ishlap dur (yatda galanlar
        # uchin), dine menyuda gorunmeya.
        # ============================================================
        _ishgarler = set(ZK.STAFF_IDS) if ZK else set()
        _ishgarler.add(str(ADMIN_ID))
        for _uid in _ishgarler:
            try:
                await app.bot.set_my_commands([
                    BotCommand("start", "⌨️ Düwmeleri yzyna getir"),
                    BotCommand("help", "Kömek"),
                ], scope=BotCommandScopeChat(chat_id=int(_uid)))
            except Exception as e:
                logger.warning("Menyu goyulmady (%s): %s", _uid, e)
        logger.info("Menyu duwmesi goyuldy (%d isgar)", len(_ishgarler))
    except Exception as e:
        logger.warning("set_my_commands basartmady: %s", e)




async def hasabat_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Şu günki PDF-ler doly işlendimi — jikme-jik (diňe admin)."""
    if str(update.effective_user.id) != str(ADMIN_ID):
        await update.message.reply_text("⛔ Bu komanda diňe admin üçin.")
        return

    cars = load_cars()
    day = max((str(c.get("date", "")) for c in cars), default=get_today())
    rep = load_report(day)

    t = f"📋 *GÜNLIK HASABAT — {day[6:8]}.{day[4:6]}*\n\n"
    if not rep:
        t += ("_Hasabat faýly ýok._\n"
              "Bu köne maglumat bolmagy mümkin — hasabat 15.08-den başlap ýazylýar.\n\n")
        for ln in report_lines(day, cars):
            t += ln + "\n"
        await update.message.reply_text(t, parse_mode="Markdown")
        return

    tot_pages = sum(r.get("pages", 0) for r in rep)
    tot_kept = sum(r.get("kept", 0) for r in rep)
    tot_rej = sum(r.get("rejected", 0) for r in rep)

    t += f"📄 *{len(rep)} PDF* işlendi  ·  {tot_pages} sahypa\n"
    t += f"✅ Alnan: *{tot_kept}*  ·  🚫 Süzülen: {tot_rej}\n\n"

    for r in sorted(rep, key=lambda x: -(x.get("kept") or 0)):
        kept = r.get("kept", 0)
        pages = r.get("pages", 0)
        rej = r.get("rejected", 0)
        mark = "⚠️" if kept == 0 else "✅"
        t += f"{mark} *{esc(str(r.get('auction', '?')))}*\n"
        t += f"    {kept} maşyn  ·  {pages} sahypa  ·  {rej} süzüldi\n"
        # 20.08 DUZEDIS — /hasabat JOGAP BERMEYARDI
        # Onki setir: _{esc(pdf)}_  ->  _20-AUG-2026\_260819\_202619.pdf_
        # Telegram-yn KONE Markdown-y entity ICINDE "\_" kabul edenok.
        # Netije: "Can't parse entities" -> habar ASLA iberilmeya, bot dymya.
        # (West Cars faylynyn adynda "_" kop - sonun ucin sho gun doly dymdy.)
        # Indi: kursiw ayryldy, at `code` gornushinde berilýar - howpsuz.
        _pdf = str(r.get('pdf', ''))[:44].replace('`', "'")
        t += f"    `{_pdf}`  {r.get('time', '')}\n\n"

    bos = [r for r in rep if not r.get("kept")]
    if bos:
        t += "🔴 *Maşyn çykmadyk PDF bar — barla!*\n"
    else:
        t += "_Ähli PDF üstünlikli işlendi._\n"

    t += f"\n🚗 Bazada jemi: *{len([c for c in cars if str(c.get('date')) == day])}* maşyn"

    await _send_md_safe(update.message, t)


async def gozleg_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Müşderiler näme gözleýär, näme tapylmaýar (diňe admin)."""
    if str(update.effective_user.id) != str(ADMIN_ID):
        await update.message.reply_text("⛔ Bu komanda diňe admin üçin.")
        return

    d = _load_searches()
    found, fuzzy, none = d["found"], d["fuzzy"], d["none"]
    total = sum(found.values()) + sum(fuzzy.values()) + sum(none.values())

    if not total:
        await update.message.reply_text(
            "📊 *Gözleg statistikasy*\n\n"
            "Entek gözleg ýok. Müşderiler ýazyp başlanda şu ýerde görüner:\n"
            "• iň köp gözlenen maşynlar\n"
            "• tapylmadyk gözlegler\n"
            "• ýalňyş ýazylyp düzedilen sözler",
            parse_mode="Markdown")
        return

    t = "📊 *GÖZLEG STATISTIKASY*\n\n"
    t += f"🔢 Jemi gözleg: *{total}*\n"
    t += f"✅ Tapyldy: {sum(found.values())}  ·  "
    t += f"🔎 Düzedildi: {sum(fuzzy.values())}  ·  "
    t += f"📭 Tapylmady: {sum(none.values())}\n\n"

    if none:
        t += "🔴 *TAPYLMADY* (iň möhüm — bazada ýok ýa bot düşünmedi)\n"
        for q, n in sorted(none.items(), key=lambda x: -x[1])[:15]:
            t += f"   `{code_ok(q)}` — {n}×\n"
        t += "\n"

    if fuzzy:
        t += "🔎 *ÝALŇYŞ ÝAZYLYP DÜZEDILEN*\n"
        for k, n in sorted(fuzzy.items(), key=lambda x: -x[1])[:15]:
            a, _, b = k.partition(">")
            t += f"   `{code_ok(a)}` → *{esc(b)}* — {n}×\n"
        t += "\n"

    if found:
        t += "✅ *IŇ KÖP GÖZLENEN*\n"
        for q, n in sorted(found.items(), key=lambda x: -x[1])[:15]:
            t += f"   `{code_ok(q)}` — {n}×\n"

    t += "\n_Tapylmadyk sözleri maňa aýt — sinonim sanawyna goşaryn._"

    await _send_md_safe(update.message, t)


async def sonky_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Soňky 30 gözleg — janly görnüş (diňe admin)."""
    if str(update.effective_user.id) != str(ADMIN_ID):
        await update.message.reply_text("⛔ Bu komanda diňe admin üçin.")
        return
    d = _load_searches()
    last = d.get("last", [])[-30:]
    if not last:
        await update.message.reply_text("📭 Entek gözleg ýok.")
        return
    icon = {"found": "✅", "fuzzy": "🔎", "none": "📭"}
    t = "🕐 *SOŇKY 30 GÖZLEG*\n\n"
    for r in reversed(last):
        t += f"{icon.get(r.get('k'), '•')} `{code_ok(r.get('q'))}` — {r.get('n', 0)} maşyn  `{code_ok(r.get('t'))}`\n"
    await _send_md_safe(update.message, t)


# ============================================================
# ZAKAZ — diňe işgärler üçin (Notion-dan okaýar)
# ============================================================
def _zk_bar():
    return ZK is not None and ZK.isleyarmi()


def _zk_rugsat(uid):
    """Admin hemişe, galanlary STAFF_IDS sanawynda bolmaly."""
    return str(uid) == str(ADMIN_ID) or (ZK and ZK.staffmy(uid))


def _zk_tap(zakazlar, kod):
    for z in zakazlar:
        if z["kod"] == kod:
            return z
    return None


def _zk_duwmeler(z, tapylan=0):
    """
    ⚠️ 24.08 — DUWMELER BULASHYARDY.
    Erkin sorady: "3 sany name zat?"
    Sebabi: "Auksionlardan gozle" (HEREKET) we "Gozlenyar" (STATUS)
    ikisinde hem 🔍 emoji bardy — birmenzesh gorunyardi.
    Indi: hereket duwmesi bashga emoji + uly harp, status duwmeleri
    "→" bilen bashlaya (status BELLEMEK diyip dushnukli bolsun).
    """
    setirler = []
    # 1) HEREKET — auksionlardan gozleyar, sargyda degmeya
    if tapylan:
        setirler.append([InlineKeyboardButton(
            f"🔎 {tapylan} MAŞYNY GÖRKEZ", callback_data=f"zkg:{z['kod']}")])
    else:
        setirler.append([InlineKeyboardButton(
            "🔎 AUKSIONLARDAN GÖZLE", callback_data=f"zkg:{z['kod']}")])
    # 2) STATUS bellemek — Notion-da yagdayy uytgedya
    # 20.11.2026: on 4 sany berk duwme bardy (Gozlenyar/Tapyldy/
    # Auksionda/Alyndy) - masyn alnandan sonky yol (tolег, konteyner,
    # yol, geldi, tabshyryldy) hic yerde bellenmeyardi. Indi duwmeler
    # HAZIRKI statusdan gelip cykya: indiki 2 adim gorkezilya.
    _tert = getattr(ZK, "STATUS_TERTIP", [])
    _cur = z.get("status") or "Täze"
    try:
        _i = _tert.index(_cur)
    except ValueError:
        _i = -1
    _indiki = _tert[_i + 1:_i + 3] if _i >= 0 else _tert[1:3]
    if _indiki:
        setirler.append([
            InlineKeyboardButton(f"→ {st}", callback_data=f"zks:{z['kod']}:{st}")
            for st in _indiki])
    if _cur in getattr(ZK, "GOZLEG_STATUS", set()):
        setirler.append([
            InlineKeyboardButton("❌ Utuldy", callback_data=f"zks:{z['kod']}:Utuldy"),
            InlineKeyboardButton("🚫 Ýatyryldy", callback_data=f"zks:{z['kod']}:Ýatyryldy"),
        ])
    if z.get("url"):
        setirler.append([InlineKeyboardButton("🔗 Notion-da aç", url=z["url"])])
    return InlineKeyboardMarkup(setirler)


async def zakazlar_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Işlenmeli zakazlaryň sanawy (diňe işgärler)."""
    uid = update.effective_user.id
    if not _zk_rugsat(uid):
        await update.message.reply_text("⛔ Bu komanda diňe TEK topary üçin.")
        return
    if not _zk_bar():
        await update.message.reply_text(
            "⚙️ Zakaz sistemasy entek birikdirilmedik.\n\n"
            "_Railway → Variables → `NOTION_TOKEN` goşulmaly._",
            parse_mode="Markdown")
        return

    await update.message.chat.send_action("typing")
    mejbury = bool(context.args and context.args[0].lower() in ("tazele", "yenile"))
    zakazlar = await ZK.zakazlary_al(mejbury=mejbury)
    if not zakazlar:
        await update.message.reply_text(
            "📭 Notion-da açyk sargyt ýok.",
            reply_markup=ishgar_klawiatura(uid=uid))
        return

    # ⚠️ 24.08: Erkin "panel gitdi" diydi — ol ýazgy meýdanyna
    # bir zat ýazanda Telegram paneli ýygnaýar (adaty özüni alyp baryş).
    # Çözgüt: goşmaça habar ibermän, paneli SANAW habaryna dakýas.
    # Şeýdip her gezek sargyt görende panel özi yzyna gelýär.
    await _send_md_safe(update.message, ZK.sanaw_teksti(zakazlar),
                        reply_markup=ishgar_klawiatura(uid=uid))

    acyk = [z for z in zakazlar if z["status"] in ZK.ACIK_STATUS]
    if acyk:
        knopka, hatar = [], []
        for z in acyk[:12]:
            hatar.append(InlineKeyboardButton(z["kod"], callback_data=f"zk:{z['kod']}"))
            if len(hatar) == 3:
                knopka.append(hatar)
                hatar = []
        if hatar:
            knopka.append(hatar)
        await update.message.reply_text(
            "👇  Açmak üçin bas:",
            reply_markup=InlineKeyboardMarkup(knopka))


async def zakaz_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/zakaz ZAK-3 — bir zakazyň jikme-jigi."""
    uid = update.effective_user.id
    if not _zk_rugsat(uid):
        await update.message.reply_text("⛔ Bu komanda diňe TEK topary üçin.")
        return
    if not _zk_bar():
        await update.message.reply_text("⚙️ Zakaz sistemasy birikdirilmedik.")
        return
    if not context.args:
        await update.message.reply_text(
            "Ulanyş: `/zakaz S-3`\n\nÄhli zakazlar: /zakazlar",
            parse_mode="Markdown")
        return

    kod = context.args[0].upper()
    zakazlar = await ZK.zakazlary_al()
    # Prefiks kodda gataldylmayar - bazadaky hakyky kodlardan alynya.
    # Erkin ony Notion-dan uytgedip bilya (ZAK -> S), bot ozi tutya.
    _pre = ZK.prefiks_tap(zakazlar)
    if _pre and not kod.upper().startswith(_pre.upper()):
        kod = f"{_pre}-" + kod.lstrip("-")
    z = _zk_tap(zakazlar, kod)
    if not z:
        await update.message.reply_text(f"📭 `{code_ok(kod)}` tapylmady.",
                                        parse_mode="Markdown")
        return

    cars = load_cars()
    # ⚠️ 26.08 — min_bal=3 (TAKYK gabatlama).
    # On bu yerde adaty gabatla() chagyrylyardy: model tapylmasa
    # MARKA boyuncha gin sanaw beryardi we sany "gabat gelyan masyn"
    # diyip gorkezyardi. Netije: "Lexus ES 350" sargydynda
    # "1 gabat gelyan masyn bar" yazyldy — ol Lexus UX-di.
    # Indi bu san dine hakyky model gabatlamasyny sanaya.
    tapylan = ZK.gabatla(z, cars, _norm, min_bal=3) if db_is_fresh(cars) else []
    await update.message.reply_text(
        ZK.jikme_jik_teksti(z, len(tapylan)),
        parse_mode="Markdown", reply_markup=_zk_duwmeler(z, len(tapylan)))


# ============================================================
# ISHGAR DUWMELERI — hemishelik panel
# ============================================================
# ⚠️ 24.08: Erkin "/sargyt yazmak halamok" diydi. Dogry — her gezek
# "/" basyp soz yazmak howlukmac ishde bogyar.
# Chozgut: ekranyn ashagynda HEMISHE duran duwmeler. Bir basyş.
# Diňe ISHGARLERE gorkezilya, mushderiler gormeya.
# 23.09: panel hem ulanyjynyň dilinde. Erkin rusça saýlanda ekranda
# türkmençe düwmeler galýardy — garyşyk görünýärdi.
# Iki diliň hem ýazgylary sanawda dur, şonuň üçin dil çalşanda
# öňki düwmä basylsa-da bot düşünýär.
ISHGAR_DUWME = {
    "📋 Sargytlar": "sanaw",
    "🔄 Täzele": "tazele",
    "📅 Şu gün": "bugun",
    "📋 Заказы": "sanaw",
    "🔄 Обновить": "tazele",
    "📅 Сегодня": "bugun",
    "📋 Orders": "sanaw",
    "🔄 Refresh": "tazele",
    "📅 Today": "bugun",
    "➕ Zakaz goş": "zakaz_gos",
    "➕ Заказ": "zakaz_gos",
    "➕ New order": "zakaz_gos",
    # 20.11.2026 (Erkin): "olary hem duwma owur" — /stats we /leads
    "📊 Hasabat": "hasabat",
    "🟢 Gyzyklanmalar": "leads",
}

_ISHGAR_PANEL = {
    "tm": ("📋 Sargytlar", "🔄 Täzele", "📅 Şu gün", "Maşyn gözlemek üçin ýaz…"),
    "ru": ("📋 Заказы", "🔄 Обновить", "📅 Сегодня", "Напишите марку машины…"),
    "en": ("📋 Orders", "🔄 Refresh", "📅 Today", "Type a car make…"),
}
# 20.11.2026: panele 4-nji duwme — zakaz goshmak
_ZG_DUWME = {"tm": "➕ Zakaz goş", "ru": "➕ Заказ", "en": "➕ New order"}


def ishgar_klawiatura(lang=DEFAULT_LANG, uid=None):
    """Isgar paneli. Admin bolsa 3-nji hatar hem gosulya.

    20.11.2026 (Erkin): "ahli zat knopkada bolsun" —
    /stats we /leads komandalary hem duwma owruldi. Olar DINE
    admin uchin ishleyar, sonun uchin dine admine gorkezilya
    (isgar basyp "dine admin uchin" diyen jogaby almaz yaly).
    """
    a, b, c, ph = _ISHGAR_PANEL.get(lang) or _ISHGAR_PANEL["tm"]
    zg = _ZG_DUWME.get(lang) or _ZG_DUWME["tm"]
    setirler = [[KeyboardButton(a), KeyboardButton(zg)],
                [KeyboardButton(b), KeyboardButton(c)]]
    if uid is not None and str(uid) == str(ADMIN_ID):
        setirler.append([KeyboardButton("📊 Hasabat"),
                         KeyboardButton("🟢 Gyzyklanmalar")])
    return ReplyKeyboardMarkup(
        setirler,
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder=ph,
    )


# ============================================================
# 20.11.2026 (Pawel) — TELEGRAMDAN ZAKAZ GOSHMAK
# ------------------------------------------------------------
# Mesele: zakaz dine Notion-yn ozunde el bilen goshulyardy.
# Erkin musderi bilen WhatsApp-da gepleship, son Notion acyp
# gaytadan yazmalydy. Shol artykmac adim sebapli sistema
# 26.08-den bari ulanylmady (bazada 7 setir, hemmesi yatyrylan).
# Indi: /zakaz_gos At | Isleg | Byujet | Telefon | Kanal
# ============================================================
ZAKAZ_GOS_KOMEK = (
    "📝 *Täze zakaz goşmak*\n\n"
    "`/zakaz_gos At | Isleýän maşyny | Býujet | Telefon | Kanal | Bellik`\n\n"
    "Mysal:\n"
    "`/zakaz_gos Merdan | Toyota Camry 2021-2023 | 18000 | "
    "+99365123456 | WhatsApp`\n\n"
    "Diňe *At* hökman, galany islege bagly:\n"
    "`/zakaz_gos Merdan | Camry 2022`\n\n"
    "_Kanal: WhatsApp · Imo · TikTok · Telegram · Instagram · Tanyş_"
)


# ============================================================
# 20.11.2026 (Erkin) — SORAG-JOGAP BILEN ZAKAZ GOSHMAK
# ------------------------------------------------------------
# Erkin: "/zakaz_gos komanda bilen goshmak praktichni dal.
#         Knopka owureli, bot sorag bersin: ilki at, son masyn,
#         son byujet..."
#
# Nahili ishleyar:
#   Panelde "➕ Zakaz goş" duwmesi -> bot adim-adim sorayar:
#     1) at -> 2) masyn -> 3) byujet -> 4) telefon -> 5) kanal
#     -> 6) gorkezip tassyklatyar -> Notion-a yazya
#   Her adimda "⏭ Geç" we "❌ Goýbolsun" duwmesi bar.
#
# Yagday YATDA saklanya (_ZG). Railway tazelense yitya - zyyany
# yok, Erkin taze baslayar. 30 minutdan son ozi ocyar.
# ============================================================
_ZG = {}                     # {uid: {"adim": str, "d": {...}, "wagt": ts}}
_ZG_MOHLET = 30 * 60         # 30 minut

# ⚠️ 20.11.2026 — YAGDAY DISKDE SAKLANYA
# Erkin 2-nji adimde "Forte 2022-2023" yazdy, bot ony MASYN GOZLEGI
# diyip kabul etdi. Sebabi: shol pursatda Railway taze deploy bilen
# TAZEDEN ISHLEDI (her push-da sheyle bolya - her gije hem!) we
# yatdaky _ZG bosady. Bot sorag berenini unutdy.
# Indi: yagday /data papkada yatyar, restart-dan son dowam edyar.
_ZG_FAYL = _DATA_DIR / "zakaz_sorag.json"


def _zg_oka():
    """Bot ishlande diskden okaya (Railway restart-dan son dowam etsin)."""
    global _ZG
    try:
        bary = _json_oka(_ZG_FAYL, {})
        if isinstance(bary, dict):
            _ZG = {int(k): v for k, v in bary.items() if isinstance(v, dict)}
    except Exception as e:
        logger.warning("zakaz sorag yagdayy okalmady: %s", e)
    _zg_arassala()


def _zg_sakla():
    """Her uytgeshmeden son diske yazya."""
    try:
        _json_yaz(_ZG_FAYL, {str(k): v for k, v in _ZG.items()}, indent=1)
    except Exception as e:
        logger.warning("zakaz sorag yagdayy yazylmady: %s", e)

_ZG_ADIMLAR = ["at", "isleg", "byujet", "telefon", "kanal", "bellik"]
_ZG_SORAG = {
    "at":      ("👤 *1/6 · Müşderiniň ady*\n\nAdyny ýaz.\n_Mysal: Merdan_", False),
    "isleg":   ("🚗 *2/6 · Nähili maşyn?*\n\nMarka, model, ýyl.\n"
                "_Mysal: Toyota Camry 2021-2023_", False),
    "byujet":  ("💰 *3/6 · Býujet*\n\nNäçe dollar?\n_Mysal: 18000 ýa 15-20 müň_\n"
                "_Dirhemde aýtsa: 30000 AED_", True),
    "telefon": ("📞 *4/6 · Telefon*\n\n_Mysal: +99365123456_", True),
    "kanal":   ("📥 *5/6 · Zakaz nireden geldi?*", True),
    # 20.11 (Erkin): "belki dushundirmeli zatlar bardyr" — erkin yazgy
    "bellik":  ("📝 *6/6 · Bellik*\n\nGoşmaça düşündiriş barmy?\n"
                "_Mysal: diňe ak reňk · ýanyp-ýanmadygy möhüm däl ·_\n"
                "_tölegi iki bölekde · Aşgabada eltilmeli_", True),
}
_ZG_KANALLAR = ["WhatsApp", "Imo", "TikTok", "Telegram", "Instagram", "Tanyş"]


def _zg_arassala():
    """Konelen yagdaylary ocur."""
    indi = time.time()
    kone = [u for u, v in _ZG.items() if indi - v.get("wagt", 0) > _ZG_MOHLET]
    for u in kone:
        _ZG.pop(u, None)
    return bool(kone)


def _zg_klawiatura(adim):
    setirler = []
    if adim == "kanal":
        hatar = []
        for k in _ZG_KANALLAR:
            hatar.append(InlineKeyboardButton(k, callback_data=f"zg:kanal:{k}"))
            if len(hatar) == 3:
                setirler.append(hatar)
                hatar = []
        if hatar:
            setirler.append(hatar)
    son = []
    if _ZG_SORAG.get(adim, ("", False))[1]:
        son.append(InlineKeyboardButton("⏭ Geç", callback_data="zg:gec"))
    son.append(InlineKeyboardButton("❌ Goýbolsun", callback_data="zg:bes"))
    setirler.append(son)
    return InlineKeyboardMarkup(setirler)


def _zg_jemi(d):
    s = ["📝 *Zakaz taýýar — ýazaýynmy?*", "",
         f"👤 {esc(d.get('at') or '—')}",
         f"🚗 {esc(d.get('isleg') or '—')}",
         f"💰 {esc(d.get('byujet') or '—')}",
         f"📞 {esc(d.get('telefon') or '—')}",
         f"📥 {esc(d.get('kanal') or '—')}"]
    if d.get("bellik"):
        s.append(f"📝 _{esc(d['bellik'])}_")
    return "\n".join(s)


def _zg_tassyk_kb():
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Ýaz", callback_data="zg:yaz"),
        InlineKeyboardButton("❌ Goýbolsun", callback_data="zg:bes"),
    ]])


async def _zg_sora(ugrat, adim):
    """Indiki sorag. ugrat — reply_text funksiyasy."""
    tekst, _ = _ZG_SORAG[adim]
    await ugrat(tekst, parse_mode="Markdown",
                reply_markup=_zg_klawiatura(adim))


async def zg_basla(update, context):
    """Panel duwmesi ya /zakaz_gos — sorag-jogaby bashlayar."""
    uid = update.effective_user.id
    if not _zk_rugsat(uid):
        await update.message.reply_text("⛔ Bu diňe TEK topary üçin.")
        return
    if not _zk_bar():
        await update.message.reply_text(
            "⚙️ Zakaz sistemasy birikdirilmedik (NOTION_TOKEN ýok).")
        return
    _zg_arassala()
    _ZG[uid] = {"adim": "at", "d": {}, "wagt": time.time()}
    _zg_sakla()
    await _zg_sora(update.message.reply_text, "at")


async def _zg_indiki(uid, ugrat):
    """Indiki adima gec ya jemi gorkez."""
    yg = _ZG.get(uid)
    if not yg:
        return
    i = _ZG_ADIMLAR.index(yg["adim"])
    if i + 1 < len(_ZG_ADIMLAR):
        yg["adim"] = _ZG_ADIMLAR[i + 1]
        yg["wagt"] = time.time()
        _zg_sakla()
        await _zg_sora(ugrat, yg["adim"])
    else:
        yg["adim"] = "tassyk"
        yg["wagt"] = time.time()
        _zg_sakla()
        await ugrat(_zg_jemi(yg["d"]), parse_mode="Markdown",
                    reply_markup=_zg_tassyk_kb())


async def zg_tekst(update, context, text):
    """Ulanyjy sorag-jogapda tekst ýazdy."""
    uid = update.effective_user.id
    yg = _ZG.get(uid)
    if not yg or yg["adim"] == "tassyk":
        return
    _cak = 1000 if yg["adim"] == "bellik" else 200
    yg["d"][yg["adim"]] = text.strip()[:_cak]
    _zg_sakla()
    await _zg_indiki(uid, update.message.reply_text)


async def _zg_callback(q, context, d):
    """zg: duwmeleri."""
    uid = q.from_user.id
    yg = _ZG.get(uid)
    if d == "zg:bes":
        _ZG.pop(uid, None)
        _zg_sakla()
        await q.message.reply_text("❌ Goýbolsun edildi.")
        return
    if not yg:
        await q.message.reply_text(
            "⏳ Wagt geçdi. Täzeden başla: ➕ Zakaz goş")
        return
    if d == "zg:gec":
        await _zg_indiki(uid, q.message.reply_text)
        return
    if d.startswith("zg:kanal:"):
        yg["d"]["kanal"] = d.split(":", 2)[2]
        _zg_sakla()
        await _zg_indiki(uid, q.message.reply_text)
        return
    if d == "zg:yaz":
        dd = yg["d"]
        _ZG.pop(uid, None)
        _zg_sakla()
        ok, netije = await ZK.notion_dore(
            dd.get("at", ""), dd.get("isleg", ""), dd.get("byujet", ""),
            dd.get("telefon", ""), dd.get("kanal", ""), dd.get("bellik", ""))
        if not ok:
            await q.message.reply_text(f"⚠️ Goşulmady: {netije}")
            return
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(
            "🔗 Notion-da aç", url=netije)]]) if netije else None
        await q.message.reply_text(
            "✅ *Zakaz goşuldy*\n\n" + _zg_jemi(dd).split("\n", 2)[2]
            + "\n\n_Status: Täze · Sanaw: 📋 Sargytlar_",
            parse_mode="Markdown", reply_markup=kb)
        # 20.11: topara "🆕 TÄZE ZAKAZ" habaryny 15 minut garashman,
        # shol bada ugradya (funksiyanyn ozi gaytalamazlygy barlaya).
        try:
            await _taze_zakaz_habar(context.application)
        except Exception as e:
            logger.error("taze zakaz habar (wizard): %s", e)
        return


async def zakaz_gos_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/zakaz_gos — Notion-da täze zakaz döredýär (diňe işgärler)."""
    uid = update.effective_user.id
    if not _zk_rugsat(uid):
        await update.message.reply_text("⛔ Bu diňe TEK topary üçin.")
        return
    if not _zk_bar():
        await update.message.reply_text(
            "⚙️ Zakaz sistemasy birikdirilmedik (NOTION_TOKEN ýok).")
        return

    setir = " ".join(context.args or []).strip()
    if not setir:
        # 20.11: argumentsiz bolsa SORAG-JOGAP bashlanya (Erkin halady)
        return await zg_basla(update, context)

    b = [x.strip() for x in setir.split("|")]
    at = b[0] if len(b) > 0 else ""
    isleg = b[1] if len(b) > 1 else ""
    byujet = b[2] if len(b) > 2 else ""
    telefon = b[3] if len(b) > 3 else ""
    kanal = b[4] if len(b) > 4 else ""
    bellik = b[5] if len(b) > 5 else ""
    if not at:
        await update.message.reply_text(ZAKAZ_GOS_KOMEK, parse_mode="Markdown")
        return

    _kanallar = {"whatsapp": "WhatsApp", "imo": "Imo", "tiktok": "TikTok",
                 "telegram": "Telegram", "instagram": "Instagram",
                 "tanys": "Tanyş", "tanyş": "Tanyş"}
    if kanal:
        kanal = _kanallar.get(kanal.lower().strip(), kanal)

    ok, netije = await ZK.notion_dore(at, isleg, byujet, telefon, kanal,
                                      bellik)
    if not ok:
        await update.message.reply_text(f"⚠️ Goşulmady: {netije}")
        return

    jogap = ["✅ *Zakaz goşuldy*", f"👤 {esc(at)}"]
    if isleg:
        jogap.append(f"🚗 {esc(isleg)}")
    if byujet:
        jogap.append(f"💰 {esc(byujet)}")
    if telefon:
        jogap.append(f"📞 {esc(telefon)}")
    if kanal:
        jogap.append(f"📥 {esc(kanal)}")
    if bellik:
        jogap.append(f"📝 _{esc(bellik)}_")
    jogap.append("\n_Status: Täze. Sanaw: /sargyt_")
    kb = None
    if netije:
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("🔗 Notion-da aç", url=netije)]])
    await update.message.reply_text("\n".join(jogap),
                                    parse_mode="Markdown", reply_markup=kb)


async def sargyt_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    ESASY KOMANDA — bary bir sozde.

    /sargyt           -> acyk sargytlaryn sanawy
    /sargyt ST-4      -> shol sargydy acya
    /sargyt 4         -> deň (prefiks ozi goshulya)
    /sargyt tazele    -> Notion-dan tazeden okaya

    ⚠️ 24.08: on iki komanda bardy — /zakazlar we /zakaz.
    Erkin: "iki sozi yatda saklamak artykmac".
    Indi birew. Konelerinem ishlap dur (yatda galanlar ucin).
    """
    a = context.args or []
    _tazele = {"tazele", "yenile", "täzele", "ýenile"}
    if a and a[0].lower() not in _tazele:
        return await zakaz_command(update, context)      # bir sargyt
    return await zakazlar_command(update, context)       # sanaw


async def _zk_callback(q, context, d):
    """Zakaz düwmeleri. d — callback_data."""
    uid = q.from_user.id
    if not _zk_rugsat(uid):
        await q.message.reply_text("⛔ Bu diňe TEK topary üçin.")
        return
    if not _zk_bar():
        await q.message.reply_text("⚙️ Zakaz sistemasy birikdirilmedik.")
        return

    zakazlar = await ZK.zakazlary_al()

    # --- jikme-jik ---
    if d.startswith("zk:"):
        z = _zk_tap(zakazlar, d[3:])
        if not z:
            await q.message.reply_text("📭 Zakaz tapylmady.")
            return
        cars = load_cars()
        tapylan = ZK.gabatla(z, cars, _norm, min_bal=3) if db_is_fresh(cars) else []
        await q.message.reply_text(
            ZK.jikme_jik_teksti(z, len(tapylan)),
            parse_mode="Markdown", reply_markup=_zk_duwmeler(z, len(tapylan)))
        return

    # --- auksionlardan gözle ---
    if d.startswith("zkg:"):
        z = _zk_tap(zakazlar, d[4:])
        if not z:
            await q.message.reply_text("📭 Zakaz tapylmady.")
            return
        cars = load_cars()
        if not cars or not db_is_fresh(cars):
            await q.message.reply_text(NOT_READY_MSG, parse_mode="Markdown")
            return
        tapylan, takyk = ZK.gabatla_doly(z, cars, _norm)

        # 24.08 GOSHMACA — "model bar, yone yyly basga"
        # Onki nusga: takyk model tapylmasa gonuden-goni MARKA boyuncha
        # gin sanaw beryardi. Netije: "Camry 2021-2023" zakazyna
        # Hilux/Mirai/Highlander gelyardi - ishgar uchin peydasyz.
        # Emma shol gun 6 sany Camry bardy (2024-2025) we hemmesi
        # byujetden ARZANdy. Ine sholar gorkezilmeli.
        yyl_bellik = ""
        if not takyk:
            baska_yyl = ZK.model_bar_yyl_baska(z, cars, _norm)
            if baska_yyl:
                tapylan = baska_yyl
                takyk = True
                _yy = sorted({int(str(c.get("year"))[:4])
                              for c in baska_yyl if c.get("year")})
                _bahalar = [aed_to_usd(c.get("price")) for c in baska_yyl
                            if c.get("price")]
                _arzan = min(_bahalar) if _bahalar else 0
                _aralyk = (f"{_yy[0]}" if len(_yy) == 1
                           else f"{_yy[0]}-{_yy[-1]}")
                yyl_bellik = (
                    f"\n⚠️ _Zakazdaky ýylda ýok — ýöne şol model_ *{_aralyk}* "
                    f"_ýylda bar_")
                if _arzan:
                    yyl_bellik += f", _iň arzany_ *{_arzan:,} USD*"
                yyl_bellik += "."

        # 24.08 — MARKA BOYUNCHA NETIJE INDI AWTOMAT CHYKMAYA.
        # Sargyt "Mitsubishi L200" (pikap) boldy, bot "Mitsubishi Mirage"
        # (kici sedan) gorkezdi — peydasyz. Emma sargyt dine "Toyota"
        # bolsa marka boyuncha gorkezmek DOGRY. Tapawut: model aydylanmy.
        if not takyk and ZK.model_aydylanmy(z, cars, _norm):
            _n = len(tapylan)
            _dwm = None
            if _n:
                _dwm = InlineKeyboardMarkup([[InlineKeyboardButton(
                    f"Şonda-da görkez — {_n} sany",
                    callback_data=f"zkm:{z['kod']}")]])
            await q.message.reply_text(
                f"📭 `{code_ok(z['kod'])}` — *{esc(z['isleg'])}* "
                f"şu günki auksionlarda ýok.",
                parse_mode="Markdown", reply_markup=_dwm)
            return

        if not tapylan:
            await q.message.reply_text(
                f"📭 `{code_ok(z['kod'])}` — *{esc(z['isleg'])}* üçin "
                f"şu günki auksionlarda gabat gelýän maşyn ýok.",
                parse_mode="Markdown")
            return

        if yyl_bellik:
            bellik = yyl_bellik
        elif takyk:
            bellik = ""
        else:
            bellik = "\n⚠️ _Takyk model tapylmady — diňe marka boýunça._"
        await q.message.reply_text(
            f"🔍 `{code_ok(z['kod'])}` — *{len(tapylan)}* maşyn tapyldy "
            f"(býujet: {ZK._byujet_yaz(z)}){bellik}",
            parse_mode="Markdown")
        await send_batch(q.message, str(uid), tapylan,
                         title=f"zakaz {z['kod']}")

        # kody Notion-a ýazmak üçin düwmeler
        hatar = []
        for c in tapylan[:6]:
            k = get_car_code(c)
            if k:
                hatar.append([InlineKeyboardButton(
                    f"📌 {k} → Notion-a ýaz",
                    callback_data=f"zkk:{z['kod']}:{k}")])
        if hatar:
            await q.message.reply_text(
                "👇 Müşderä hödürlejek maşynyňy saýla — kody Notion-a ýazaryn:",
                reply_markup=InlineKeyboardMarkup(hatar))
        return

    # --- "şonda-da görkez": diňe marka boýunça giň sanaw ---
    if d.startswith("zkm:"):
        z = _zk_tap(zakazlar, d[4:])
        if not z:
            await q.message.reply_text("📭 Sargyt tapylmady.")
            return
        cars = load_cars()
        if not cars or not db_is_fresh(cars):
            await q.message.reply_text(NOT_READY_MSG, parse_mode="Markdown")
            return
        gin = ZK.gabatla(z, cars, _norm, min_bal=2)
        if not gin:
            await q.message.reply_text("📭 Ol marka boýunça-da maşyn ýok.")
            return
        await q.message.reply_text(
            f"🔎 `{code_ok(z['kod'])}` — diňe *marka* boýunça "
            f"*{len(gin)}* maşyn\n"
            f"⚠️ _Model gabat gelenok — müşderä görkezmezden öň seret._",
            parse_mode="Markdown")
        await send_batch(q.message, str(uid), gin, title=f"sargyt {z['kod']}")
        return

    # --- maşyn kodyny Notion-a ýaz ---
    if d.startswith("zkk:"):
        bolek = d[4:].split(":", 1)
        if len(bolek) != 2:
            return
        kod, masyn_kod = bolek
        z = _zk_tap(zakazlar, kod)
        if not z:
            await q.message.reply_text("📭 Zakaz tapylmady.")
            return
        bar = [x.strip() for x in (z.get("masyn_kody") or "").split(",") if x.strip()]
        if masyn_kod not in bar:
            bar.append(masyn_kod)
        ok = await ZK.notion_yaz(z["id"], "Maşyn kody", ", ".join(bar))
        if ok:
            await ZK.notion_yaz(z["id"], "Status", "Tapyldy")
            await q.message.reply_text(
                f"✅ `{code_ok(masyn_kod)}` Notion-a ýazyldy → `{code_ok(kod)}`\n"
                f"Status: *Tapyldy*",
                parse_mode="Markdown")
        elif ok == "meydan_yok":
            # Erkin tablisany sadalashdyranda 'Masyn kody' sutunini pozan
            # bolmagy mumkin. Yalnyshlyk dal - dushnukli aydyas.
            await q.message.reply_text(
                f"ℹ️ Maşyn kody Notion-a ýazylmady — *Maşyn kody* diýen "
                f"sütün tablisada ýok.\n\n"
                f"Saýlanan kod: `{esc(', '.join(bar))}`\n"
                f"_Gerek bolsa Notion-da şol atda tekst sütünini goş._",
                parse_mode="Markdown")
        else:
            await q.message.reply_text("❌ Notion-a ýazyp bolmady. Loga seret.")
        return

    # --- status üýtget ---
    if d.startswith("zks:"):
        bolek = d[4:].split(":", 1)
        if len(bolek) != 2:
            return
        kod, taze = bolek
        z = _zk_tap(zakazlar, kod)
        if not z:
            await q.message.reply_text("📭 Zakaz tapylmady.")
            return
        ok = await ZK.notion_yaz(z["id"], "Status", taze)
        if ok:
            await q.message.reply_text(
                f"✅ `{code_ok(kod)}` → *{esc(taze)}*", parse_mode="Markdown")
        else:
            await q.message.reply_text("❌ Notion-a ýazyp bolmady.")
        return


async def _sargyt_habar_isle(app, hasabat=None):
    """Bir gezek barlap, tapylan masynlar hakda habar iberya.

    ⚠️ 26.08 — AYRY FUNKSIYA EDILDI.
    On bu logika dine 30 minutlyk dowrun ichindedi. Ishlemese
    NAM UCHIN ishlemeyanini gormek MUMKIN DALDI — log Railway-da,
    Erkin bolsa dine "habar gelmedi" goryardi.
    Indi /sargytbarla komandasy shu ayny funksiyany chagyryp,
    her adimin netijesini yazyp beryar.

    hasabat — sanaw berilse, her adim shoňa yazylya.
    """
    def _y(t):
        if hasabat is not None:
            hasabat.append(t)

    if not _zk_bar():
        _y("❌ Sargyt moduly ÖÇÜK (NOTION_TOKEN ýok)")
        return 0
    _y("✅ Sargyt moduly açyk")

    alyjylar = ([ZK.TOPAR_CHAT_ID] if ZK.TOPAR_CHAT_ID
                else sorted(set(ZK.STAFF_IDS) | {str(ADMIN_ID)}))
    _y(f"📬 Alyjylar: {', '.join(alyjylar) if alyjylar else '—'}"
       + ("  _(topar grupbasy)_" if ZK.TOPAR_CHAT_ID else "  _(işgärler)_"))
    if not alyjylar:
        return 0

    cars = load_cars()
    _y(f"📦 Baza: {len(cars)} maşyn  ·  täze: {'hawa' if db_is_fresh(cars) else 'ÝOK'}")
    if not cars or not db_is_fresh(cars):
        _y("❌ Baza şu günki däl — habar iberilmeýär")
        return 0

    try:
        zakazlar = await ZK.zakazlary_al(mejbury=True)
    except Exception as e:
        _y(f"❌ Notion okalmady: {esc(str(e)[:80])}")
        return 0
    _y(f"📋 Notion-da {len(zakazlar)} sargyt")

    ugradyldy = 0
    for z in zakazlar:
        if z["status"] not in ("Täze", "Gözlenýär"):
            _y(f"   ⏭ `{z['kod']}` {esc(z['isleg'][:22])} — status «{esc(z['status'])}»")
            continue
        # AWTOMAT habar diňe TAKYK gabatlamada — ýogsa
        # "Nissan" zakazy her gün 40 maşyn spam eder
        tapylan = ZK.gabatla(z, cars, _norm, min_bal=3)
        gorlen = ZK._habar_berlen.setdefault(z["kod"], set())
        taze = [c for c in tapylan
                if get_car_code(c) and get_car_code(c) not in gorlen]
        _y(f"   • `{z['kod']}` {esc(z['isleg'][:22])} — "
           f"tapylan {len(tapylan)}, täze {len(taze)}")
        if not taze:
            continue
        for c in taze:
            gorlen.add(get_car_code(c))

        # 29.09: kod sanawy aýryldy — ýerine DÜWME.
        # Kodlar faýlda saklanýar, düwmä diňe sargyt kody ýazylýar.
        _sargyt_sonky[z["kod"]] = [get_car_code(c) for c in taze]
        _sargyt_sonky_yaz()
        _tekst = (f"🔔 *SARGYT ÜÇIN MAŞYN TAPYLDY*\n\n"
                  f"`{z['kod']}` — {esc(z['at'])}\n"
                  f"🚗 {esc(z['isleg'])}\n"
                  f"💰 {ZK._byujet_yaz(z)}\n\n"
                  f"✅ *{len(taze)}* täze maşyn tapyldy")
        _kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(f"🚗 Şu {len(taze)} maşyny görkez",
                                  callback_data=f"sar:{z['kod']}")],
            [InlineKeyboardButton("🔎 Ähli gabat gelýänler",
                                  callback_data=f"zkg:{z['kod']}")],
        ])
        for _al in alyjylar:
            try:
                await app.bot.send_message(chat_id=int(_al), text=_tekst,
                                           parse_mode="Markdown",
                                           reply_markup=_kb)
                ugradyldy += 1
            except Exception as e:
                logger.error("sargyt habar (%s): %s", _al, e)
                _y(f"      ❌ {_al}: {esc(str(e)[:60])}")
        ZK._hb_yaz()
        await asyncio.sleep(1)
    _y(f"📨 Jemi {ugradyldy} habar iberildi")
    return ugradyldy


# =====================================================================
#  TAZE ZAKAZ HABARY  (20.11.2026)
# =====================================================================
#  ON NAHILIDI:
#    Her 30 minutda bot ACHYK sargytlaryn hemmesini auksion bazasy
#    bilen deneshdirip, taze gabatlama tapsa "🔔 SARGYT UCIN MASYN
#    TAPYLDY" habaryny ugradyardy.
#
#  NAM UCHIN AYRYLDY (Erkin, 20.11):
#    "her zakaz un seyle masyn tapyldy dp habar gelse, zakaz 10-20
#     yetse beter kop habar gelyar we unsuni bolyar."
#    10 sargyt x gunde 5 katalog = gunde onlarca habar. Peydaly
#    habar spam-yn ichinde yitya.
#
#  INDI NAHILI:
#    1. Habar DINE TAZE ZAKAZ goshulanda gelya (gunde 1-3 gezek).
#    2. Masyn gozlemek EL BILEN: sargyt kartyndaky
#       "🔎 AUKSIONLARDAN GÖZLE" duwmesi (callback zkg:<kod>).
#       Ol hemishe SHU GUNKI bazadan gozleya - gijigen habar yok.
#    3. /sargytbarla komandasy (dine admin) onki awtomat logikany
#       el bilen ishledip bilya - diagnostika uchin galdyryldy.
# =====================================================================

_TZ_FAYL = _DATA_DIR / "zakaz_gorlen.json"
_tz_gorlen = set()          # {sargyt kody} - habary ugradylanlar


def _tz_oka():
    """Railway her push-da tazeden bashlaya - sanaw fayldan dikeldilya."""
    global _tz_gorlen
    try:
        d = json.loads(_TZ_FAYL.read_text(encoding="utf-8"))
        _tz_gorlen = set(d.get("kodlar") or [])
        logger.info("zakaz_gorlen: %d kod okaldy", len(_tz_gorlen))
        return True
    except Exception:
        _tz_gorlen = set()
        return False


def _tz_yaz():
    try:
        _TZ_FAYL.write_text(json.dumps(
            {"wagt": datetime.now().isoformat(),
             "kodlar": sorted(_tz_gorlen)}, ensure_ascii=False),
            encoding="utf-8")
    except Exception as e:
        logger.error("_tz_yaz: %s", e)


def _tz_duwmeler(kod):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔎 AUKSIONLARDAN GÖZLE",
                              callback_data=f"zkg:{kod}")],
        [InlineKeyboardButton("📋 Sargyt kartyny aç",
                              callback_data=f"zk:{kod}")],
    ])


async def _taze_zakaz_habar(app, hasabat=None):
    """Notion-da TAZE sargyt peyda bolsa topara habar berya.
    Masyn gozlemeya - dine 'taze zakaz geldi' diyip aydya."""
    def _y(t):
        if hasabat is not None:
            hasabat.append(t)

    if not _zk_bar():
        _y("❌ Sargyt moduly ÖÇÜK (NOTION_TOKEN ýok)")
        return 0
    _y("✅ Sargyt moduly açyk")

    alyjylar = ([ZK.TOPAR_CHAT_ID] if ZK.TOPAR_CHAT_ID
                else sorted(set(ZK.STAFF_IDS) | {str(ADMIN_ID)}))
    if not alyjylar:
        _y("❌ Alyjy ýok")
        return 0

    try:
        zakazlar = await ZK.zakazlary_al(mejbury=True)
    except Exception as e:
        _y(f"❌ Notion okalmady: {esc(str(e)[:80])}")
        return 0
    _y(f"📋 Notion-da {len(zakazlar)} sargyt")

    # ILKINJI GEZEK: fayl yok bolsa HIC HABAR UGRATMA, dine belle.
    # Yogsa deploy edilen badyna 20 sany "taze zakaz" habary gider.
    if not _TZ_FAYL.exists():
        for z in zakazlar:
            _tz_gorlen.add(z["kod"])
        _tz_yaz()
        _y(f"ℹ️ Ilkinji gezek — {len(zakazlar)} sargyt bellendi, habar ýok")
        return 0

    taze = [z for z in zakazlar if z["kod"] not in _tz_gorlen]
    _y(f"🆕 Täze sargyt: {len(taze)}")
    if not taze:
        return 0

    ugradyldy = 0
    for z in taze:
        setirler = ["🆕 *TÄZE ZAKAZ*", "", ZK._kart(z)]
        if z.get("telefon"):
            setirler.append(f"📞 {esc(z['telefon'])}")
        if z.get("kanal"):
            setirler.append(f"📥 {esc(z['kanal'])}")
        if z.get("bellik"):
            setirler.append(f"📝 _{esc(z['bellik'])}_")
        _tekst = "\n".join(setirler)
        _kb = _tz_duwmeler(z["kod"])
        _gitdi = False
        for _al in alyjylar:
            try:
                await app.bot.send_message(chat_id=int(_al), text=_tekst,
                                           parse_mode="Markdown",
                                           reply_markup=_kb)
                ugradyldy += 1
                _gitdi = True
            except Exception as e:
                logger.error("taze zakaz habar (%s): %s", _al, e)
                _y(f"   ❌ {_al}: {esc(str(e)[:60])}")
        # Habar gitmedik bolsa belleme - indiki gezek gaytalap synansyn
        if _gitdi:
            _tz_gorlen.add(z["kod"])
        await asyncio.sleep(1)
    _tz_yaz()
    _y(f"📨 Jemi {ugradyldy} habar iberildi")
    return ugradyldy


async def zakaz_gozegcilik(app):
    """AWTOMAT: her 15 minutda Notion-da TÄZE sargyt bar bolsa
    topara habar berýär. Maşyn gözlemek — el bilen, düwme arkaly."""
    await asyncio.sleep(120)
    _tz_oka()
    while True:
        try:
            # 20.09: gije habar ugradylmaýar - 08:45-den soň.
            if habar_wagtymy():
                await _taze_zakaz_habar(app)
        except Exception as e:
            logger.error("zakaz_gozegcilik: %s", e)
        await asyncio.sleep(900)   # 15 minutda bir


async def sargytbarla_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/sargytbarla — awtomat habar ulgamyny HÄZIR işledýär we
    her ädimiň netijesini görkezýär. Diňe admin."""
    if update.effective_user.id != ADMIN_ID:
        return
    hasabat = ["*1) Täze zakaz habary (awtomat)*"]
    try:
        await _taze_zakaz_habar(context.application, hasabat)
    except Exception as e:
        hasabat.append(f"❌ ÝALŇYŞLYK: {esc(str(e)[:120])}")
        logger.exception("sargytbarla/taze")
    hasabat.append("\n*2) Maşyn gabatlama (indi awtomat DÄL)*")
    try:
        await _sargyt_habar_isle(context.application, hasabat)
    except Exception as e:
        hasabat.append(f"❌ ÝALŇYŞLYK: {esc(str(e)[:120])}")
        logger.exception("sargytbarla/gabat")
    await update.message.reply_text(
        "🔍 *SARGYT HABAR BARLAGY*\n\n" + "\n".join(hasabat),
        parse_mode="Markdown")


async def checkalerts_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Manual alert barlag + debug maglumat"""
    uid = str(update.effective_user.id)
    cars = load_cars()
    y = load_yatlatmas()
    my = y.get(uid, [])
    sent = load_sent()
    today = get_today()

    txt = "🔍 *Alert debug:*\n\n"
    txt += f"📅 Bugün: `{today}`\n"
    txt += f"📦 DB: {len(cars)} maşyn\n"
    txt += f"✅ DB täze: {db_is_fresh(cars)}\n"
    txt += f"💾 Alert fayly: `{ALERTS_FILE}`\n"
    txt += f"🔔 Meniň ýatlatmalarym: {len(my)}\n"
    if my:
        for a in my:
            matches = [c for c in cars if a.upper() in f"{c.get('brand','')} {c.get('model','')}".upper()]
            key = f"{uid}|{a.upper()}|{today}"
            was_sent = "iberildi" if sent.get(key) else "iberilmedi"
            txt += f"   • {a}: {len(matches)} maşyn ({was_sent})\n"
    await update.message.reply_text(txt, parse_mode="Markdown")

    # Hakyky barlag isle
    await check_alerts(context.bot)


# ============================================================
# HABAR
# ============================================================
AUCTIONS = {
    "fadak": "Fadak Cars Auction",
    "marhaba": "Marhaba Auctions",
    "nojoom": "Nojoom Cars Auction",
    "nca": "Nojoom Cars Auction",
    "qaryah": "Al Qaryah Auctions",
    "west": "West Cars Auctions",
    "gulf": "Gulf Cars Auction",
    "burj": "Burj Khaibar Cars Auction",
    "khaibar": "Burj Khaibar Cars Auction",
    "nukhbah": "Al Nukhbah Cars Auction",
    "bashayera": "Al Bashayera Auction",
    "khat": "KHAT AL JAZEERA CARS AUCTION",
    "haji": "HAJI MOHD Cars Auctions",
    "buraq": "Al Buraq Cars Auction",
}


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # ============================================================
    # 19.11.2026 (Pawel) — "AttributeError: 'NoneType' has no 'text'"
    # ------------------------------------------------------------
    # Telegram hemme tekst habaryny "update.message" diyip ibermeya:
    #   - habar DUZEDILENDE -> update.edited_message doldurylya,
    #                          update.message = None
    #   - KANALA yazylanda  -> update.channel_post, message = None
    # Kod "update.message.text" diyip okayardy -> bot yykylyardy we
    # Erkine "Botda yalnyslyk" traceback-y gidyardi (19.11, 23:53).
    #
    # Indi 2 gorag bar:
    #   1) main()-de TypeHandler duzedilen/kanal habarlaryny asla
    #      goybermeya (ahli handler ucin, komandalar hem),
    #   2) shu yerde-de barlanya - gorag gosha bolsun.
    # ============================================================
    # Asakdaky kod "update.message" ulanya - sonun ucin edil shony
    # barlayas (effective_message dal): None bolsa dymyp cykyas.
    msg = update.message
    if msg is None or not (msg.text or "").strip():
        return
    text = msg.text.strip()

    # --- ISHGAR DUWMELERI (24.08) ---
    # Panel duwmesine basylanda Telegram adaty TEKST iberya.
    # Shol tekstleri masyn gozlegine gecirmeli DAL — ilki shu barlag.
    if text in ISHGAR_DUWME and _zk_rugsat(update.effective_user.id):
        if _ZG.pop(update.effective_user.id, None):
            _zg_sakla()                           # sorag-jogap bes edilyar
        isi = ISHGAR_DUWME[text]
        if isi == "zakaz_gos":
            return await zg_basla(update, context)
        if isi == "hasabat":
            return await stats_command(update, context)
        if isi == "leads":
            context.args = []
            return await leads_command(update, context)
        if isi == "bugun":
            return await today_command(update, context)
        context.args = ["tazele"] if isi == "tazele" else []
        return await sargyt_command(update, context)

    # 20.11.2026: zakaz sorag-jogaby acyk bolsa - tekst shona gidya,
    # masyn gozlegine DAL. (Panel duwmeleri yokarda alynya.)
    if update.effective_user.id in _ZG:
        if _zg_arassala():
            _zg_sakla()
        if update.effective_user.id in _ZG:
            return await zg_tekst(update, context, text)

    tl = text.lower()
    tu = text.upper()
    track_user(update, text)
    uid_i = update.effective_user.id
    lang = lang_of(uid_i)
    cars = load_cars()

    # 23.09: dil/ýurt saýlanmadyk bolsa ilki şolar soralýar
    if user_lang(uid_i) is None:
        await update.message.reply_text(T(DEFAULT_LANG, "choose_lang"),
                                        parse_mode="Markdown", reply_markup=dil_duwmeler())
        return
    if user_country(uid_i) is None:
        await update.message.reply_text(T(lang, "choose_country"),
                                        parse_mode="Markdown", reply_markup=yurt_duwmeler(lang))
        return

    # Arka planda alertleri barla (blokirlemeya)
    try:
        asyncio.create_task(check_alerts(context.bot))
    except Exception as e:
        logger.error(f"alert task: {e}")

    fresh = db_is_fresh(cars)

    # ============================================================
    # KOD boýunça gözleg — SENE BARLAGYNDAN ÖŇ
    # ------------------------------------------------------------
    # Sebäp (Erkin, 15.08): TikTok-a goýlan kart bir günlük däl.
    # Müşderi ertesi gün kody ýazsa "maglumat taýýar däl" görse —
    # reklama puly ýanýar. Kod HEMIŞE jogap bermeli.
    # ============================================================
    mcode = re.search(r'\b(\d{4})\s*[-–—/]\s*(\d{1,3})\b', tu)
    if mcode:
        want = f"{mcode.group(1)}-{int(mcode.group(2)):03d}"
        # ⚠️ KOD gözlegi ÝYL SÜZGÜJINE BAGLY DÄL — TikTok-dan gelen adam
        #    kody ýazsa hemişe jogap almaly.
        hit = [c for c in cars if str(c.get("code", "")).upper() == want]
        if hit:
            if fresh:
                await update.message.reply_text(
                    T(lang, "code_found", code=esc(want)), parse_mode="Markdown")
            else:
                d = str(hit[0].get("date", ""))
                ds = f"{d[6:8]}.{d[4:6]}" if len(d) == 8 else d
                await update.message.reply_text(
                    T(lang, "code_old", code=esc(want), d=ds), parse_mode="Markdown")
            for car in hit:
                await send_car_with_photo(update, car, lang=lang)
            log_search(want, "found", None, len(hit))
            return
        log_search(want, "none")
        await update.message.reply_text(
            T(lang, "code_none", code=esc(want)),
            parse_mode="Markdown", reply_markup=contact_keyboard())
        return

    if not fresh:
        await update.message.reply_text(T(lang, "not_ready"), parse_mode="Markdown", reply_markup=contact_keyboard())
        return

    # 23.09: ulanyjynyň ýyl saýlawy
    cars = suzgucle(cars, uid_i)

    for key, aname in AUCTIONS.items():
        if key in tl:
            ac = [c for c in cars if aname.upper() in c.get("auction", "").upper()]
            if not ac:
                await update.message.reply_text(T(lang, "auction_none", a=esc(aname)))
                return
            await update.message.reply_text(
                T(lang, "auction_found", a=esc(aname), n=len(ac), w=w_car(lang, len(ac))),
                parse_mode="Markdown")
            log_search(text, "found", None, len(ac))
            await send_batch(update.message, str(update.effective_user.id),
                             ac, title=aname, lang=lang)
            return

    found = [c for c in cars if tu in f"{c.get('brand','')} {c.get('model','')}".upper()]

    # ============================================================
    # 30.09.2026 — "ÝYL SÜZGÜJI ÝUWDUP GOÝBERDIMI?"  (Erkin tapdy)
    # ------------------------------------------------------------
    # Erkin: "Lexus es 350 diýip ýazamda başga-başga maşynlar çykýar."
    #
    # Hakyky sebäbi: bazada 4 sany Lexus Es 350 BAR —
    #   2018, 2013, 2009, 2007.
    # Erkiniň ýurdy Türkmenistan -> süzgüç 2021+ -> DÖRDÜSI-DE
    # aýrylýar -> gönümel gözleg boş -> fuzzy işe girip diňe
    # "lexus" sözüni tapýar -> ÄHLI Lexus gelýär (LX 700H, RX...).
    #
    # Müşderi üçin bu iň erbet ýagdaý: ol "ýok" diýen jogap hem
    # alanok, ýalňyş maşyn alýar we bot bozuk diýip pikir edýär.
    #
    # Indi: süzgüçsiz hem barlaýarys. Maşyn BAR bolsa — aýdýarys
    # näçe sanydygyny we haýsy ýyllardygyny, düwme bilen süzgüji
    # aýryp bolýar. Fuzzy-a asla ýetmeýär.
    # ============================================================
    if not found and user_min_year(uid_i):
        _son_gozleg[str(uid_i)] = text
        _suzgucsiz = [c for c in load_cars()
                      if str(c.get("date")) == get_today()
                      and tu in f"{c.get('brand','')} {c.get('model','')}".upper()]
        if _suzgucsiz:
            _yyllar = sorted({int(c.get("year") or 0) for c in _suzgucsiz}, reverse=True)
            _ys = ", ".join(str(y) for y in _yyllar[:6])
            log_search(text, "none")
            await update.message.reply_text(
                T(lang, "found_but_year", q=esc(text), n=len(_suzgucsiz),
                  y=user_min_year(uid_i), ys=esc(_ys)),
                parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(
                    T(lang, "show_all_years_btn"), callback_data="yylq:0")]]))
            return

    # --- Göni tapylmasa: ýalňyş/türkmençe/rusça ýazgy bolmagy mümkin ---
    fuzzy_word = None
    if not found:
        fuzzy_word, found = fuzzy_find(text, cars)

    if not found:
        log_search(text, "none")
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton(T(lang, "alert_btn", q=text[:30]),
                                 callback_data=cb_data("alert:", text))
        ]])
        _my = user_min_year(uid_i)
        _t = (T(lang, "not_found_year", q=esc(text), y=_my) if _my
              else T(lang, "not_found", q=esc(text)))
        await update.message.reply_text(_t, parse_mode="Markdown", reply_markup=kb)
        return

    log_search(text, "fuzzy" if fuzzy_word else "found", fuzzy_word, len(found))

    if fuzzy_word:
        # ⚠️ 30.09.2026 — DOLY DAL GABAT GELME ACYK AYDYLYA.
        #   "Lexus es 350" -> fuzzy dine "lexus" tapya -> 35 Lexus
        #   gelyardi we bot "Lexus diyip dusundim" diyyardi. Musderi
        #   bolsa ES 350 sorapdy. Indi: "ES 350 tapylmady, Lexus
        #   boyunca sular bar" diyip DOGRUSY aydylya.
        _sorag_bolek = set(_norm(text).split())
        _tapylan_bolek = set(_norm(fuzzy_word).split())
        if _sorag_bolek - _tapylan_bolek:
            _habar = T(lang, "found_partial", q=esc(text),
                       s=esc(fuzzy_word.title()), n=len(found),
                       w=w_car(lang, len(found)))
        else:
            _habar = T(lang, "found_fuzzy", s=esc(fuzzy_word.title()),
                       n=len(found), w=w_car(lang, len(found)))
        await update.message.reply_text(_habar, parse_mode="Markdown")
    else:
        await update.message.reply_text(
            T(lang, "found", q=esc(text), n=len(found), w=w_car(lang, len(found))),
            parse_mode="Markdown")

    await send_batch(update.message, str(update.effective_user.id),
                     found, title=text, lang=lang)


# ============================================================
# YALNYSHLYK TUTUJY
# ============================================================
# --- tor yalnyshlyklaryny sanamak (22.11.2026) ---
_TOR_PENJIRE = 300      # 5 minut
_TOR_CAK     = 10       # shondan kop bolsa - hakyky kesilme
_TOR_DYMMA   = 3600     # habardan son 1 sagat gaytalanmaya
_tor_wagtlar = []
_tor_sonky_habar = 0.0


def _tor_yalnysh_belle(context):
    """Tor yalnyshlygyny bellya. Kop gaytalansa admine 1 setir yazya."""
    global _tor_sonky_habar
    indi = time.time()
    _tor_wagtlar.append(indi)
    while _tor_wagtlar and indi - _tor_wagtlar[0] > _TOR_PENJIRE:
        _tor_wagtlar.pop(0)
    if len(_tor_wagtlar) < _TOR_CAK:
        return
    if indi - _tor_sonky_habar < _TOR_DYMMA:
        return
    _tor_sonky_habar = indi
    n = len(_tor_wagtlar)
    _tor_wagtlar.clear()

    async def _habar():
        try:
            await context.bot.send_message(
                ADMIN_ID,
                "📡 *Aragatnaşyk durnuksyz*\n\n"
                f"Soňky 5 minutda {n} gezek Telegram serwerine ýetip bolmady.\n"
                "Bot özi gaýtadan birigýär — kod ýalňyşlygy däl.\n\n"
                "_Dowam etse Railway-y bir gezek täzeden işletmeli._",
                parse_mode="Markdown")
        except Exception:
            pass
    try:
        asyncio.create_task(_habar())
    except Exception:
        pass


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    """
    ⚠️ 24.08 SAPAGY — NAM UCHIN BU GEREK:
    Erkin "Auksionlardan gozle" duwmesine basdy — HIC HILI REAKSIYA
    BOLMADY. Sebabi kodda kici yalnyshlyk bardy (KeyError: 'byujet'),
    yone botda yalnyshlyk tutujy YOKDY. Telegram logda
    "No error handlers are registered" diyip yazdy we bot DYMDY.

    Ishgar uchin bu in erbet yagday: duwma basyan, hic zat bolonok,
    name uchindigi belli dal. Sebabini tapmak uchin Railway logyna
    girmeli bolyar.

    Indi: islendik yalnyshlykda ulanyja gysga habar iberilya,
    admine bolsa doly sebabi. Bot yene ishlap dur.
    """
    import traceback
    e = context.error

    # 03.09.2026: "Query is too old" — musderi kone duwma basdy, zyyansyz.
    # Admin topara traceback iberilmez, ulanyja-da yalnyshlyk yazylmaz.
    if "query is too old" in str(e).lower():
        logger.info("Kone callback (zyyansyz): %s", e)
        return

    # ------------------------------------------------------------------
    # TOR YALNYSHLYKLARY (NetworkError / TimedOut / ConnectError)
    # ------------------------------------------------------------------
    # 20.09.2026: "NetworkError: Bad Gateway" gije 05:12-de Erkine geldi.
    #   Shonda "update yok bolsa dymmaly" diyen duzgun goyuldy.
    # 22.11.2026: YETERLIK BOLMADY. Erkine ýene uly traceback geldi
    #   ("httpx.ConnectError"). Sebabi: ulanyjy duwma basanda, bot
    #   JOGAP IBERJEK bolanda tor uzulse, update BAR bolyar - shonun
    #   uchin yokarky duzgun ishlemedi.
    #
    # Hakykat: tor yalnyshlygy KOD YALNYSHLYGY DAL. Bot ozi gaytadan
    # birikya, dyzedilmeli zat yok. Traceback ugratmagyn peydasy yok -
    # ustesine shol pursatda tor yokka ol habaryn ozi hem gitmeya.
    #
    # Indi: hemishe dymylya. YONE sanalya - eger 5 minudyn ichinde
    # 10-dan kop bolsa, bu eyyam hakyky kesilme - admine BIR gysga
    # setir ugradylya (traceback dal), sonra 1 sagat gaytalanmaya.
    from telegram.error import NetworkError, TimedOut
    if isinstance(e, (NetworkError, TimedOut)):
        logger.warning("Wagtlayyn tor yalnyshlygy (zyyansyz): %s", e)
        _tor_yalnysh_belle(context)
        return

    logger.error("Tutulmadyk yalnyshlyk: %s", e, exc_info=e)

    # 1) Ulanyja — gysga we dushnukli
    try:
        ch = None
        if isinstance(update, Update):
            if update.callback_query:
                ch = update.callback_query.message
            elif update.message:
                ch = update.message
        if ch:
            try:
                _el = lang_of(ch.chat_id)
            except Exception:
                _el = DEFAULT_LANG
            await ch.reply_text(T(_el, "err_generic"), parse_mode="Markdown")
    except Exception:
        pass

    # 2) Admine — doly sebabi (sebabini gozlap yormeli bolmasyn)
    try:
        nire = ""
        if isinstance(update, Update):
            if update.callback_query:
                nire = f"düwme: `{update.callback_query.data}`"
            elif update.message and update.message.text:
                nire = f"habar: `{update.message.text[:60]}`"
        tb = "".join(traceback.format_exception(
            type(e), e, e.__traceback__))[-1200:]
        await context.bot.send_message(
            ADMIN_ID,
            f"🐞 *Botda ýalňyşlyk*\n{nire}\n\n```\n{tb}\n```",
            parse_mode="Markdown")
    except Exception:
        pass


# ============================================================
# CALLBACK
# ============================================================
# ============================================================
# GYZYKLANMA (LEAD) — 14.11.2026 Pawel
# ============================================================
def _lead_yaz(user, car):
    """Gyzyklanmany leads.json-a yazya. Yalnys bolsa — dymyp gecya."""
    try:
        bary = _json_oka(LEADS_FILE, [])
        if not isinstance(bary, list):
            bary = []
        indi = datetime.now(DUBAI_TZ)
        bary.append({
            "ts": indi.strftime("%Y-%m-%d %H:%M"),
            "date": indi.strftime("%Y%m%d"),
            "uid": user.id,
            "name": (user.full_name or "")[:60],
            "username": user.username or "",
            "country": user_country(user.id) or "",
            "code": get_car_code(car),
            "car": f"{car.get('year','')} {car.get('brand','')} {car.get('model','')}".strip(),
            "auction": car.get("auction", ""),
            "price": car.get("price", 0),
        })
        # fayl ulalmasyn: sonky 2000 yazgy yeterlik
        if len(bary) > 2000:
            bary = bary[-2000:]
        _yedekle(LEADS_FILE)
        _json_yaz(LEADS_FILE, bary, indent=1)
        return len(bary)
    except Exception as e:
        logger.error(f"lead yazylmady: {e}")
        return 0


def _lead_admin_tekst(user, car, kod, acdy=False):
    """Erkine gidyan habaryn teksti. Ikisinde-de (callback we web) bir."""
    _yurt = _wa_nireden(user.id, "tm")
    _usd = aed_to_usd(car.get("price", 0)) if car.get("price") else 0
    _kim = esc(user.full_name or "?")
    if user.username:
        _kim += f" (@{esc(user.username)})"
    t = (
        f"\U0001F7E2 *GYZYKLANMA*\n\n"
        f"\U0001F194 `{esc(kod)}`\n"
        f"\U0001F697 {esc(car.get('year',''))} {esc(car.get('brand',''))} "
        f"{esc(car.get('model',''))}\n"
        f"\U0001F3E2 {esc(auksion_ady_yer(car))}\n"
    )
    if _usd:
        t += f"\U0001F4B0 {_usd:,} USD ({car.get('price',0)} AED)\n"
    t += f"\n\U0001F464 {_kim}\n"
    if _yurt:
        t += f"{esc(_yurt)}\n"
    t += f"\U0001F550 {datetime.now(DUBAI_TZ).strftime('%H:%M')}\n\n"
    t += ("_Musderi WhatsApp-a gecdi — hazir saňa yazar. Gunun jemi: /leads_"
          if acdy else
          "_Musderi WhatsApp duwmesini gordi. Gunun jemi: /leads_")
    return t


def _lead_imza(kod, uid):
    """Salgynyn bizinkidigini barlamak ucin gysga imza (6 harp).

    Munsuz biri salgyny bilse, galp "gyzyklanma" ugradyp bilerdi.
    Acar hokmunde bot tokeni ulanylya - ol dine serwerde bar.
    """
    h = hashlib.sha256(f"{kod}|{uid}|{TOKEN}".encode("utf-8")).hexdigest()
    return h[:6]


# Gaytalama goragy: ayny adam ayny masyna 90 sekuntda 1 gezek.
_lead_sonky = {}


def _lead_gaytalandy(kod, uid):
    indi = time.time()
    acar = (kod, uid)
    on = _lead_sonky.get(acar, 0)
    _lead_sonky[acar] = indi
    if len(_lead_sonky) > 5000:
        for k, v in list(_lead_sonky.items()):
            if indi - v > 3600:
                _lead_sonky.pop(k, None)
    return (indi - on) < 90


class _WebUser:
    """users.json-dan ýasalan ýönekeý ulanyjy (telegram User däl)."""

    def __init__(self, uid):
        self.id = uid
        try:
            u = load_users().get(str(uid), {})
        except Exception:
            u = {}
        self.full_name = (u.get("name") or "").strip() or f"ID {uid}"
        self.username = (u.get("username") or "").strip()


def _tg_ugrat(chat_id, text):
    """Telegram-a gönümel habar (web sapagyndan — async däl)."""
    import urllib.request
    data = json.dumps({"chat_id": chat_id, "text": text,
                       "parse_mode": "Markdown"}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data=data, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=12).read()


def _web_lead(kod, uid, imza=""):
    """Lead yazya + Erkine habar berya. WhatsApp salgysyny gaytarya.

    Imza yalnys bolsa - WhatsApp yene-de acylya (musderi zyyan gormeya),
    yone lead yazylmaya we habar gitmeya.
    """
    car = None
    try:
        for c in load_cars():
            if get_car_code(c) == kod:
                car = c
                break
    except Exception as e:
        logger.error(f"web lead: baza okalmady: {e}")
    if not car:
        return TEKWAY_WHATSAPP
    _dogry = bool(uid) and imza == _lead_imza(kod, uid)
    if not _dogry or _lead_gaytalandy(kod, uid):
        try:
            lang = user_lang(uid) if uid else DEFAULT_LANG
        except Exception:
            lang = DEFAULT_LANG
        return ("https://api.whatsapp.com/send/?phone=971522371195&text="
                + quote(wa_text_for_car(car, lang, uid=uid or None)))
    user = _WebUser(uid)
    try:
        _lead_yaz(user, car)
    except Exception as e:
        logger.error(f"web lead yazylmady: {e}")
    try:
        _tg_ugrat(ADMIN_ID, _lead_admin_tekst(user, car, kod, acdy=True))
    except Exception as e:
        logger.error(f"web lead habary gitmedi: {e}")
    try:
        lang = user_lang(uid) if uid else DEFAULT_LANG
    except Exception:
        lang = DEFAULT_LANG
    return ("https://api.whatsapp.com/send/?phone=971522371195&text="
            + quote(wa_text_for_car(car, lang, uid=uid or None)))


def _web_server_baslat():
    """Kicijik HTTP serwer (stdlib — goshmaca kitaphana gerek dal)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse, parse_qs

    class _H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            pr = urlparse(self.path)
            if pr.path.startswith("/l/"):
                kod = pr.path[3:].strip("/")
                qs = parse_qs(pr.query)
                try:
                    uid = int(qs.get("u", ["0"])[0])
                except (ValueError, TypeError):
                    uid = 0
                imza = (qs.get("s", [""])[0] or "")[:16]
                try:
                    yer = _web_lead(kod, uid, imza)
                except Exception as e:
                    logger.error(f"web lead yalnys: {e}")
                    yer = TEKWAY_WHATSAPP
                self.send_response(302)
                self.send_header("Location", yer)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"TEK AUTO MARKET bot OK")

    try:
        srv = ThreadingHTTPServer(("0.0.0.0", WEB_PORT), _H)
    except Exception as e:
        logger.error(f"web serwer achylmady: {e}")
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"\U0001F310 Web serwer: port {WEB_PORT} | PUBLIC_URL="
          + (PUBLIC_URL or "YOK (gonumel WhatsApp duwmesi)"))


async def _lead_callback(q, context, d):
    """Musderi "Su masyny gyzyklanyan" duwmesine basdy."""
    kod = d[5:]
    user = q.from_user
    lang = user_lang(user.id)
    car = None
    try:
        for c in load_cars():
            if get_car_code(c) == kod:
                car = c
                break
    except Exception as e:
        logger.error(f"lead: baza okalmady: {e}")

    if not car:
        await q.message.reply_text(
            T(lang, "lead_gone"),
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(T(lang, "batch_wa"), url=TEKWAY_WHATSAPP)]]))
        return

    # 1) yazga al
    _lead_yaz(user, car)

    # 2) Erkine habar
    try:
        _txt = _lead_admin_tekst(user, car, kod)
        await context.bot.send_message(ADMIN_ID, _txt, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"lead habary gitmedi: {e}")

    # 3) musderia WhatsApp duwmesi
    await q.message.reply_text(
        T(lang, "lead_ok"),
        reply_markup=wa_keyboard_for_car(car, lang, uid=user.id))


async def leads_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/leads — shu gunki gyzyklanmalar (dine admin)."""
    if update.effective_user.id != ADMIN_ID:
        return
    bary = _json_oka(LEADS_FILE, [])
    if not isinstance(bary, list):
        bary = []
    arg = (context.args[0] if context.args else "").strip()
    gun = datetime.now(DUBAI_TZ).strftime("%Y%m%d")
    if arg in ("hemmesi", "all"):
        sel, bas = bary[-40:], "SONKY 40 GYZYKLANMA"
    else:
        sel = [x for x in bary if x.get("date") == gun]
        bas = f"ŞU GÜNKI GYZYKLANMALAR ({gun[6:8]}.{gun[4:6]})"
    if not sel:
        await update.message.reply_text(
            "📭 Şu gün gyzyklanma ýok.\n\nHemmesi: `/leads hemmesi`",
            parse_mode="Markdown")
        return
    txt = f"🟢 *{bas}* — {len(sel)} sany\n\n"
    for x in sel[-30:]:
        txt += (f"`{esc(str(x.get('code','')))}` {esc(str(x.get('car','')))}\n"
                f"   👤 {esc(str(x.get('name','')))} · {x.get('ts','')[-5:]}\n")
    _masyn = {}
    for x in sel:
        _masyn[x.get("car", "?")] = _masyn.get(x.get("car", "?"), 0) + 1
    _kop = sorted(_masyn.items(), key=lambda t: -t[1])[:3]
    if len(sel) > 2 and _kop and _kop[0][1] > 1:
        txt += "\n🔥 *Iň köp soralan:*\n"
        for a, n in _kop:
            if n > 1:
                txt += f"• {esc(a)} — {n}\n"
    await update.message.reply_text(txt[:4000], parse_mode="Markdown")


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    # 03.09.2026 duzedis: musderi KONE habaryn duwmesine bassa (mes. duyunki
    # sanawyn "more" duwmesi), Telegram "Query is too old" diyyar — bu hakyky
    # yalnyshlyk dal. On bu yalnyshlyk error_handler-e dushup, admin topara
    # doly traceback iberyardi. Indi: yuwash gecirilyar, dowme isi dowam edyar.
    try:
        await q.answer()
    except Exception as _e:
        if "query is too old" not in str(_e).lower():
            logger.warning("q.answer(): %s", _e)
    d = q.data or ""

    # 20.11.2026: zakaz sorag-jogap duwmeleri (dine ishgarler)
    if d.startswith("zg:"):
        if not _zk_rugsat(q.from_user.id):
            await q.message.reply_text("⛔ Bu diňe TEK topary üçin.")
            return
        await _zg_callback(q, context, d)
        return

    # 20.11.2026: "Teksti al" (dine admin)
    if d.startswith("ugrat:"):
        await _ugrat_callback(q, context, d)
        return

    # 14.11.2026: gyzyklanma duwmesi (musderi)
    if d.startswith("lead:"):
        await _lead_callback(q, context, d)
        return

    # zakaz düwmeleri (diňe işgärler)
    if d.startswith(("zk:", "zkg:", "zkk:", "zks:", "zkm:")):
        await _zk_callback(q, context, d)
        return

    # Baha gozegciligi duwmesi (29.09) - dine admin
    if d.startswith("bsh:"):
        if q.from_user.id != ADMIN_ID:
            return
        _sn = d[4:]
        _cars = load_cars()
        _kodlar = [k for k, _s in _baha_kesh.get(_sn, [])]
        if not _kodlar:
            # bot tazeden achylypdyr - RAM bosaldy, gaytadan hasapla
            _kodlar = [get_car_code(c) for c, _s in baha_subhe(_cars, _sn)]
        _sebap = dict(_baha_kesh.get(_sn, []))
        _sel = [c for c in _cars if get_car_code(c) in _kodlar][:BAHA_MAX_KART]
        if not _sel:
            await q.message.reply_text("📭 Ol maşynlar indi bazada ýok (baza täzelendi).")
            return
        await q.message.reply_text(
            f"⚠️ *{len(_sel)} güman edilýän baha* — {_sn[6:8]}.{_sn[4:6]}\n\n"
            f"_Ýalňyşyny tapsaň maňa kody bilen ýaz, düzederin._",
            parse_mode="Markdown")
        for _c in _sel:
            try:
                _ss = _sebap.get(get_car_code(_c)) or []
                await send_car_with_photo(
                    q, _c, lang=DEFAULT_LANG,
                    gosmaca=("⚠️ _" + esc(", ".join(_ss)) + "_") if _ss else "")
                await asyncio.sleep(PHOTO_DELAY)
            except Exception as _e:
                logger.error("bsh kart: %s", _e)
        return

    # Saýt reklamasy (16.12) — diňe admin başladýar
    if d.startswith("rek:"):
        if q.from_user.id != ADMIN_ID:
            return
        if d == "rek:yatyr":
            await q.edit_message_text("❌ Ýatyryldy. Hiç kime gitmedi.")
            return
        if _reklama_yagdayi().get("basla"):
            await q.edit_message_text("⚠️ Eýýäm başlandy. Ýagdaý: /reklama")
            return
        # ILKI BELLIK, SONRA UGRAT (iki gezek basylsa iki gezek gitmesin)
        _t = get_today()
        _json_yaz(REKLAMA_FILE, {"basla": _t, "dur": False,
                                 "gunler": {_t: {"gun": 1, "ugradylyar": True}}},
                  indent=2)
        await q.edit_message_text("⏳ 1-nji gün ugradylýar… gutaransoň hasabat gelýär.")
        asyncio.create_task(_reklama_isle(context.application, 1))
        return

    # Gundelik habaryn duwmeleri (25.08)
    if d.startswith("hbr:"):
        nam = d[4:]
        uid = str(q.from_user.id)
        _habar_basyldy(nam, uid)
        if nam == "today":
            await today_command(q, context)
        elif nam == "gozle":
            _l = lang_of(uid)
            await q.message.reply_text(
                T(_l, "search_prompt"), parse_mode="Markdown",
                reply_markup=suggest_keyboard(suzgucle(load_cars(), uid), 6))
        elif nam == "off":
            users = load_users()
            if uid in users:
                users[uid]["habar_ochuk"] = True
                save_users(users)
            await q.message.reply_text(T(lang_of(uid), "daily_off"))
        return

    # --- 23.09: DIL we ÝYL saýlamak ---
    if d.startswith("lang:"):
        lang = d[5:]
        # 29.09 DUZEDIS: duwmede "English" bardy, yone bu yerde "en"
        # kabul edilenokdy -> musderi Inlis dilini saylasa DYMYP
        # turkmence galyardy. Indi uc dilem ishleya.
        if lang not in ("tm", "ru", "en"):
            lang = DEFAULT_LANG
        set_user_pref(q.from_user.id, lang=lang)
        await q.message.reply_text(T(lang, "lang_saved"), parse_mode="Markdown")
        # işgär bolsa aşakdaky panel hem täze dilde bolsun
        try:
            if _zk_rugsat(q.from_user.id):
                await q.message.reply_text(T(lang, "staff_panel"), parse_mode="Markdown",
                                           reply_markup=ishgar_klawiatura(lang, q.from_user.id))
        except Exception:
            pass

        # Dilden soň ÝURT soralýar. Ýurt ýyl çägini özi kesgitleýär:
        #   Türkmenistan -> 2021+ (ondan köne maşyn girmeýär)
        #   beýleki ýurtlar -> ähli ýyllar
        # Ýurt eýýäm bar bolsa gaýtadan soralmaýar.
        if user_country(q.from_user.id) is None:
            await q.message.reply_text(T(lang, "choose_country"), parse_mode="Markdown",
                                       reply_markup=yurt_duwmeler(lang))
        else:
            await esasy_ekran(q.message, q.from_user.id)
        return

    if d.startswith("yurt:"):
        kod = d[5:]
        if kod not in YURT_ATLARY:
            kod = "XX"
        lang = lang_of(q.from_user.id)
        _y = YURT_MIN_YEAR.get(kod, 0)
        set_user_pref(q.from_user.id, country=kod, min_year=_y)
        if kod == "TM":
            await q.message.reply_text(T(lang, "country_saved_tm"), parse_mode="Markdown")
        else:
            _at = YURT_ATLARY[kod].get(lang) or YURT_ATLARY[kod]["tm"]
            await q.message.reply_text(T(lang, "country_saved", c=_at), parse_mode="Markdown")
        await esasy_ekran(q.message, q.from_user.id)
        return

    if d == "setcountry":
        lang = lang_of(q.from_user.id)
        await q.message.reply_text(T(lang, "choose_country"), parse_mode="Markdown",
                                   reply_markup=yurt_duwmeler(lang))
        return

    # 30.09: suzguci ayyr WE sonky soragy gaytadan gozle
    if d.startswith("yylq:"):
        set_user_pref(q.from_user.id, min_year=0)
        _uid = str(q.from_user.id)
        _l = lang_of(_uid)
        _sorag = _son_gozleg.pop(_uid, "")
        await q.message.reply_text(T(_l, "year_saved_all"), parse_mode="Markdown")
        if not _sorag:
            await esasy_ekran(q.message, q.from_user.id)
            return
        _tu = _sorag.upper()
        _cars = suzgucle(load_cars(), _uid)
        _f = [c for c in _cars
              if _tu in f"{c.get('brand','')} {c.get('model','')}".upper()]
        if not _f:
            await esasy_ekran(q.message, q.from_user.id)
            return
        await q.message.reply_text(
            T(_l, "found", q=esc(_sorag), n=len(_f), w=w_car(_l, len(_f))),
            parse_mode="Markdown")
        log_search(_sorag, "found", None, len(_f))
        await send_batch(q.message, _uid, _f, title=_sorag, lang=_l)
        return

    if d.startswith("yyl:"):
        try:
            y = int(d[4:])
        except ValueError:
            y = 0
        set_user_pref(q.from_user.id, min_year=y)
        lang = lang_of(q.from_user.id)
        await q.message.reply_text(
            T(lang, "year_saved_all") if not y else T(lang, "year_saved", y=y),
            parse_mode="Markdown")
        await esasy_ekran(q.message, q.from_user.id)
        return

    if d == "setlang":
        await q.message.reply_text(T(DEFAULT_LANG, "choose_lang"),
                                   parse_mode="Markdown", reply_markup=dil_duwmeler())
        return

    if d == "setyear":
        lang = lang_of(q.from_user.id)
        await q.message.reply_text(T(lang, "choose_year"), parse_mode="Markdown",
                                   reply_markup=yyl_duwmeler(lang))
        return

    if d.startswith("alert:"):
        st = d[6:].strip()
        uid = str(q.from_user.id)
        y = load_yatlatmas()
        y.setdefault(uid, [])
        k = st.upper()
        _lang = lang_of(uid)
        if k not in y[uid]:
            y[uid].append(k)
            save_yatlatmas(y)
            await q.message.reply_text(T(_lang, "alert_set", q=esc(st)), parse_mode="Markdown")
        else:
            await q.message.reply_text(T(_lang, "alert_exists", q=esc(st)), parse_mode="Markdown")

    elif d == "contact":
        await q.message.reply_text(T(lang_of(q.from_user.id), "contact_title"),
                                   parse_mode="Markdown", reply_markup=contact_keyboard())
    elif d == "search":
        cars = suzgucle(load_cars(), q.from_user.id)
        await q.message.reply_text(
            T(lang_of(q.from_user.id), "search_prompt"),
            parse_mode="Markdown", reply_markup=suggest_keyboard(cars, 6))

    elif d.startswith("find:"):
        want = d[5:].strip()
        lang = lang_of(q.from_user.id)
        cars = load_cars()
        if not db_is_fresh(cars):
            await q.message.reply_text(T(lang, "not_ready"), parse_mode="Markdown",
                                       reply_markup=contact_keyboard())
            return
        cars = suzgucle(cars, q.from_user.id)
        wu = want.upper()
        found = [c for c in cars
                 if wu in f"{c.get('brand','')} {c.get('model','')}".upper()]
        if not found:
            _, found = fuzzy_find(want, cars)
        if not found:
            await q.message.reply_text(T(lang, "not_found", q=esc(want)), parse_mode="Markdown")
            return
        log_search(want, "found", None, len(found))
        await q.message.reply_text(
            T(lang, "found", q=esc(want), n=len(found), w=w_car(lang, len(found))),
            parse_mode="Markdown")
        await send_batch(q.message, str(q.from_user.id), found, title=want, lang=lang)

    elif d.startswith("sar:"):
        # 29.09: sargyt habaryndaky "maşynlary görkez" düwmesi
        _zk = d[4:]
        uid = str(q.from_user.id)
        lang = lang_of(uid)
        _kodlar = set(_sargyt_sonky.get(_zk) or [])
        cars = load_cars()
        if not cars or not db_is_fresh(cars):
            await q.message.reply_text(T(lang, "not_ready"), parse_mode="Markdown",
                                       reply_markup=contact_keyboard())
            return
        sel = [c for c in cars if get_car_code(c) in _kodlar]
        if not sel:
            # baza gije täzelendi — köne kodlar indi ýok
            await q.message.reply_text(
                f"📭 Ol maşynlar indi bazada ýok (baza täzelendi).\n\n"
                f"Häzirki gabat gelýänleri görmek üçin: `/sargyt {esc(_zk)}`",
                parse_mode="Markdown")
            return
        await q.message.reply_text(
            f"🚗 *{esc(_zk)}* — {len(sel)} maşyn", parse_mode="Markdown")
        await send_batch(q.message, uid, sel, title=f"Sargyt {_zk}", lang=lang)

    elif d.startswith("usr:"):
        # 29.09: /users interfeysi. Taze habar iberilmeya - sol bir
        # habar uytgedilya (edit_message_text), cat hapalanmasyn.
        if q.from_user.id != ADMIN_ID:
            return
        _p = d.split(":")
        _rej = _p[1] if len(_p) > 1 else ""
        if _rej == "noop":
            return
        try:
            if _rej == "stat":
                _t, _kb = _users_stat()
            elif _rej == "q":
                _t, _kb = _users_gozlegler()
            elif _rej == "l":
                _t, _kb = _users_sahypa(int(_p[3]), _p[2])
            else:
                return
        except Exception as _e:
            logger.error("users interfeys: %s", _e)
            return
        try:
            await q.message.edit_text(_t, parse_mode="Markdown", reply_markup=_kb)
        except Exception as _e:
            if "not modified" not in str(_e).lower():
                logger.error("users edit: %s", _e)
                await q.message.reply_text(re.sub(r'[*_`]', '', _t), reply_markup=_kb)

    elif d.startswith("tda:"):
        # 29.09: "Şu günki auksionlar" sanawyndaky düwme basyldy
        uid = str(q.from_user.id)
        lang = lang_of(uid)
        acar = d[4:]
        cars = load_cars()
        if not cars or not db_is_fresh(cars):
            await q.message.reply_text(T(lang, "not_ready"), parse_mode="Markdown",
                                       reply_markup=contact_keyboard())
            return
        cars = suzgucle(cars, uid)
        sel = [c for c in cars
               if auk_acar(c.get("auction"), c.get("auction_branch")) == acar]
        if not sel:
            # baza gije täzelendi — şol auksion indi ýok
            await q.message.reply_text(T(lang, "more_lost"))
            return
        _a = (sel[0].get("auction") or "").strip()
        _sh = (sel[0].get("auction_branch") or "").strip()
        _ady = f"{_a} — {_sh}" if _sh else _a
        log_search(_ady, "found", None, len(sel))
        await q.message.reply_text(
            T(lang, "auction_found", a=esc(_ady), n=len(sel), w=w_car(lang, len(sel))),
            parse_mode="Markdown")
        await send_batch(q.message, uid, sel, title=_ady, lang=lang)

    elif d == "more":
        uid = str(q.from_user.id)
        st = _last_results.get(uid)
        if not st or not st.get("cars"):
            await q.message.reply_text(T(lang_of(uid), "more_lost"))
            return
        await send_batch(q.message, uid, st["cars"])

    elif d == "auction":
        lang = lang_of(q.from_user.id)
        cars = suzgucle(load_cars(), q.from_user.id)
        names = sorted({c.get("auction", "") for c in cars if c.get("auction")})
        t = T(lang, "auction_prompt")
        for a in names:
            n = sum(1 for c in cars if c.get("auction") == a)
            t += f"• *{a}* — " + T(lang, "today_cars", n=n, w=w_car(lang, n)) + "\n"
        t += T(lang, "auction_prompt_end")
        await q.message.reply_text(t, parse_mode="Markdown")
    elif d == "myalerts":
        uid = str(q.from_user.id)
        lang = lang_of(uid)
        my = load_yatlatmas().get(uid, [])
        if not my:
            await q.message.reply_text(T(lang, "alerts_empty"))
        else:
            t = T(lang, "alerts_title")
            for i, a in enumerate(my, 1):
                t += f"{i}. {esc(a)}\n"
            t += T(lang, "alerts_del")
            await q.message.reply_text(t, parse_mode="Markdown")



# ============================================================
# GUNDELIK HABAR — mushderileri bota yzyna getirmek  (25.08)
#
# Erkin: "Maksat mushderilerimize telegram bota girer yaly etmek,
#         ya-da botun barlygyny yatlatmak."
#
# ⚠️ SHONUN UCHIN BU HABAR STATISTIKA HASABATY DAL.
#    Adam sany okap dal, DUWMÄ BASSYN diyip yazylan:
#      - gysga (bir ekran)
#      - bir sany uly san (gyzyklandyryjy)
#      - ashagynda 2 duwme: "Shu gunki auksionlar" / "Masyn gozle"
#
# ⚠️ ÖCHÜRMEK DUWMESI HÖKMAN.
#    Hemme ulanyja gidyar. Halamadyk adam bota BLOK etse — ony
#    hemishelik yitirdik. "Habary ochur" duwmesi bolsa, ol dine
#    habary ochurya, bot ozi yerinde galya.
# ============================================================
HABAR_FILE = _DATA_DIR / "gundelik_habar.json"
HABAR_SAGAT = 9              # Dubay wagty. Ahli PDF 02:30-a chenli tayyar.


def _habar_yagdayi():
    try:
        return json.loads(HABAR_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _habar_yaz(d):
    try:
        _json_yaz(HABAR_FILE, d, indent=2)
    except Exception as e:
        logger.error("habar yagdayi yazylmady: %s", e)


_AYLAR = ["ýanwar", "fewral", "mart", "aprel", "maý", "iýun",
          "iýul", "awgust", "sentýabr", "oktýabr", "noýabr", "dekabr"]
# ⚠️ 25.08 — Erkin: "sişenbe, duşenbe diyip yazmada, 3-nji gun diyip yazay".
# Tertip AUKSION EKSELI bilen deň: 1 GUN = duşenbe ... 7 GUN = ýekşenbe.
# (Python-yn weekday() hem şeýle: duşenbe=0, şonuň üçin +1 edilýär.)
_GUN_ATLARY = ["1-nji gün", "2-nji gün", "3-nji gün", "4-nji gün",
               "5-nji gün", "6-njy gün", "7-nji gün"]


def _habar_basyldy(nam, uid):
    """Duwma basylanda hasaba alya — habar ishleyarmi, sho bilinsin."""
    try:
        st = _habar_yagdayi()
        if st.get("gun") != get_today():
            return
        b = st.setdefault("basyldy", {})
        b[nam] = b.get(nam, 0) + 1
        adamlar = st.setdefault("basan_adamlar", [])
        if uid not in adamlar:
            adamlar.append(uid)
        _habar_yaz(st)
    except Exception as e:
        logger.warning("habar basyldy: %s", e)


def gundelik_habar_tekst(cars, today, lang=DEFAULT_LANG):
    """Gysga, gyzyklandyryjy habar. Uzyn sanaw YOK — ol /today-da."""
    bu_gun = [c for c in cars if str(c.get("date")) == today]
    if not bu_gun:
        return None

    # auksion = at + shahamcha + sagat (Marhaba 4 yerde ishleya)
    auk = {}
    for c in bu_gun:
        acar = (c.get("auction", "?"), (c.get("auction_branch") or "").strip(),
                (c.get("auction_time") or "").strip())
        auk[acar] = auk.get(acar, 0) + 1

    sagatlar = sorted(w for (_a, _s, w) in auk if w)
    yerler = sorted({s for (_a, s, _w) in auk if s})
    markalar = {}
    for c in bu_gun:
        b = str(c.get("brand") or "").strip()
        if b:
            markalar[b] = markalar.get(b, 0) + 1
    top = [m for m, _ in sorted(markalar.items(), key=lambda x: -x[1])[:4]]

    d = datetime.strptime(today, "%Y%m%d")
    if lang == "ru":
        sene = f"{d.day} {_RU_AYLAR[d.month - 1]}, {_RU_GUNLER[d.weekday()]}"
    elif lang == "en":
        sene = d.strftime("%d %B, %A")
    else:
        sene = f"{d.day} {_AYLAR[d.month - 1]}, {_GUN_ATLARY[d.weekday()]}"

    # ⚠️ 25.08 — Erkin sada gornushi saylady.
    # "tayyar", "baslayar" yaly sozler her gun gaytalansa gury sese
    # owrulya. Chenňek SAN — "584 masyn". Sozlem dine tanatma.
    t = T(lang, "daily_title") + "\n\n"
    t += f"📅 {sene}\n"
    t += T(lang, "daily_cars", n=len(bu_gun), a=len(auk),
           w=w_car(lang, len(bu_gun)), wa=w_auc(lang, len(auk))) + "\n"
    if sagatlar:
        t += f"🕐 {esc(sagatlar[0])} — {esc(sagatlar[-1])}\n"
    if yerler:
        t += f"📍 {esc(' · '.join(yerler))}\n"
    if top:
        t += "\n" + T(lang, "daily_top", s=esc(" · ".join(top))) + "\n"
    t += "\n" + T(lang, "daily_tail")
    return t


def _habar_duwmeler(lang=DEFAULT_LANG):
    # ⚠️ 25.08 — "Bu habary ochur" DUWMESI AYRYLDY (Erkin).
    #   "her gun yekeje bildiris olaryn yuregine dushmez.
    #    son statistika seredip karar bereris."
    # Kod ozi YERINDE galya: /habar_ochur komandasy we habar_ochuk
    # belligi ishleya. Yagny biri sikayat etse, ishgar shol adam uchin
    # ochurip bilya — bot bloklanmaz. Duwmani yzyna getirmek bir setir.
    _r = [
        [InlineKeyboardButton(T(lang, "daily_btn_today"), callback_data="hbr:today")],
        [InlineKeyboardButton(T(lang, "daily_btn_search"), callback_data="hbr:gozle")],
    ]
    # 16.12 (Erkin): 7 günlik saýt reklamasy gutaransoň — "Saýty aç" düwmesi
    try:
        if reklama_gutardymy():
            _r.append([InlineKeyboardButton(
                REKLAMA_BTN.get(lang, REKLAMA_BTN["tm"]), url=REKLAMA_URL)])
    except Exception:
        pass
    return InlineKeyboardMarkup(_r)


async def gundelik_habar_ugrat(app, diňe_uid=None):
    """Habary ugradýar. diňe_uid berilse — synag, dine sho adama."""
    cars = load_cars()
    today = get_today()
    if not gundelik_habar_tekst(cars, today):
        return 0, 0, "maglumat yok"

    if diňe_uid:
        _l = lang_of(diňe_uid)
        _t = gundelik_habar_tekst(suzgucle(cars, diňe_uid), today, _l)
        await app.bot.send_message(int(diňe_uid), _t or "", parse_mode="Markdown",
                                   reply_markup=_habar_duwmeler(_l))
        return 1, 0, "synag"

    users = load_users()
    gitdi = bolmady = 0
    # 14.11.2026 (Pawel) — Erkin: "hasabatda 220 ulanyjy, habar 191 adama
    # gitdi - name ucin?". Sebabi: ugratmazdan on USSYZ atlanyanlar bar
    # (habary ochuren, on blok eden, suzgujine gora 0 masyn). Olar hic
    # yerde gorunmeyardi. Indi admin habarynda ayratyn gorkezilya.
    _at_ochuk = _at_blok = _at_bos = 0
    for uid, u in list(users.items()):
        if u.get("habar_ochuk"):
            _at_ochuk += 1
            continue
        if u.get("bloklady"):
            _at_blok += 1
            continue
        # her ulanyja OZ dilinde we OZ yyl suzgujine gora
        ulang = u.get("lang") if u.get("lang") in ("tm", "ru", "en") else DEFAULT_LANG
        t = gundelik_habar_tekst(suzgucle(cars, uid), today, ulang)
        if not t:
            _at_bos += 1
            continue
        kb = _habar_duwmeler(ulang)
        try:
            await app.bot.send_message(int(uid), t, parse_mode="Markdown",
                                       reply_markup=kb)
            gitdi += 1
        except Forbidden:
            # Adam boty blok edipdir — indi synanyshmaly dal
            u["bloklady"] = True
            bolmady += 1
        except Exception as e:
            logger.warning("gundelik habar (%s): %s", uid, e)
            bolmady += 1
        # ⚠️ Telegram sekuntda ~30 habar gechirya. 25-e chenli sakla.
        await asyncio.sleep(0.05)
    save_users(users)
    _habar_atlanan.update({"jemi": len(users), "ochuk": _at_ochuk,
                           "blok": _at_blok, "bos": _at_bos})
    return gitdi, bolmady, "ok"


# 14.11.2026: sonky ugratmada kim atlandy (admin hasabaty ucin)
_habar_atlanan = {}


async def gundelik_habar_loop(app):
    """Her 10 minutda barlaýar. Bir günde BIR gezek ugradýar."""
    await asyncio.sleep(120)
    while True:
        try:
            now = datetime.now(DUBAI_TZ)
            today = get_today()
            st = _habar_yagdayi()
            if (st.get("gun") != today
                    and now.hour >= HABAR_SAGAT
                    and db_is_fresh(load_cars())):
                # ⚠️ ILKI BELLIK, SONRA UGRAT. Ugratmak birnache minut
                # dowam edip biler; shol wagt loop yene gelse IKI GEZEK
                # gitmezi yaly gun derrew belgilenya.
                _habar_yaz({"gun": today, "wagt": now.strftime("%H:%M")})
                g, b, _ = await gundelik_habar_ugrat(app)
                _habar_yaz({"gun": today, "wagt": now.strftime("%H:%M"),
                            "gitdi": g, "bolmady": b})
                logger.info("Gundelik habar: %d gitdi, %d bolmady", g, b)
                try:
                    await app.bot.send_message(
                        ADMIN_ID,
                        f"📣 *Gündelik habar ugradyldy*\n\n"
                        f"✅ {g} adama gitdi\n"
                        f"⚠️ {b} bolmady (şu gezek ýalňyşlyk)\n\n"
                        f"👥 Jemi ulanyjy: {_habar_atlanan.get('jemi', 0)}\n"
                        f"   🔕 habary öçüren: {_habar_atlanan.get('ochuk', 0)}\n"
                        f"   🚫 boty blok eden: {_habar_atlanan.get('blok', 0)}\n"
                        f"   📭 ýyl süzgüjine görä 0 maşyn: "
                        f"{_habar_atlanan.get('bos', 0)}",
                        parse_mode="Markdown")
                except Exception:
                    pass
        except Exception as e:
            logger.error("gundelik_habar_loop: %s", e)
        await asyncio.sleep(600)


def _basyldy_setir(st):
    b = st.get("basyldy", {})
    if not b:
        return "entek ýok"
    at = {"today": "auksionlar", "gozle": "gözleg"}
    return " · ".join(f"{at.get(k, k)} {v}" for k, v in b.items())


# ============================================================
# SAÝT REKLAMASY — 7 günlik aýratyn habar  (16.12.2026, Erkin)
#
# Erkin: "Bir hepde ýaly aýry reklama edeli. Soň gündelik habaryň
#         aşagynda knopka goýarys."
#
# /reklama       — diňe admin. Görkezýär, "✅ Başla" basylsa şu gün
#                  ilkinji gezek gidýär, soň her gün REKLAMA_SAGAT-da,
#                  jemi REKLAMA_GUN gün (habary öçüren/blok edenlere däl).
# /reklama dur   — kampaniýany derrew togtadýar.
# 7 gün geçenden soň gündelik habaryň aşagynda "🌐 Saýty aç" düwmesi
# awtomat peýda bolýar (_habar_duwmeler).
# Ýagdaý: reklama_sayt.json {"basla": "YYYYMMDD", "dur": bool, "gunler": {...}}
# ============================================================
REKLAMA_FILE = _DATA_DIR / "reklama_sayt.json"
REKLAMA_URL = SITE_URL + "/?r=bot"
REKLAMA_GUN = 7
REKLAMA_SAGAT = 19           # Dubaý wagty (Aşgabatda 20:00)
_RK_SON = ("\n\n👉 tekautomarket.com")

# 3 dürli tekst — her gün birmeňzeş habar gaharlandyrmasyn diýip
# nobatma-nobat gidýär. {n} = şu günki maşyn sany.
REKLAMA_TEKST = {
    "tm": [
        ("🌐 *TEK Auto Market indi saýtda hem!*\n\n"
         "Dubaý we Şarja auksionlaryndaky ähli maşynlar bir ýerde:\n"
         "📸 suratlary bilen\n"
         "💵 bahasy $ we AED-de\n"
         "🔎 marka, ýyl we baha boýunça gözleg\n"
         "❤️ halan maşynyňy saklap goý\n\n"
         "Her gün irden täzelenýär." + _RK_SON),
        ("📸 *Şu gün {n} maşyn — hemmesi suratly*\n\n"
         "Bir-birden sorap oturmaň: saýtymyzda suratyny, ýylyny we "
         "başlangyç bahasyny özüňiz görüň. Halanyňyzy ❤️ bilen belläň, "
         "\"Gyzyklanýaryn\" basyň — biz özümiz habarlaşarys." + _RK_SON),
        ("📱 *Saýtymyzy telefonyňyza programma edip goýuň*\n\n"
         "tekautomarket.com açyň → \"Baş ekrana goş\" basyň. "
         "Indi her gün irden täze auksion maşynlary bir basyşda.\n\n"
         "Mugt, hasap açmak gerek däl." + _RK_SON),
    ],
    "ru": [
        ("🌐 *TEK Auto Market теперь и на сайте!*\n\n"
         "Все машины с аукционов Дубая и Шарджи в одном месте:\n"
         "📸 с фотографиями\n"
         "💵 цены в $ и AED\n"
         "🔎 поиск по марке, году и цене\n"
         "❤️ сохраняйте понравившиеся машины\n\n"
         "Обновляется каждое утро." + _RK_SON),
        ("📸 *Сегодня {n} машин — все с фото*\n\n"
         "Не нужно спрашивать по одной: на сайте видно фото, год и "
         "стартовую цену. Отметьте понравившуюся ❤️ и нажмите "
         "«Gyzyklanýaryn» — мы сами свяжемся." + _RK_SON),
        ("📱 *Добавьте наш сайт на телефон как приложение*\n\n"
         "Откройте tekautomarket.com → «На экран Домой». "
         "Свежие машины с аукционов каждое утро в одно касание.\n\n"
         "Бесплатно, регистрация не нужна." + _RK_SON),
    ],
    "en": [
        ("🌐 *TEK Auto Market is now on the web!*\n\n"
         "All cars from Dubai and Sharjah auctions in one place:\n"
         "📸 with photos\n"
         "💵 prices in $ and AED\n"
         "🔎 search by make, year and price\n"
         "❤️ save the cars you like\n\n"
         "Updated every morning." + _RK_SON),
        ("📸 *{n} cars today — all with photos*\n\n"
         "No need to ask one by one: see the photo, year and starting "
         "price on our site. Tap ❤️ on the ones you like and press "
         "\"Gyzyklanýaryn\" — we will contact you." + _RK_SON),
        ("📱 *Add our site to your phone like an app*\n\n"
         "Open tekautomarket.com → \"Add to Home Screen\". "
         "Fresh auction cars every morning in one tap.\n\n"
         "Free, no sign-up." + _RK_SON),
    ],
}
REKLAMA_BTN = {"tm": "🌐 Saýty aç", "ru": "🌐 Открыть сайт", "en": "🌐 Open website"}


def _reklama_yagdayi():
    try:
        return json.loads(REKLAMA_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _reklama_gun_sany(st, today=None):
    """Kampaniýanyň näçenji güni (1..). Başlamadyk bolsa 0."""
    b = st.get("basla")
    if not b:
        return 0
    try:
        d0 = datetime.strptime(b, "%Y%m%d")
        d1 = datetime.strptime(today or get_today(), "%Y%m%d")
        return (d1 - d0).days + 1
    except Exception:
        return 0


def reklama_gutardymy():
    """7 gün doly geçdimi (ýa-da togtadyldymy) — gündelik habara düwme goşmak üçin."""
    st = _reklama_yagdayi()
    if not st.get("basla"):
        return False
    return bool(st.get("dur")) or _reklama_gun_sany(st) > REKLAMA_GUN


def _reklama_kb(lang):
    return InlineKeyboardMarkup([[InlineKeyboardButton(
        REKLAMA_BTN.get(lang, REKLAMA_BTN["tm"]), url=REKLAMA_URL)]])


def _reklama_tekst(lang, gun, n):
    sanaw = REKLAMA_TEKST.get(lang, REKLAMA_TEKST["tm"])
    t = sanaw[(gun - 1) % len(sanaw)]
    if "{n}" in t and not n:
        t = sanaw[0]        # şu gün maşyn ýok bolsa umumy tekst
    return t.replace("{n}", str(n))


def _reklama_aljaklar(users):
    return [uid for uid, u in users.items()
            if not u.get("habar_ochuk") and not u.get("bloklady")]


async def reklama_ugrat(app, gun):
    users = load_users()
    today = get_today()
    n = len([c for c in load_cars() if str(c.get("date")) == today])
    gitdi = bolmady = blok = 0
    for uid in _reklama_aljaklar(users):
        u = users[uid]
        lang = u.get("lang") if u.get("lang") in ("tm", "ru", "en") else DEFAULT_LANG
        try:
            await app.bot.send_message(int(uid), _reklama_tekst(lang, gun, n),
                                       parse_mode="Markdown",
                                       reply_markup=_reklama_kb(lang),
                                       disable_web_page_preview=True)
            gitdi += 1
        except Forbidden:
            u["bloklady"] = True
            blok += 1
        except Exception as e:
            logger.warning("reklama (%s): %s", uid, e)
            bolmady += 1
        await asyncio.sleep(0.05)   # Telegram: sekuntda ~30 habar
    save_users(users)
    return gitdi, bolmady, blok


async def _reklama_isle(app, gun):
    today = get_today()
    try:
        g, b, bl = await reklama_ugrat(app, gun)
        st = _reklama_yagdayi()
        st.setdefault("gunler", {})[today] = {"gun": gun, "gitdi": g,
                                              "bolmady": b, "blok": bl}
        _json_yaz(REKLAMA_FILE, st, indent=2)
        logger.info("Sayt reklamasy %d-nji gun: %d gitdi, %d blok", gun, g, bl)
        await app.bot.send_message(
            ADMIN_ID, f"📣 Saýt reklamasy — {gun}/{REKLAMA_GUN}-nji gün\n\n"
                      f"✅ {g} adama gitdi\n"
                      f"🚫 {bl} adam boty blok edipdir\n"
                      f"⚠️ {b} başga ýalňyşlyk\n\n"
                      f"Togtatmak: /reklama dur")
    except Exception as e:
        logger.error("reklama isle: %s", e)


async def reklama_loop(app):
    """Her 10 minutda barlaýar: kampaniýa günü bolsa, sagat geçen bolsa — bir gezek."""
    await asyncio.sleep(180)
    while True:
        try:
            st = _reklama_yagdayi()
            today = get_today()
            gun = _reklama_gun_sany(st, today)
            if (st.get("basla") and not st.get("dur")
                    and 1 <= gun <= REKLAMA_GUN
                    and today not in st.get("gunler", {})
                    and datetime.now(DUBAI_TZ).hour >= REKLAMA_SAGAT):
                # ILKI BELLIK, SONRA UGRAT — iki gezek gitmesin
                st.setdefault("gunler", {})[today] = {"gun": gun, "ugradylyar": True}
                _json_yaz(REKLAMA_FILE, st, indent=2)
                await _reklama_isle(app, gun)
        except Exception as e:
            logger.error("reklama_loop: %s", e)
        await asyncio.sleep(600)


async def reklama_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/reklama — diňe admin. /reklama dur — togtat."""
    if update.effective_user.id != ADMIN_ID:
        return
    st = _reklama_yagdayi()
    arg = (context.args[0].lower() if context.args else "")
    if arg == "dur":
        st["dur"] = True
        _json_yaz(REKLAMA_FILE, st, indent=2)
        await update.message.reply_text(
            "⏹ Saýt reklamasy togtadyldy. Indi gündelik habaryň aşagynda "
            "\"🌐 Saýty aç\" düwmesi bolar.")
        return
    gun = _reklama_gun_sany(st)
    if st.get("basla"):
        setirler = [f"{d}: {v.get('gun')}-nji gün · ✅ {v.get('gitdi', '…')} · "
                    f"🚫 {v.get('blok', 0)}"
                    for d, v in sorted(st.get("gunler", {}).items())]
        yag = ("⏹ togtadyldy" if st.get("dur") else
               "✔️ gutardy" if gun > REKLAMA_GUN else
               f"▶️ dowam edýär ({gun}/{REKLAMA_GUN}-nji gün, her gün {REKLAMA_SAGAT}:00)")
        await update.message.reply_text(
            f"📣 Saýt reklamasy: {yag}\n\n" + ("\n".join(setirler) or "—")
            + "\n\nTogtatmak: /reklama dur")
        return
    for i in range(len(REKLAMA_TEKST["tm"])):
        await update.message.reply_text(
            f"— {i + 1}-nji tekst —\n\n" + _reklama_tekst("tm", i + 1, 512),
            parse_mode="Markdown", reply_markup=_reklama_kb("tm"),
            disable_web_page_preview=True)
    n = len(_reklama_aljaklar(load_users()))
    await update.message.reply_text(
        f"👆 Bu 3 tekst nobatma-nobat {REKLAMA_GUN} gün gider "
        f"(rus we iňlis dilli ulanyjylara öz dilinde).\n\n"
        f"👥 Aljak: {n} adam (habary öçüren we blok edenler gitmeýär)\n"
        f"🕖 1-nji gün — häzir, soň her gün {REKLAMA_SAGAT}:00 (Dubaý)\n"
        f"🔘 {REKLAMA_GUN} günden soň gündelik habaryň aşagynda "
        f"\"🌐 Saýty aç\" düwmesi peýda bolar.\n\n"
        f"Başlaýynmy?",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Başla (häzir 1-nji gün)", callback_data="rek:ugrat")],
            [InlineKeyboardButton("❌ Ýatyr", callback_data="rek:yatyr")],
        ]))


async def habar_ochur_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/habar_ochur — gundelik habary ochurya.

    ⚠️ Duwme hokmunde GORKEZILMEYA (Erkin, 25.08). Emma komanda
    yerinde — biri "maňa habar gelmesin" diyse, bot ony blok
    etmeginin deregine shu komandany ulanyp biler.
    """
    uid = str(update.effective_user.id)
    users = load_users()
    if uid in users:
        users[uid]["habar_ochuk"] = True
        save_users(users)
    await update.message.reply_text(T(lang_of(uid), "daily_off"))


async def habar_ac_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/habar_ac — ochurilen gundelik habary yzyna achya."""
    uid = str(update.effective_user.id)
    users = load_users()
    if uid in users:
        users[uid]["habar_ochuk"] = False
        save_users(users)
    await update.message.reply_text(T(lang_of(uid), "daily_on"))


async def habar_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/habar — diňe admin. Habary görkezýär (hiç kime gitmeýär)."""
    if update.effective_user.id != ADMIN_ID:
        return
    arg = (context.args[0].lower() if context.args else "")
    if arg == "ugrat":
        g, b, ýagdaý = await gundelik_habar_ugrat(context.application)
        await update.message.reply_text(
            f"📣 Ugradyldy: {g} adam · {b} bolmady ({ýagdaý})")
        return
    cars = load_cars()
    t = gundelik_habar_tekst(cars, get_today())
    if not t:
        await update.message.reply_text("⚠️ Şu günki maglumat entek ýok.")
        return
    st = _habar_yagdayi()
    users = load_users()
    ochuk = sum(1 for u in users.values() if u.get("habar_ochuk"))
    blok = sum(1 for u in users.values() if u.get("bloklady"))
    await update.message.reply_text(t, parse_mode="Markdown",
                                    reply_markup=_habar_duwmeler())
    await update.message.reply_text(
        f"👆 _Şu görnüşde gider._\n\n"
        f"👥 Aljak: *{len(users) - ochuk - blok}* adam\n"
        f"🔕 Öçüren: {ochuk}  ·  🚫 Blok eden: {blok}\n"
        f"🕘 Her gün sagat {HABAR_SAGAT}:00 (Dubaý)\n\n"
        f"📆 *Iň soňky ugradylan:* {st.get('gun', '—')} {st.get('wagt', '')}\n"
        f"   ✅ {st.get('gitdi', 0)} gitdi  ·  ⚠️ {st.get('bolmady', 0)} bolmady\n"
        f"   👆 {len(st.get('basan_adamlar', []))} adam düwmä basdy"
        f"  ({_basyldy_setir(st)})\n\n"
        f"_Häzir ugratmak: /habar ugrat_",
        parse_mode="Markdown")


# ============================================================
# IŞLET
# ============================================================
async def _atlanmaly_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Duzedilen habarlary we kanal yazgylaryny ret edya (19.11.2026).

    Olarda update.message = None bolya, kod bolsa ony garasya.
    group=-1-de dur, sonun ucin beyleki handler-lerden ON ishleya.
    """
    if (update.edited_message or update.channel_post
            or update.edited_channel_post):
        raise ApplicationHandlerStop


def main():
    if not TOKEN:
        print("❌ BOT_TOKEN tapylmady!")
        return
    threading.Thread(target=_live_db_sync, daemon=True).start()
    app = Application.builder().token(TOKEN).post_init(post_init).job_queue(None).build()
    # 19.11.2026 (Pawel): duzedilen habar / kanal yazgysy hic bir
    # handler-e barmasyn - olarda "update.message" None bolya.
    app.add_handler(TypeHandler(Update, _atlanmaly_update), group=-1)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("today", today_command))
    app.add_handler(CommandHandler("contact", contact_command))
    app.add_handler(CommandHandler("dil", dil_command))
    app.add_handler(CommandHandler("lang", dil_command))
    app.add_handler(CommandHandler("yyl", yyl_command))
    app.add_handler(CommandHandler("year", yyl_command))
    app.add_handler(CommandHandler("yurt", yurt_command))
    app.add_handler(CommandHandler("country", yurt_command))
    app.add_handler(CommandHandler("id", id_command))
    app.add_handler(CommandHandler("alert", alert_command))
    app.add_handler(CommandHandler("myalerts", myalerts_command))
    app.add_handler(CommandHandler("delalert", delalert_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("users", users_command))
    app.add_handler(CommandHandler("checkalerts", checkalerts_command))
    app.add_handler(CommandHandler("hasabat", hasabat_command))
    app.add_handler(CommandHandler("habar", habar_command))
    app.add_handler(CommandHandler("habar_ac", habar_ac_command))
    app.add_handler(CommandHandler("habar_ochur", habar_ochur_command))
    app.add_handler(CommandHandler("reklama", reklama_command))
    app.add_handler(CommandHandler("sargytbarla", sargytbarla_command))
    app.add_handler(CommandHandler("gozleg", gozleg_command))
    app.add_handler(CommandHandler("sonky", sonky_command))
    # Yalnyshlyk tutujy — bot indi dymmaya (24.08)
    app.add_error_handler(error_handler)

    # ESASY: /sargyt — sanaw hem, bir sargyt hem, tazelemek hem
    app.add_handler(CommandHandler("sargyt", sargyt_command))
    app.add_handler(CommandHandler("zakaz_gos", zakaz_gos_command))
    app.add_handler(CommandHandler("sargyt_gos", zakaz_gos_command))
    app.add_handler(CommandHandler("sargytlar", sargyt_command))
    # Koneler — yatda galanlar ucin ishlap dur
    app.add_handler(CommandHandler("zakazlar", zakazlar_command))
    app.add_handler(CommandHandler("zakaz", zakaz_command))
    app.add_handler(CommandHandler("leads", leads_command))
    app.add_handler(CommandHandler("top", top_command))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.UpdateType.MESSAGE,
                                   handle_message))
    print("✅ Dubai Auksion | TEK AUTO MARKET boty işläp başlady!")
    app.run_polling()


if __name__ == "__main__":
    main()
