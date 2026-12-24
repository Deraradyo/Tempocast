"""Sarki istekleri icin icerik guvenligi katmani.

`!cal` ve `!armagan` akislarinda eser indirilmeden once calisir. Amac
kufur, hakaret, siyasi, cinsel ve spor icerikli eserlerin kanala
girmesini engellemek; ayni zamanda film/dizi/kahkaha kesitlerini ve
sure sinirini asan eserleri ayiklamak.

Tasarim ilkeleri
----------------
* Hizli kontroller (baslik/sanatci/sure) ag beklemeden yapilir.
* Sarki sozu taramasi istege baglidir; soz bulunamazsa veya ag hatasi
  olursa istek varsayilan olarak engellenmez (fail-open) ve durum loglanir.
* Sonuclar surumlu bir onbellekte tutulur; ayni eser icin her istekte
  yeniden aga cikilmaz.
* Kullaniciya gosterilen metinler IRC renk kodu icermez; renklendirmeyi
  cagiran taraf yapar.
"""

import json
import os
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from urllib.parse import quote

try:
    import requests
except Exception:  # pragma: no cover - requests zaten proje bagimliligi
    requests = None

from core.app_paths import data_dir
from core.settings_store import load_config


# --------------------------------------------------------------------------
# Ayarlar / sabitler
# --------------------------------------------------------------------------

_HEADERS = {
    "User-Agent": "OkeyRadyoV37/1.0 (+https://tempocast.net)",
    "Accept": "application/json",
}

_HTTP_TIMEOUT = 6.0
_AG_BUTCE = 14.0
_AG_SEM = threading.Semaphore(2)

# Onbellek: ayni eser icin tekrar tekrar aga cikmayi onler.
_CACHE_SURUM = "2026-12-09-1"
_CACHE_MAX = 600
_CACHE_TTL_TEMIZ = 30 * 24 * 3600
_CACHE_TTL_SOZ_YOK = 24 * 3600
_CACHE_LOCK = threading.RLock()
_CACHE = None
_CACHE_YUKLENDI = False

_KATEGORI_ADI = {
    "kufur": "küfür/argo",
    "hakaret": "hakaret",
    "cinsel": "cinsel içerik",
    "siyasi": "siyasi içerik",
    "spor": "spor içeriği",
    "siddet": "şiddet/tehdit içeriği",
    "film": "film/dizi/kahkaha kesiti",
    "uzun": "süre sınırı",
    "ozel": "özel kural",
}


# --------------------------------------------------------------------------
# Metin normalizasyonu
# --------------------------------------------------------------------------

_TRANS = str.maketrans("ıİğĞşŞçÇöÖüÜâîû", "iIgGsScCoOuUaiu")
_LEET = str.maketrans("0134578!@$", "oiesatbias")


def _norm(metin):
    """Turkce karakterleri sadeleştirip kucuk harfe cevirir."""
    t = str(metin or "")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.translate(_TRANS).lower()


def _leet(metin):
    """Harflere benzeyen rakam/isaretleri cozer, tekrar harfleri kisaltir."""
    t = str(metin or "").translate(_LEET)
    t = re.sub(r"([a-z])\1+", r"\1", t)
    return _norm(t)


def _tokens(metin):
    return [t for t in re.split(r"[^a-z0-9]+", metin or "") if t]


def _ifade_var(metin, ifade):
    """Ifadeyi kelime siniriyla arar (alt kelime eslesmesini onler)."""
    if not metin or not ifade:
        return False
    desen = r"(?<![a-z0-9])" + re.escape(ifade) + r"(?![a-z0-9])"
    return re.search(desen, metin) is not None


# --------------------------------------------------------------------------
# Filtre sozlukleri
# --------------------------------------------------------------------------

