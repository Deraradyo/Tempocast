
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unicodedata
import uuid

try:
    from yt_dlp import YoutubeDL
except Exception:
    YoutubeDL = None


class _NullLogger:

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


class _NullStream:

    def write(self, *args, **kwargs):
        return (len(args[0]) if args and args[0] else 0)

    def flush(self, *args, **kwargs):
        pass


if sys.stdout is None:
    sys.stdout = _NullStream()
if sys.stderr is None:
    sys.stderr = _NullStream()


_DOWNLOAD_LOCK = threading.Semaphore(3)


# YouTube bot dogrulamasini asmak icin denenecek istemciler. None = yt-dlp'nin
# kendi varsayilan istemcileri (cerez varsa oturum acmis istemciler dahil).
_ISTEMCILER = (None, "tv_simply", "visionos", "web_safari")

# Cerez okunacak tarayicilar (kurulu olanlar one alinir).
_TARAYICILAR = ("edge", "chrome", "firefox", "brave", "opera", "vivaldi")

# Son basarili yontem: sonraki aramalarda once o denenir.
_STRATEJI = None
_STRATEJI_LOCK = threading.Lock()

# Bot korumasi disindaki hatalarda tum istemcileri denemek gereksizdir.
_BOT_ISARETLERI = (
    "sign in to confirm", "not a bot", "use --cookies", "confirm you",
    "bot", "429", "too many requests",
)

# Cerez okunamadi / kilitli hatalarinda bir sonraki tarayiciyi denemek
# gerekir; bu hatalar "video yok" hatasi gibi kesin degildir.
_CEREZ_ISARETLERI = (
    "cookie", "cerez", "decrypt", "could not copy", "database",
)

# YouTube bot duvarina takildiginda bir sure SoundCloud'a oncelik verilir.
_YT_BOT_SURESI = 300.0
_YT_BOT_UNTIL = 0.0


def _veri_dir():
    try:
        from core.app_paths import data_dir
        return data_dir()
    except Exception:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _program_dir():
    try:
        from core.app_paths import app_dir
        return app_dir()
    except Exception:
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _log(mesaj):
    """YouTube/SoundCloud hatalarini veri klasorundeki loga yazar."""
    try:
        yol = os.path.join(_veri_dir(), "yt_hata.log")
        try:
            if os.path.isfile(yol) and os.path.getsize(yol) > 512 * 1024:
                os.replace(yol, yol + ".1")
        except Exception:
            pass
        with open(yol, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                   str(mesaj)[:2000]))
    except Exception:
        pass


def _ayardaki_cerez():
    """Ayarlardan secilen cookies.txt yolunu dondurur."""
    try:
        from core.settings_store import load_config
        dj = (load_config() or {}).get("dj", {}) or {}
        yol = str(dj.get("youtube_cookies") or "").strip()
        if yol and os.path.isfile(yol) and os.path.getsize(yol) > 20:
            return yol
    except Exception:
        pass
    return None


def cerez_dosyasi():
    """Kullanilabilir Netscape cookies.txt dosyasini bulur.

    Sirayla: ayarlarda secilen dosya, veri klasoru, program klasoru,
    C:\\istekler ve kullanici ana klasoru.
    """
    adaylar = []
    secili = _ayardaki_cerez()
    if secili:
        adaylar.append(secili)
    adaylar += [
        os.path.join(_veri_dir(), "cookies.txt"),
        os.path.join(_veri_dir(), "cerez.txt"),
        os.path.join(_program_dir(), "cookies.txt"),
        os.path.join(_program_dir(), "cerez.txt"),
        os.path.join(r"C:\istekler", "cookies.txt"),
        os.path.join(os.path.expanduser("~"), "cookies.txt"),
    ]
    gorulen = set()
    for yol in adaylar:
        try:
            yol = os.path.abspath(yol)
            if yol in gorulen:
                continue
            gorulen.add(yol)
            if os.path.isfile(yol) and os.path.getsize(yol) > 20:
                return yol
        except Exception:
            continue
    return None


