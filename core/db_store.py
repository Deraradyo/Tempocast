"""Kucuk SQLite yardimcilari.

Ayarlar ve lisans bilgileri JSON dosyalari yerine SQLite veritabanlarinda
(``config.db`` / ``lisans.db``) tutulur. Veritabani dosyalari
``%APPDATA%\\OkeyRadyoV37`` klasorunde saklanir. Her veritabani tek bir
``anahtar``/``deger`` tablosu kullanir; ``deger`` alaninda JSON kodlanmis
Python nesnesi saklanir. Boylece config gibi ic ice yapilar da kayipsiz
korunur.
"""

import json
import sqlite3
import threading

_KILIT = threading.RLock()


def _tablo_adi(tablo):
    # Tablo adlari yalnizca kod icinden gelir; yine de guvenli tutulur.
    ad = "".join(ch for ch in str(tablo) if ch.isalnum() or ch == "_")
    return ad or "veri"


def _baglan(yol):
    baglanti = sqlite3.connect(yol, timeout=15)
    baglanti.execute("PRAGMA busy_timeout=5000")
    return baglanti


def kv_oku(yol, tablo="veri"):
    """Veritabanindaki anahtar/deger satirlarini sozluk olarak dondurur."""
    tablo = _tablo_adi(tablo)
    with _KILIT:
        try:
            baglanti = _baglan(yol)
        except sqlite3.Error:
            return {}
        try:
            with baglanti:
                baglanti.execute(
                    "CREATE TABLE IF NOT EXISTS %s ("
                    "anahtar TEXT PRIMARY KEY, deger TEXT NOT NULL)" % tablo)
                satirlar = baglanti.execute(
                    "SELECT anahtar, deger FROM %s" % tablo).fetchall()
            sonuc = {}
            for anahtar, deger in satirlar:
                try:
                    sonuc[anahtar] = json.loads(deger)
                except (TypeError, ValueError):
                    continue
            return sonuc
        except sqlite3.Error:
            return {}
        finally:
            baglanti.close()


def kv_yaz(yol, veri, tablo="veri"):
    """Sozlugu veritabanina tek islemde yazar; basariliysa True dondurur."""
    tablo = _tablo_adi(tablo)
    if not isinstance(veri, dict):
        veri = {}
    with _KILIT:
        try:
            baglanti = _baglan(yol)
        except sqlite3.Error:
            return False
        try:
            with baglanti:
                baglanti.execute(
                    "CREATE TABLE IF NOT EXISTS %s ("
                    "anahtar TEXT PRIMARY KEY, deger TEXT NOT NULL)" % tablo)
                baglanti.execute("DELETE FROM %s" % tablo)
                baglanti.executemany(
                    "INSERT INTO %s (anahtar, deger) VALUES (?, ?)" % tablo,
                    [(str(k), json.dumps(v, ensure_ascii=False))
                     for k, v in veri.items()])
            return True
        except (sqlite3.Error, TypeError, ValueError):
            return False
        finally:
            baglanti.close()