# Agir kufur: sarki sozlerinde gecerse eser dogrudan reddedilir.
_KUFUR = {
    "amk", "amq", "amina", "amini", "amcik", "amcuk", "amcigi",
    "anani", "anasini", "anana", "sik", "sikti", "siktim", "siktin",
    "sikeyim", "sikerim", "sikecek", "sikerse", "siksin", "sikmis",
    "sikiyor", "sikildi", "sikildim", "sikilecek", "sikmek", "sikme",
    "siktir", "siktirir", "siktirme", "sikis", "sikisi", "sikisiyor",
    "orospu", "orospuluk", "orospuvar", "pezevenk", "pezeveng",
    "pezevenglik", "pust", "ibne", "gavat", "gavatlik", "kaltak",
    "kahpe", "fahise", "yarrak", "yarram", "yarragi", "gotu", "gotune",
    "gotluk", "kic", "kici", "kicini", "kicima", "koyayim", "koyim",
    # Ingilizce agir kufurler (yabanci sarkilar icin).
    "fuck", "fucking", "fucked", "fucker", "shit", "bullshit", "bitch",
    "bitches", "asshole", "motherfucker", "cunt", "whore", "slut",
    "nigga", "nigger",
}

# Yalnizca bu koklerle baslayan kelimeler kufur sayilir. Boylece
# "sikinti", "sikilastirma" gibi masum kelimeler yakalanmaz.
_KUFUR_KOK = (
    "siktir", "sikey", "siker", "sikti", "sikme", "sikmis", "sikiy",
    "sikec", "sikers", "siksin", "orospu", "pezev", "yarra", "amcik",
    "amcuk", "gavat", "fahis",
)

# Dogrudan hakaret sayilan agir kelimeler.
_HAKARET = {
    "serefsiz", "namussuz", "haysiyetsiz", "sahtekar", "alcak",
    "kaltak", "kahpe", "fahise", "pezevenk", "orospu", "ibne", "pust",
    "gavat", "yavsak", "rezil",
}

# Hafif/argo kelimeler: varsayilan olarak kapali, ayardan acilabilir.
_HAFIF = {
    "salak", "aptal", "ahmak", "budala", "sersem", "dangalak",
    "gerizekali", "embesil", "moron", "domuz", "kopek", "esek",
    "terbiyesiz", "ahlaksiz", "hain", "soysuz",
}

# Siyasi isimler/partiler. "ozel", "yavas", "babacan", "gulen" gibi
# gunluk kelimelerle cakisan kisa adlar tek basina degil, tam adla aranir.
_SIYASI = {
    "akp", "chp", "mhp", "hdp", "ysp", "tkp", "pkk", "pyd", "ypg",
    "bbp", "erdogan", "kilicdaroglu", "demirtas", "perincek", "aksener",
    "davutoglu", "ocalan", "imamoglu", "cumhurbaskani",
    "cumhurbaskanligi", "basbakan", "basbakanlik", "milletvekili",
    "darbe", "darbeci", "putin", "trump", "biden", "zelensky",
    "fetullah", "feto",
}

# Spor: takim adlari ve belirgin spor kelimeleri.
_SPOR = {
    "fenerbahce", "galatasaray", "besiktas", "trabzonspor", "sivasspor",
    "konyaspor", "kasimpasa", "basaksehir", "alanyaspor", "ankaragucu",
    "kayserispor", "hatayspor", "gaziantepspor", "eyupspor", "rizespor",
    "futbol", "futbolcu", "taraftar", "sampiyon", "derbi", "tribun",
    "fb", "gs", "bjk", "cimbom",
}

# Cinsel icerik.
_CINSEL = {
    "porn", "porno", "pornocu", "seks", "sex", "sexs", "erotik",
    "masturb", "orgazm", "vajina", "penis", "bdsm", "escort",
    "striptiz", "nude", "nudes", "ciplak", "topless", "tecavuz",
    "tecavuzcu", "genelev", "fahise",
}

# Siddet/tehdit: az sayida, tartismasiz kelime.
_SIDDET = {"katliam", "soykirim", "teror", "terorist"}