def _kurulu_tarayicilar():
    """Sistemde kurulu gorunen tarayicilari oncelik sirasiyla dondurur."""
    yerel = os.environ.get("LOCALAPPDATA") or ""
    appdata = os.environ.get("APPDATA") or ""
    yollar = {
        "edge": os.path.join(yerel, "Microsoft", "Edge", "User Data"),
        "chrome": os.path.join(yerel, "Google", "Chrome", "User Data"),
        "firefox": os.path.join(appdata, "Mozilla", "Firefox", "Profiles"),
        "brave": os.path.join(yerel, "BraveSoftware", "Brave-Browser",
                              "User Data"),
        "opera": os.path.join(appdata, "Opera Software", "Opera Stable"),
        "vivaldi": os.path.join(yerel, "Vivaldi", "User Data"),
    }
    bulunan = [ad for ad in _TARAYICILAR if os.path.isdir(yollar.get(ad, ""))]
    return bulunan


def _denemeler():
    """Cerez/istemci denemelerini oncelik sirasina gore uretir."""
    denemeler = []
    cerez = cerez_dosyasi()
    if cerez:
        denemeler.append({"tur": "dosya", "deger": cerez, "istemci": None})
    for tarayici in _kurulu_tarayicilar():
        denemeler.append({"tur": "tarayici", "deger": tarayici,
                          "istemci": None})
    for istemci in _ISTEMCILER:
        denemeler.append({"tur": "yok", "deger": None, "istemci": istemci})

    # Son basarili yontemi basa al.
    with _STRATEJI_LOCK:
        onceki = _STRATEJI
    if onceki:
        for i, d in enumerate(denemeler):
            if d == onceki:
                denemeler.insert(0, denemeler.pop(i))
                break
    return denemeler


def _strateji_kaydet(deneme):
    global _STRATEJI
    with _STRATEJI_LOCK:
        _STRATEJI = dict(deneme)


def _strateji_temizle():
    global _STRATEJI
    with _STRATEJI_LOCK:
        _STRATEJI = None


def _secenekler(deneme):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "nocheckcertificate": True,
        "socket_timeout": 20,
        "retries": 3,
        "fragment_retries": 3,
        "geo_bypass": True,
        "logger": _NullLogger(),
        "progress_hooks": [],
    }
    tur = deneme.get("tur")
    deger = deneme.get("deger")
    if tur == "dosya" and deger:
        opts["cookiefile"] = deger
    elif tur == "tarayici" and deger:
        # ('chrome',) bicimi yt-dlp tarafindan desteklenir.
        opts["cookiesfrombrowser"] = (deger, )
    istemci = deneme.get("istemci")
    if istemci:
        opts["extractor_args"] = {"youtube": {"player_client": [istemci]}}
    return opts


def _hata_metni(exc):
    return str(exc or "").replace("\n", " ").strip()[:500]


def _bot_hatasi_mi(mesaj):
    m = str(mesaj or "").lower()
    return any(isaret in m for isaret in _BOT_ISARETLERI)


def _devam_et_mi(mesaj):
    """Bir sonraki cerez/istemci denemesinin ise yarayabilecegi hatalar."""
    m = str(mesaj or "").lower()
    if any(isaret in m for isaret in _BOT_ISARETLERI):
        return True
    return any(isaret in m for isaret in _CEREZ_ISARETLERI)


def _yt_bot_aktif():
    return time.monotonic() < _YT_BOT_UNTIL


def _yt_bot_isaretle():
    global _YT_BOT_UNTIL
    _YT_BOT_UNTIL = time.monotonic() + _YT_BOT_SURESI


def _deneme_ozeti(deneme):
    parca = []
    tur = deneme.get("tur")
    if tur == "dosya":
        parca.append("cerez=%s" % os.path.basename(deneme.get("deger") or ""))
    elif tur == "tarayici":
        parca.append("cerez=%s" % deneme.get("deger"))
    else:
        parca.append("cerez=yok")
    parca.append("istemci=%s" % (deneme.get("istemci") or "default"))
    return " ".join(parca)


def _calistir(kaynak, src, indirme, out_dir, baslik=None):
    """Verilen kaynak icin cerez/istemci denemelerini sirayla uygular."""
    if YoutubeDL is None:
        raise RuntimeError("yt-dlp yuklu degil")

    if kaynak == "soundcloud":
        # SoundCloud YouTube bot korumasindan etkilenmez; tek deneme yeter.
        denemeler = [{"tur": "yok", "deger": None, "istemci": None}]
    else:
        denemeler = _denemeler()

    son_hata = None
    denenen = []
    for deneme in denemeler:
        denenen.append(_deneme_ozeti(deneme))
        opts = _secenekler(deneme)
        if indirme:
            opts.update(_indirme_secenekleri(out_dir, baslik))
        try:
            with YoutubeDL(opts) as ydl:
                sonuc = ydl.extract_info(src, download=bool(indirme))
            _strateji_kaydet(deneme)
            return sonuc
        except Exception as exc:
            son_hata = exc
            mesaj = _hata_metni(exc)
            _log("deneme: %s -> %s" % (_deneme_ozeti(deneme), mesaj))
            if kaynak == "youtube" and not _devam_et_mi(mesaj):
                # Bot korumasi/cerez hatasi degil (video yok, URL
                # gecersiz...): diger istemciler sonucu degistirmez.
                break

    _strateji_temizle()
    if son_hata is not None:
        raise RuntimeError(_hata_metni(son_hata))
    raise RuntimeError("Kaynak bulunamadi")


