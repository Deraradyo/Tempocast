"""Bellek-ici lisans dogrulama (GitHub k55.txt tam eslesmesi).

Lisans anahtari ve son basarili dogrulama zamani yalnizca bu surecin RAM'inde
tutulur; diske, veritabanina veya yedek dosyaya hicbir sey yazilmaz.
Dogrulama kodu ve GitHub adresi uygulamanin (exe) icinde bulunur.
"""

import time

import requests

_K55_URL = "https://raw.githubusercontent.com/Deraradyo/Tempocast/main/k55.txt"
_CEVRIMDISI_SURE = 5 * 60 * 60  # saniye
_TIMEOUT = 5

_ANAHTAR = ""
_son_basarili = None


class LisansHatasi(Exception):
    pass


def _normalize(anahtar):
    return (anahtar or "").strip().upper()


def anahtar_var():
    return bool(_ANAHTAR)


def kayitli() -> dict:
    if not _ANAHTAR:
        return {}
    return {"lisans_no": _ANAHTAR}


def gecerli_kayit() -> dict:
    return kayitli()


def _k55_indir():
    """k55.txt'yi diske yazmadan RAM'e okur ve anahtar kumesini dondurur."""
    try:
        yanit = requests.get(
            _K55_URL,
            params={"_": time.monotonic_ns()},
            headers={"Cache-Control": "no-cache"},
            timeout=_TIMEOUT,
        )
    except requests.exceptions.RequestException as e:
        raise LisansHatasi(
            "Sunucuya ulasilamadi: %s" % (str(e) or e.__class__.__name__))

    if yanit.status_code != 200:
        raise LisansHatasi(
            "Sunucuya ulasilamadi (HTTP %s)." % yanit.status_code)

    metin = yanit.content.decode("utf-8", errors="replace")
    return {satir.strip().upper()
            for satir in metin.splitlines() if satir.strip()}


def aktiflestir(anahtar):
    """Girilen anahtari RAM'e alir, GitHub k55.txt ile tam eslesme arar."""
    global _ANAHTAR, _son_basarili
    no = _normalize(anahtar)
    if not no:
        raise LisansHatasi("Lisans anahtari girin.")

    anahtarlar = _k55_indir()
    if no not in anahtarlar:
        raise LisansHatasi(
            "Lisans anahtari gecersiz (k55.txt ile eslesmedi).")

    _ANAHTAR = no
    _son_basarili = time.monotonic()
    return kayitli()


def sunucu_dogrula():
    """RAM'deki anahtari k55.txt ile yeniden dogrular; (kayit, hata) dondurur."""
    global _son_basarili
    if not _ANAHTAR:
        return None, "Lisans anahtari girilmedi."

    try:
        anahtarlar = _k55_indir()
    except LisansHatasi as e:
        hata = str(e)
    except Exception as e:
        hata = "Sunucuya ulasilamadi: %s" % (e or e.__class__.__name__)
    else:
        if _ANAHTAR in anahtarlar:
            _son_basarili = time.monotonic()
            return kayitli(), None
        return None, "Lisans anahtari gecersiz (k55.txt ile eslesmedi)."

    # Internet koptugunda / GitHub'a erisilemediginde 5 saatlik tolerans.
    # time.monotonic() sistem saati degisikliginden etkilenmez.
    if (_son_basarili is not None
            and time.monotonic() - _son_basarili <= _CEVRIMDISI_SURE):
        return None, hata
    return None, ("Cevrimdisi dogrulama suresi doldu (5 saat). "
                  "Internet baglantisini kontrol edip yeniden dogrulayin.")


def sil():
    """RAM'deki anahtari ve dogrulama zamanini temizler."""
    global _ANAHTAR, _son_basarili
    _ANAHTAR = ""
    _son_basarili = None