# Tam ifade olarak aranan siyasi adlar.
_SIYASI_IFADE = (
    "ak parti", "iyi parti", "zafer partisi", "dem partisi",
    "memleket partisi", "yeniden refah", "buyuk birlik partisi",
    "milliyetci hareket partisi", "cumhuriyet halk partisi",
    "adalet ve kalkinma partisi", "saadet partisi", "deva partisi",
    "gelecek partisi", "vatan partisi", "demokratik sol parti",
    "recep tayyip erdogan",
    "tayyip erdogan", "kemal kilicdaroglu", "devlet bahceli",
    "selahattin demirtas", "dogu perincek", "meral aksener",
    "ali babacan", "ahmet davutoglu", "abdullah ocalan",
    "fethullah gulen", "ekrem imamoglu", "mansur yavas",
    "ozgur ozel", "muharrem ince", "binali yildirim",
    "suleyman soylu",
)

# Spor ifadeleri.
_SPOR_IFADE = (
    "spor marsi", "takim marsi", "futbol marsi", "derbi marsi",
    "tribun marsi", "taraftar sarkisi", "spor sarkisi", "kulup sarkisi",
)

# Film / dizi / kahkaha kesiti gostergeleri.
_FILM_GUCLU = (
    "kesit", "kahkaha", "skec", "komik anlar", "gulme krizi",
    "film sahnesi", "dizi sahnesi", "bolum",
)
_FILM_ANA = ("film", "dizi")
_FILM_EK = (
    "full", "tam", "kesit", "sahne", "bolum", "kahkaha", "komik",
)
_UZUN_MIX = ("mix", "album", "derleme", "saat", "saatlik")

_IFADELER = {
    "siyasi": _SIYASI_IFADE,
    "spor": _SPOR_IFADE,
}


# --------------------------------------------------------------------------
# Yardimci ayar okuyuculari
# --------------------------------------------------------------------------

def _ayarlar():
    try:
        cfg = load_config() or {}
        if isinstance(cfg, dict):
            return cfg.get("dj", {}) or {}
    except Exception:
        pass
    return {}


def _ayar_bool(cfg, anahtar, varsayilan):
    deger = cfg.get(anahtar, varsayilan)
    if isinstance(deger, str):
        return deger.strip().lower() not in (
            "", "0", "false", "hayir", "hayır", "no", "off")
    return bool(deger)


def _ayar_int(cfg, anahtar, varsayilan):
    try:
        return int(cfg.get(anahtar, varsayilan))
    except Exception:
        return varsayilan


def maks_sure_dk():
    """Ayardaki en fazla eser suresi (dakika)."""
    return max(1, min(30, _ayar_int(
        _ayarlar(), "sarki_guvenlik_max_dk", 7)))


def maks_sure_sn():
    return maks_sure_dk() * 60


# --------------------------------------------------------------------------
# Onbellek
# --------------------------------------------------------------------------

def _veri_dir():
    try:
        return data_dir()
    except Exception:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _cache_yolu():
    return os.path.join(_veri_dir(), "sarki_tarama_cache.json")


def _cache_yukle():
    global _CACHE, _CACHE_YUKLENDI
    if _CACHE_YUKLENDI and isinstance(_CACHE, dict):
        return _CACHE
    _CACHE_YUKLENDI = True
    _CACHE = {}
    try:
        with open(_cache_yolu(), "r", encoding="utf-8") as f:
            veri = json.load(f)
        if (isinstance(veri, dict)
                and veri.get("surum") == _CACHE_SURUM
                and isinstance(veri.get("kayitlar"), dict)):
            _CACHE = veri["kayitlar"]
    except Exception:
        pass
    return _CACHE


def _cache_yaz():
    with _CACHE_LOCK:
        veri = {"surum": _CACHE_SURUM, "kayitlar": _CACHE or {}}
        try:
            yol = _cache_yolu()
            os.makedirs(os.path.dirname(yol), exist_ok=True)
            gecici = yol + ".tmp"
            with open(gecici, "w", encoding="utf-8") as f:
                json.dump(veri, f, ensure_ascii=False)
            os.replace(gecici, yol)
        except Exception:
            pass