def _indirme_secenekleri(out_dir, baslik=None):
    ffmpeg = _ffmpeg_exe()
    sablon = "%(title).60s.%(ext)s"
    if baslik:
        guvenli = ascii_basename(baslik) or "sarki"
        sablon = guvenli + ".%(ext)s"
    opts = {
        "format": ("bestaudio[ext=m4a]/bestaudio[ext=mp4]/"
                   "bestaudio[ext=webm]/bestaudio/best"),
        "outtmpl": os.path.join(out_dir, sablon),
        "noprogress": True,
        "ratelimit": 1024 * 1024,
        "throttledratelimit": 100 * 1024,
        "concurrent_fragment_downloads": 1,
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "2",
        }],
    }
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    return opts


def _ffmpeg_exe():
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    except Exception:
        pass
    return None


def _paketle(info):
    info = info or {}
    title = info.get("title")
    url = info.get("webpage_url")
    if not title or not url:
        return None
    dur = info.get("duration")
    if not isinstance(dur, (int, float)) or dur <= 0:
        dur = None
    else:
        dur = int(dur)
    artist = (info.get("uploader") or info.get("artist")
              or info.get("creator") or "")
    return (str(title), str(url), dur, str(artist))


def _arama(kaynak, query):
    if not query or not str(query).strip():
        return None
    src = str(query).strip()
    if not _is_url(src):
        onek = "scsearch1:" if kaynak == "soundcloud" else "ytsearch1:"
        src = onek + src
    try:
        info = _calistir(kaynak, src, False, None)
    except Exception as exc:
        raise RuntimeError(_hata_metni(exc))
    if info is None:
        return None
    if "entries" in info:
        for entry in (info.get("entries") or []):
            r = _paketle(entry)
            if r:
                return r
        return None
    return _paketle(info)


def search_youtube(query):
    """YouTube'da arar; bot korumasi varsa cerez/istemci dener."""
    return _arama("youtube", query)


def search_soundcloud(query):
    """SoundCloud'da arar (YouTube'un yedek kaynagi)."""
    return _arama("soundcloud", query)


def search_song(query):
    """Once YouTube, olmazsa SoundCloud'da arar.

    YouTube bot duvarina takilirsa bir sure SoundCloud once denenir; boylece
    her aramada uzun bot denemeleriyle vakit kaybedilmez.
    """
    yt_hata = None

    def _youtube():
        nonlocal yt_hata
        try:
            sonuc = search_youtube(query)
            if sonuc:
                return sonuc
        except Exception as exc:
            yt_hata = _hata_metni(exc)
            if _bot_hatasi_mi(yt_hata):
                _yt_bot_isaretle()
            _log("YouTube arama basarisiz (%s): %s" % (query, yt_hata))
        return None

    def _soundcloud():
        try:
            sonuc = search_soundcloud(query)
            if sonuc:
                _log("yedek kaynak kullanildi (SoundCloud): %s" % query)
                return sonuc
        except Exception as exc:
            _log("SoundCloud arama basarisiz (%s): %s"
                 % (query, _hata_metni(exc)))
        return None

    if _yt_bot_aktif():
        sonuc = _soundcloud()
        if sonuc:
            return sonuc
        sonuc = _youtube()
        if sonuc:
            return sonuc
    else:
        sonuc = _youtube()
        if sonuc:
            return sonuc
        sonuc = _soundcloud()
        if sonuc:
            return sonuc

    if yt_hata:
        raise RuntimeError(yt_hata)
    return None


