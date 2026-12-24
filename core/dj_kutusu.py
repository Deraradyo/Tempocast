"""DJ Kutusu kayitlari (djkutusu.db).

Sol paneldeki DJ KUTUSU penceresinden nick + metin ciftleri kaydedilir.
5 sarkida bir secili kayit TTS ile okunur; kayitlar kanala gonderilmez.

Kayitlar SQLite veritabaninda (``%APPDATA%\\OkeyRadyoV37\\djkutusu.db``)
tutulur; eski ``djkutusu.json`` dosyasi yalnizca ilk acilista bir kez
okunup veritabanina aktarilir.
"""

import json
import os
import sqlite3
import threading

from core.app_paths import app_dir, data_dir

DOSYA_ADI = "djkutusu.db"
_TABLO = "kayitlar"
_KILIT = threading.RLock()


def dosya_yolu():
    try:
        from core.app_paths import db_path
        return db_path(DOSYA_ADI)
    except Exception:
        return os.path.join(data_dir(), DOSYA_ADI)


def _eski_json_yollari():
    yollar = [os.path.join(data_dir(), "djkutusu.json"),
              os.path.join(app_dir(), "djkutusu.json")]
    return list(dict.fromkeys(yollar))


def _eski_json_oku():
    for yol in _eski_json_yollari():
        try:
            with open(yol, "r", encoding="utf-8") as f:
                veri = json.load(f)
            if isinstance(veri, list):
                return veri
        except Exception:
            continue
    return None


def _baglan():
    baglanti = sqlite3.connect(dosya_yolu(), timeout=15)
    baglanti.execute("PRAGMA busy_timeout=5000")
    return baglanti


def _tablo_kur(baglanti):
    baglanti.execute(
        "CREATE TABLE IF NOT EXISTS %s ("
        "sira INTEGER PRIMARY KEY, nick TEXT NOT NULL, metin TEXT NOT NULL)"
        % _TABLO)


def _temiz(kayit):
    if not isinstance(kayit, dict):
        return None
    nick = str(kayit.get("nick") or "").strip()[:40]
    metin = str(kayit.get("metin") or "").strip()[:400]
    if not nick or not metin:
        return None
    return {"nick": nick, "metin": metin}


def _temizle(kayitlar):
    temiz = []
    for kayit in kayitlar or []:
        duzgun = _temiz(kayit)
        if duzgun:
            temiz.append(duzgun)
    return temiz


def _kaydet_ham(baglanti, kayitlar):
    baglanti.execute("DELETE FROM %s" % _TABLO)
    baglanti.executemany(
        "INSERT INTO %s (sira, nick, metin) VALUES (?, ?, ?)" % _TABLO,
        [(i, k["nick"], k["metin"]) for i, k in enumerate(kayitlar)])


def _veritabani_yaz(kayitlar):
    try:
        baglanti = _baglan()
    except sqlite3.Error:
        return False
    try:
        with baglanti:
            _tablo_kur(baglanti)
            _kaydet_ham(baglanti, kayitlar)
        return True
    except sqlite3.Error:
        return False
    finally:
        baglanti.close()


def yukle():
    """Veritabanindaki gecerli kayitlari dondurur; hata durumunda []"""
    with _KILIT:
        try:
            if not os.path.isfile(dosya_yolu()):
                eski = _eski_json_oku()
                if eski is not None:
                    _veritabani_yaz(_temizle(eski))
            baglanti = _baglan()
            try:
                with baglanti:
                    _tablo_kur(baglanti)
                    satirlar = baglanti.execute(
                        "SELECT nick, metin FROM %s ORDER BY sira"
                        % _TABLO).fetchall()
                return [{"nick": nick, "metin": metin}
                        for nick, metin in satirlar]
            finally:
                baglanti.close()
        except (OSError, sqlite3.Error):
            return []


def kaydet(kayitlar):
    """Listeyi tek islemde veritabanina yazar."""
    with _KILIT:
        return _veritabani_yaz(_temizle(kayitlar))


def ekle(nick, metin):
    kayitlar = yukle()
    kayitlar.append({"nick": nick, "metin": metin})
    return kaydet(kayitlar)


def guncelle(indeks, nick, metin):
    kayitlar = yukle()
    if not isinstance(indeks, int) or not (0 <= indeks < len(kayitlar)):
        return False
    kayitlar[indeks] = {"nick": nick, "metin": metin}
    return kaydet(kayitlar)


def sil(indeks):
    kayitlar = yukle()
    if not isinstance(indeks, int) or not (0 <= indeks < len(kayitlar)):
        return False
    kayitlar.pop(indeks)
    return kaydet(kayitlar)


def secilecek(indeks=None):
    """Secili kaydi, secim yoksa ilk kaydi dondurur."""
    kayitlar = yukle()
    if not kayitlar:
        return None
    if isinstance(indeks, int) and 0 <= indeks < len(kayitlar):
        return dict(kayitlar[indeks])
    return dict(kayitlar[0])
