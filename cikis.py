"""
cikis.py - Otomatik ses cikis cihazi kontrolu.

config.db icinde output_device SAKLANMAZ. Cikis cihazi her aclista,
her sarki basinda ve kulaklik tak/cikar olayinda bu modulden sorulur.
Windows'un o andaki varsayilan WASAPI cikis aygiti dondurulur; boylece
kulaklik cikarilinca ses kendiliginden hoparlore, takilinca kulakliga gider.
"""

import threading

try:
    import pyaudio
    _HAS_PYAUDIO = True
except Exception:
    _HAS_PYAUDIO = False

try:
    from core.audio_devices import _PYAUDIO_LOCK
except Exception:
    _PYAUDIO_LOCK = threading.RLock()

_son_index = None
_son_ad = ""


def varsayilan_cikis():
    """(index, ad) dondurur - Windows'un su anki varsayilan WASAPI cikisi.

    PyAudio'nun get_device_info_by_index() sonucunda isDefaultOutputDevice
    anahtari bulunmadigi icin host API'nin defaultOutputDevice degeri
    kullanilir. Bu deger kulaklik tak/cikar oldugunda degisir.
    """
    global _son_index, _son_ad
    if not _HAS_PYAUDIO:
        return _son_index, _son_ad
    try:
        with _PYAUDIO_LOCK:
            pa = pyaudio.PyAudio()
            try:
                for h in range(pa.get_host_api_count()):
                    info = pa.get_host_api_info_by_index(h)
                    if "WASAPI" not in (info.get("name") or "").upper():
                        continue
                    idx = info.get("defaultOutputDevice")
                    if idx is not None and int(idx) >= 0:
                        d = pa.get_device_info_by_index(int(idx))
                        if (d.get("maxOutputChannels") or 0) > 0:
                            _son_index = int(idx)
                            _son_ad = (d.get("name") or "").strip()
                            return _son_index, _son_ad
                d = pa.get_default_output_device_info()
                idx = d.get("index")
                if idx is not None and int(idx) >= 0:
                    _son_index = int(idx)
                    _son_ad = (d.get("name") or "").strip()
            finally:
                pa.terminate()
    except Exception:
        pass
    return _son_index, _son_ad


def cikis_index():
    """Sadece guncel cikis index'i."""
    return varsayilan_cikis()[0]


def cikis_adi():
    """Sadece guncel cikis cihazinin adi."""
    return varsayilan_cikis()[1]