def _indir(kaynak, url, out_dir, baslik=None):
    if YoutubeDL is None:
        raise RuntimeError("yt-dlp yuklu degil")
    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception:
        return None

    tmp = None
    try:
        tmp = tempfile.mkdtemp(prefix="cal_", dir=out_dir)
        _calistir(kaynak, url, True, tmp, baslik)
    except Exception as exc:
        _log("%s indirme basarisiz (%s): %s" % (kaynak, url,
                                                _hata_metni(exc)))
        if tmp:
            _rmtree(tmp)
        return None

    try:
        src = _find_audio(tmp)
        if not src or not _is_valid_audio(src):
            return None
        base = ascii_basename(os.path.splitext(os.path.basename(src))[0])
        dest = os.path.join(out_dir, f"{base} - {uuid.uuid4().hex[:6]}.mp3")
        shutil.move(src, dest)
        return dest if os.path.isfile(dest) else None
    except Exception:
        return None
    finally:
        if tmp:
            _rmtree(tmp)


def download_youtube(url, out_dir, baslik=None):
    return _indir("youtube", url, out_dir, baslik)


def download_soundcloud(url, out_dir, baslik=None):
    return _indir("soundcloud", url, out_dir, baslik)


def download_song(url, out_dir, sorgu=None, baslik=None):
    """Eseri indirir; kaynak hata verirse diger kaynaktan yedek indirir."""
    if not url:
        return None
    url = str(url)
    kaynak = "soundcloud" if "soundcloud.com" in url.lower() else "youtube"
    yol = (_indir(kaynak, url, out_dir, baslik)
           if kaynak == "youtube"
           else _indir("soundcloud", url, out_dir, baslik))
    if yol:
        return yol

    arama = (baslik or sorgu or "").strip()
    if not arama:
        return None
    try:
        if kaynak == "youtube":
            yedek = search_soundcloud(arama)
            if yedek:
                _log("indirme yedegi (SoundCloud): %s" % arama)
                return _indir("soundcloud", yedek[1], out_dir, baslik)
        else:
            yedek = search_youtube(arama)
            if yedek:
                _log("indirme yedegi (YouTube): %s" % arama)
                return _indir("youtube", yedek[1], out_dir, baslik)
    except Exception as exc:
        _log("yedek indirme basarisiz (%s): %s" % (arama, _hata_metni(exc)))
    return None


def _find_audio(tmp_dir):
    best = None
    best_t = -1
    for name in os.listdir(tmp_dir):
        full = os.path.join(tmp_dir, name)
        try:
            if os.path.isfile(full) and os.path.getsize(full) > 0:
                if name.lower().endswith(".mp3"):
                    return full
                if os.path.getmtime(full) > best_t:
                    best = full
                    best_t = os.path.getmtime(full)
        except Exception:
            continue
    return best


def _is_valid_audio(path):
    if not path or not os.path.isfile(path):
        return False
    try:
        size = os.path.getsize(path)
    except Exception:
        return False
    if size < 40 * 1024:
        return False
    ext = os.path.splitext(path)[1].lower()
    if ext in (".m3u", ".m3u8", ".txt", ".json", ".part"):
        return False
    if not ext == ".mp3":
        return False
    try:
        with open(path, "rb") as f:
            head = f.read(32)
    except Exception:
        return False
    if not head:
        return False
    if b"#EXTM3U" in head or head[:2] == b"##":
        return False
    if head[:3] == b"ID3":
        return True
    if head[:1] == b"\xff":
        return True
    return False


def _rmtree(path):
    try:
        if path:
            shutil.rmtree(path, ignore_errors=True)
    except Exception:
        pass


def _is_url(text):
    t = (text or "").strip().lower()
    return t.startswith("http://") or t.startswith("https://")


def safe_title(title):
    t = re.sub(r"[\\/:*?\"<>|\r\n]+", " ", str(title or ""))
    return re.sub(r"\s+", " ", t).strip()[:80]


_TR_MAP = {
    0x00E7: "c",
    0x00C7: "C",
    0x011F: "g",
    0x011E: "G",
    0x0131: "i",
    0x0130: "I",
    0x00F6: "o",
    0x00D6: "O",
    0x015F: "s",
    0x015E: "S",
    0x00FC: "u",
    0x00DC: "U",
}


def ascii_basename(title):
    t = str(title or "sarki")
    t = "".join(_TR_MAP.get(ord(ch), ch) for ch in t)
    t = unicodedata.normalize("NFKD", t)
    t = t.encode("ascii", "ignore").decode("ascii")
    t = re.sub(r"[^A-Za-z0-9 _.-]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip().strip(".")
    return t[:60] or "sarki"