def _cache_al(anahtar):
    with _CACHE_LOCK:
        cache = _cache_yukle()
        kayit = cache.get(anahtar)
        if not isinstance(kayit, dict):
            return None
        durum = kayit.get("durum")
        ttl = (_CACHE_TTL_SOZ_YOK
               if durum in ("soz_yok", "enstrumantal")
               else _CACHE_TTL_TEMIZ)
        if time.time() - float(kayit.get("ts", 0)) > ttl:
            cache.pop(anahtar, None)
            _cache_yaz()
            return None
        return dict(kayit)


def _cache_koy(anahtar, durum, **ek):
    with _CACHE_LOCK:
        cache = _cache_yukle()
        kayit = {"ts": time.time(), "durum": durum}
        kayit.update(ek)
        cache[anahtar] = kayit
        if len(cache) > _CACHE_MAX:
            fazla = len(cache) - _CACHE_MAX
            for eski in sorted(cache, key=lambda k: cache[k].get("ts", 0))[:fazla]:
                cache.pop(eski, None)
        _cache_yaz()


def _cache_anahtari(artist, title, sure):
    try:
        dilim = int(sure) // 15 if sure else 0
    except Exception:
        dilim = 0
    return "%s|%s|%d" % (_norm(artist), _norm(title), dilim)


# --------------------------------------------------------------------------
# Tarama
# --------------------------------------------------------------------------

def _ozel_kurallar():
    """Ayarlardaki kullanici kurallarini (kurallarim.txt) dondurur."""
    try:
        from core.ai_bot import load_rules
        return [(_norm(x), x) for x in load_rules() if str(x).strip()]
    except Exception:
        return []


def _tara_metin(metin, hafif=False):
    """Metinde kufur/hakaret/siyasi/spor/cinsel icerik arar."""
    if not metin:
        return None
    kurallar = None
    for parca in (_norm(metin), _leet(metin)):
        for tok in _tokens(parca):
            if tok in _KUFUR:
                return ("kufur", tok)
            if tok in _HAKARET:
                return ("hakaret", tok)
            if tok in _CINSEL:
                return ("cinsel", tok)
            if tok in _SIYASI:
                return ("siyasi", tok)
            if tok in _SPOR:
                return ("spor", tok)
            if tok in _SIDDET:
                return ("siddet", tok)
            if hafif and tok in _HAFIF:
                return ("hakaret", tok)
            for kok in _KUFUR_KOK:
                if tok.startswith(kok):
                    return ("kufur", tok)
        for kategori, ifadeler in _IFADELER.items():
            for ifade in ifadeler:
                if _ifade_var(parca, ifade):
                    return (kategori, ifade)
    if kurallar is None:
        kurallar = _ozel_kurallar()
    duz = _norm(metin)
    kural_tokenleri = set(_tokens(duz))
    for kural_norm, kural in kurallar:
        if not kural_norm:
            continue
        if " " in kural_norm:
            if _ifade_var(duz, kural_norm):
                return ("ozel", kural)
        elif kural_norm in kural_tokenleri:
            return ("ozel", kural)
    return None


def _film_dizi_tespit(metin, sure=None):
    """Film/dizi/kahkaha kesiti veya cok uzun mix gostergesi arar."""
    m = _norm(metin)
    if not m:
        return None
    for ifade in _FILM_GUCLU:
        if _ifade_var(m, ifade):
            return ifade
    for tok in _tokens(m):
        for kok in ("kesit", "kahkaha", "skec"):
            if tok.startswith(kok):
                return tok
    if any(_ifade_var(m, k) for k in _FILM_ANA):
        try:
            if sure and int(sure) > 12 * 60:
                return "film/dizi"
        except Exception:
            pass
        if any(_ifade_var(m, k) for k in _FILM_EK):
            return "film/dizi"
    try:
        if sure and int(sure) > 20 * 60:
            if any(_ifade_var(m, k) for k in _UZUN_MIX):
                return "uzun mix"
    except Exception:
        pass
    return None


