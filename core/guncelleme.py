"""GitHub'dan degisen proje dosyalarini RAM disi kalici klasore ceken guncelleme.

Deraradyo/Tempocast main dalindaki agac her acilista kontrol edilir; yalnizca
degisen dosyalar indirilir ve git blob SHA'si ile dogrulanir. Lisans listesi
(k55.txt) diske yazilmaz; lisans anahtari kayit defterinde (k5) tutulur.
"""

import hashlib
import json
import os
import shutil

import requests

_API_URL = ("https://api.github.com/repos/Deraradyo/Tempocast/"
            "git/trees/main?recursive=1")
_RAW_BASE = "https://raw.githubusercontent.com/Deraradyo/Tempocast/main/"
_UA = {"User-Agent": "TEMPOCAST", "Cache-Control": "no-cache"}
_TIMEOUT = 6

KOK = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "TempocastBakim", "guncel")
_SURUM_DOSYASI = os.path.join(KOK, "surum.json")
_STAGING = os.path.join(KOK, "_yeni")


def _izinli(yol):
    """Calisma icin gerekli proje dosyalari; k55.txt ve derleme ciktilari haric."""
    if yol in ("k55.txt", "K55.txt"):
        return False
    if yol.startswith(("build/", "dist/", "__pycache__/", ".pytest_cache/",
                       ".git/", "test/")):
        return False
    if yol.endswith((".spec", ".log")):
        return False
    if yol in ("imzala.bat", "imzala.ps1", "baslat.bat", "version_info.txt"):
        return False
    if (yol == "tempCodeRunnerFile.py"):
        return False
    if (yol.endswith(".py")
            or yol.endswith((".png", ".ico", ".html"))
            or yol == "requirements.txt"):
        return True
    return False


def _blob_sha(icerik, algo="sha256"):
    """Git blob SHA'sini hesaplar (depo sha256 veya sha1 olabilir)."""
    return hashlib.new(
        algo, ("blob %d\0" % len(icerik)).encode("ascii") + icerik).hexdigest()


def _icerik_dogrula(icerik, sha, boyut=None):
    if boyut is not None and len(icerik) != boyut:
        return False
    algo = "sha256" if len(sha or "") > 40 else "sha1"
    try:
        return _blob_sha(icerik, algo) == sha
    except Exception:
        return False


def _surum_oku():
    try:
        with open(_SURUM_DOSYASI, "r", encoding="utf-8") as f:
            v = json.load(f)
        if isinstance(v, dict) and isinstance(v.get("dosyalar"), dict):
            return v
    except Exception:
        pass
    return {"dosyalar": {}, "etag": ""}


def _surum_yaz(veri):
    os.makedirs(KOK, exist_ok=True)
    with open(_SURUM_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(veri, f)


def guncelle():
    """Degisen dosyalari indirir, dogrular ve yerel guncel klasore uygular.

    Ag hatasinda veya dogrulama basarisiz olursa mevcut yerel dosyalar
    bozulmadan False doner.
    """
    yerel = _surum_oku()
    basliklar = dict(_UA)
    if yerel.get("etag"):
        basliklar["If-None-Match"] = yerel["etag"]
    try:
        r = requests.get(_API_URL, headers=basliklar, timeout=_TIMEOUT)
    except requests.exceptions.RequestException:
        return False
    if r.status_code == 304:
        return False
    if r.status_code != 200:
        return False

    try:
        agac = r.json().get("tree", [])
    except Exception:
        return False
    uzak = {e["path"]: e["sha"] for e in agac
            if e.get("type") == "blob" and _izinli(e.get("path", ""))}
    boyutlar = {e["path"]: e.get("size") for e in agac
                if e.get("type") == "blob" and _izinli(e.get("path", ""))}
    if uzak == yerel["dosyalar"]:
        yerel["etag"] = r.headers.get("ETag", "")
        _surum_yaz(yerel)
        return False

    degisen = [p for p, sha in uzak.items()
               if yerel["dosyalar"].get(p) != sha]
    if os.path.isdir(_STAGING):
        shutil.rmtree(_STAGING, ignore_errors=True)
    os.makedirs(_STAGING, exist_ok=True)

    try:
        for yol in degisen:
            yanit = requests.get(
                _RAW_BASE + yol.replace(" ", "%20"),
                headers=_UA, timeout=_TIMEOUT)
            if yanit.status_code != 200:
                return False
            icerik = yanit.content
            if not _icerik_dogrula(icerik, uzak[yol], boyutlar.get(yol)):
                return False
            hedef = os.path.join(_STAGING, yol.replace("/", os.sep))
            os.makedirs(os.path.dirname(hedef), exist_ok=True)
            with open(hedef, "wb") as f:
                f.write(icerik)

        for yol in degisen:
            kaynak = os.path.join(_STAGING, yol.replace("/", os.sep))
            hedef = os.path.join(KOK, yol.replace("/", os.sep))
            os.makedirs(os.path.dirname(hedef), exist_ok=True)
            shutil.move(kaynak, hedef)

        yerel["dosyalar"] = uzak
        yerel["etag"] = r.headers.get("ETag", "")
        _surum_yaz(yerel)
        return True
    except Exception:
        return False
    finally:
        if os.path.isdir(_STAGING):
            shutil.rmtree(_STAGING, ignore_errors=True)


def yerel_main():
    yol = os.path.join(KOK, "main.py")
    return yol if os.path.isfile(yol) else None