# --------------------------------------------------------------------------
# Sarki sozu saglayicilari
# --------------------------------------------------------------------------

def _sorgu_temizle(baslik):
    """YouTube basligindaki susleri temizler (official video, lyrics...)."""
    t = str(baslik or "")
    t = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", t)
    t = re.sub(
        r"(?i)\b(official|video|music|lyrics?|audio|remastered|hd|4k|"
        r"clip|klip|cover|live|canli)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip(" -_")


def _sanatci_temizle(artist):
    a = str(artist or "").strip()
    a = re.sub(r"(?i)\s*-\s*topic\s*$", "", a)
    return re.sub(r"\s+", " ", a).strip(" -_")


def _arama_adaylari(artist, title):
    """Sarki sozu aramasi icin olasi (sanatci, eser) ciftleri."""
    a = _sanatci_temizle(artist)
    t = _sorgu_temizle(title)
    adaylar = []
    if t:
        adaylar.append((a, t))
    if " - " in t:
        sol, sag = [x.strip() for x in t.split(" - ", 1)]
        if sol and sag:
            adaylar.append((sol, sag))
    if t and t != str(title or "").strip():
        adaylar.append((a, t))
    cikti = []
    gorulen = set()
    for sanatci, eser in adaylar:
        anahtar = (_norm(sanatci), _norm(eser))
        if eser and anahtar not in gorulen:
            gorulen.add(anahtar)
            cikti.append((sanatci, eser))
    return cikti[:3]


def _http_json(url, params=None):
    if requests is None:
        return None
    try:
        yanit = requests.get(
            url, params=params, headers=_HEADERS,
            timeout=_HTTP_TIMEOUT)
        if yanit.status_code != 200:
            return None
        return yanit.json()
    except Exception as exc:
        _log("AG HATASI | %s | %s" % (url, str(exc)[:160]))
        return None


def _synced_temizle(metin):
    if not metin:
        return ""
    return re.sub(r"\[[^\]]*\]", " ", str(metin)).strip()


def _lrclib(artist, title, sure=None):
    params = {"track_name": title}
    if artist:
        params["artist_name"] = artist
    veri = _http_json("https://lrclib.net/api/search", params)
    if not isinstance(veri, list):
        return None
    en_iyi = None
    en_iyi_puan = -1
    for kayit in veri:
        if not isinstance(kayit, dict):
            continue
        duz = kayit.get("plainLyrics") or _synced_temizle(
            kayit.get("syncedLyrics"))
        enstrumantal = bool(kayit.get("instrumental"))
        if not duz and not enstrumantal:
            continue
        puan = 0
        kayit_eser = _norm(kayit.get("trackName", ""))
        kayit_sanatci = _norm(kayit.get("artistName", ""))
        if kayit_eser == _norm(title):
            puan += 4
        elif _norm(title) and _norm(title) in kayit_eser:
            puan += 2
        if artist:
            if kayit_sanatci == _norm(artist):
                puan += 3
            elif _norm(artist) and _norm(artist) in kayit_sanatci:
                puan += 1
        kayit_sure = kayit.get("duration")
        if (sure and isinstance(kayit_sure, (int, float))
                and abs(int(kayit_sure) - int(sure)) <= 10):
            puan += 3
        if puan > en_iyi_puan:
            en_iyi_puan = puan
            en_iyi = {
                "lyrics": duz or "",
                "source": "LRCLIB",
                "duration": (int(kayit_sure)
                             if isinstance(kayit_sure, (int, float))
                             and kayit_sure else None),
                "instrumental": enstrumantal,
            }
    # Cok zayif eslesmelerde yanlis sarkinin sozlerini taramamak icin
    # en az bir anlamli baslik/sanatci/sure uyumu aranir.
    return en_iyi if en_iyi_puan >= 3 else None


def _lyrics_ovh(artist, title):
    if not artist or not title:
        return None
    url = ("https://api.lyrics.ovh/v1/%s/%s"
           % (quote(artist, safe=""), quote(title, safe="")))
    veri = _http_json(url)
    if not isinstance(veri, dict):
        return None
    soz = str(veri.get("lyrics") or "")
    if not soz.strip() or "no lyrics found" in soz.lower():
        return None
    return {
        "lyrics": soz,
        "source": "lyrics.ovh",
        "duration": None,
        "instrumental": False,
    }


def _soz_bul(artist, title, sure=None):
    """Once LRCLIB, sonra lyrics.ovh ile soz bulmayi dener."""
    if not str(title or "").strip():
        return None
    adaylar = _arama_adaylari(artist, title)
    if not adaylar:
        return None
    baslangic = time.time()
    with _AG_SEM:
        for sanatci, eser in adaylar[:2]:
            if time.time() - baslangic > _AG_BUTCE:
                break
            sonuc = _lrclib(sanatci, eser, sure)
            if sonuc:
                return sonuc
        for sanatci, eser in adaylar[:1]:
            if time.time() - baslangic > _AG_BUTCE:
                break
            sonuc = _lyrics_ovh(sanatci, eser)
            if sonuc:
                return sonuc
    return None


# --------------------------------------------------------------------------
# Dis API
# --------------------------------------------------------------------------

@dataclass
class TaramaSonucu:
    uygun: bool = True
    kategori: str = ""
    eslesen: str = ""
    neden: str = ""
    sure: int | None = None
    soz_bulundu: bool = False
    soz_kaynagi: str = ""
    soz_yok: bool = False
    enstrumantal: bool = False
    atlandi: bool = False
    onbellek: bool = False


def _sure_int(sure):
    try:
        deger = int(sure)
        return deger if deger > 0 else None
    except Exception:
        return None


def _yasak(kategori, eslesen, sure=None):
    return TaramaSonucu(
        uygun=False,
        kategori=kategori,
        eslesen=str(eslesen or ""),
        neden=_KATEGORI_ADI.get(kategori, "uygunsuz içerik"),
        sure=sure,
    )


def neden_metni(sonuc):
    """Kullaniciya gosterilecek kisa, renksiz Turkce neden metni."""
    if sonuc.kategori == "uzun":
        try:
            dk = max(1, int((sonuc.sure or 0) // 60))
        except Exception:
            dk = 0
        return ("bu eser %d dakika sürüyor; en fazla %d dakika olabilir"
                % (dk, maks_sure_dk()))
    ad = _KATEGORI_ADI.get(sonuc.kategori, "uygunsuz içerik")
    return "bu eser %s içeriyor" % ad


def tara(query, title, artist="", sure=None, bildirim=None):
    """Eseri indirmeden once tarar.

    `bildirim`: sarki sozu icin aga cikilmadan hemen once cagrilir. Panel
    burada kanala "Eser taranıyor..." mesajini gonderir.
    """
    cfg = _ayarlar()
    if not _ayar_bool(cfg, "sarki_guvenlik", True):
        return TaramaSonucu(uygun=True, atlandi=True, sure=_sure_int(sure))

    sure_i = _sure_int(sure)
    hafif = _ayar_bool(cfg, "sarki_guvenlik_hafif", False)
    metin = " ".join(str(x) for x in (title, artist, query) if x)

    # 1) Baslik/sanatci/istek metninde hizli tarama.
    isabet = _tara_metin(metin, hafif=hafif)
    if isabet:
        return _yasak(isabet[0], isabet[1], sure_i)

    # 2) Film/dizi/kahkaha kesiti.
    if _ayar_bool(cfg, "sarki_guvenlik_film", True):
        film = _film_dizi_tespit(metin, sure_i)
        if film:
            return _yasak("film", film, sure_i)

    # 3) Sure siniri.
    sinir = maks_sure_sn()
    if sure_i and sure_i > sinir:
        return _yasak("uzun", "%d sn" % sure_i, sure_i)

    # 4) Sarki sozu taramasi kapaliysa burada bitir.
    if not _ayar_bool(cfg, "sarki_guvenlik_soz", True):
        return TaramaSonucu(uygun=True, atlandi=True, sure=sure_i)

    anahtar = _cache_anahtari(artist, title, sure_i)
    onbellek = _cache_al(anahtar)
    if onbellek:
        durum = onbellek.get("durum")
        if durum == "yasak":
            sonuc = _yasak(
                onbellek.get("kategori", ""),
                onbellek.get("eslesen", ""),
                onbellek.get("sure") or sure_i)
            sonuc.onbellek = True
            return sonuc
        if durum in ("temiz", "soz_yok", "enstrumantal"):
            sonuc = TaramaSonucu(
                uygun=True,
                sure=onbellek.get("sure") or sure_i,
                soz_bulundu=(durum == "temiz"),
                soz_kaynagi=onbellek.get("kaynak", ""),
                soz_yok=(durum == "soz_yok"),
                enstrumantal=(durum == "enstrumantal"),
                atlandi=(durum == "soz_yok"),
            )
            sonuc.onbellek = True
            return sonuc

    # 5) Sarki sozunu bul ve tara.
    if callable(bildirim):
        try:
            bildirim()
        except Exception:
            pass

    soz = _soz_bul(artist, title, sure_i)
    if soz is None:
        _log("SOZ YOK | %s - %s | istek=%s" % (artist, title, query))
        _cache_koy(anahtar, "soz_yok")
        return TaramaSonucu(
            uygun=True, sure=sure_i, soz_yok=True, atlandi=True,
            neden="söz bulunamadı")

    soz_sure = _sure_int(soz.get("duration")) or sure_i
    if soz_sure and soz_sure > sinir:
        _cache_koy(anahtar, "yasak", kategori="uzun",
                   eslesen="%d sn" % soz_sure, sure=soz_sure,
                   kaynak=soz.get("source", ""))
        _log("YASAK/uzun | %s | %s - %s | %d sn"
             % (query, artist, title, soz_sure))
        return _yasak("uzun", "%d sn" % soz_sure, soz_sure)

    if soz.get("instrumental"):
        _cache_koy(anahtar, "enstrumantal", sure=soz_sure,
                   kaynak=soz.get("source", ""))
        return TaramaSonucu(
            uygun=True, sure=soz_sure, enstrumantal=True,
            soz_kaynagi=soz.get("source", ""))

    isabet = _tara_metin(soz.get("lyrics", ""), hafif=hafif)
    if isabet:
        _cache_koy(anahtar, "yasak", kategori=isabet[0],
                   eslesen=isabet[1], sure=soz_sure,
                   kaynak=soz.get("source", ""))
        _log("YASAK | %s | %s - %s | %s:%s | kaynak=%s"
             % (query, artist, title, isabet[0], isabet[1],
                soz.get("source", "")))
        return _yasak(isabet[0], isabet[1], soz_sure)

    _cache_koy(anahtar, "temiz", sure=soz_sure,
               kaynak=soz.get("source", ""))
    _log("TEMIZ | %s | %s - %s | kaynak=%s"
         % (query, artist, title, soz.get("source", "")))
    return TaramaSonucu(
        uygun=True, sure=soz_sure, soz_bulundu=True,
        soz_kaynagi=soz.get("source", ""))


# --------------------------------------------------------------------------
# Log
# --------------------------------------------------------------------------

def _log(mesaj):
    try:
        yol = os.path.join(_veri_dir(), "sarki_guvenlik.log")
        try:
            if os.path.isfile(yol) and os.path.getsize(yol) > 512 * 1024:
                os.replace(yol, yol + ".1")
        except Exception:
            pass
        with open(yol, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (
                time.strftime("%Y-%m-%d %H:%M:%S"), str(mesaj)[:2000]))
    except Exception:
        pass
