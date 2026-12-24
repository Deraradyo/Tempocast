
import gc
import math
import os
import queue
import shutil
import tempfile
import threading
import time
import uuid
import wave

SAMPLE_RATE = 44100
CHANNELS = 1
FRAME_SIZE = 2048
MP3_CHUNK_BYTES = 4096
# BAS KONUS suresince muzik tamamen kesilmez, %1 seviyede arkada kalir.
_PTT_MUSIC_LEVEL = 0.01
# Mikrofon tam blok gelene kadar en fazla bu kadar bekle (klikleri onler).
_MIC_PULL_WAIT_SEC = 0.025

try:
    import miniaudio
    _HAS_MINIAUDIO = True
except Exception:
    _HAS_MINIAUDIO = False

try:
    import lameenc
    _HAS_LAME = True
except Exception:
    _HAS_LAME = False

try:
    import pyaudio
    _HAS_PYAUDIO = True
except Exception:
    _HAS_PYAUDIO = False

try:
    import numpy as _np
    _HAS_NUMPY = True
except Exception:
    _np = None
    _HAS_NUMPY = False

try:
    # Cihaz izleyici ile aynı PortAudio kilidini paylaş (paralel init çökmesi).
    from core.audio_devices import _PYAUDIO_LOCK
except Exception:
    _PYAUDIO_LOCK = threading.RLock()

try:
    # Cikis cihazi artik config'de saklanmiyor; tek karar merkezi cikis.py.
    import cikis as _cikis
except Exception:
    _cikis = None

# Mikrofon tamponu 4 saniye tutuyordu; PTT'ye basıldığında bayat oda sesi
# yayına gidiyordu. 0,25 saniyelik tampon hem gecikmeyi hem artığı sınırlar.
_MIC_BUFFER_MAX = SAMPLE_RATE // 4


def _pcm_to_float(block, depth_bytes=2):
    import struct
    n = len(block) // depth_bytes
    if depth_bytes == 2:
        fmt = f"<{n}h"
        return list(struct.unpack(fmt, block[: n * 2]))
    elif depth_bytes == 1:
        fmt = f"{n}b"
        return list(struct.unpack(fmt, block[: n]))
    elif depth_bytes == 4:
        fmt = f"<{n}i"
        return list(struct.unpack(fmt, block[: n * 4]))
    return [0.0] * n


def _mix_pcm(chunks_a, chunks_b, vol_a=1.0, vol_b=1.0):
    n = max(len(chunks_a), len(chunks_b))
    out = []
    len_a, len_b = len(chunks_a), len(chunks_b)
    for i in range(n):
        a = (chunks_a[i] if i < len_a else 0) * vol_a
        b = (chunks_b[i] if i < len_b else 0) * vol_b
        v = a + b
        v = int(round(max(-32768, min(32767, v))))
        out.append(v)
    return out


def _scale_list(int_list, vol):
    if vol >= 1.0:
        return list(int_list)
    return [int(round(max(-32768, min(32767, v * vol))))
            for v in int_list]


def _soft_limit(int_list, knee=30000.0, max_out=32000.0):
    if not int_list:
        return []
    out = []
    span = max_out - knee
    for v in int_list:
        av = v if v >= 0 else -v
        if av <= knee:
            out.append(v)
            continue
        excess = av - knee
        comp = excess * (span / (excess + span))
        nv = knee + comp
        out.append(int(round(nv if v >= 0 else -nv)))
    return out


def _to_s16_bytes(int_list):
    import struct
    return struct.pack(f"<{len(int_list)}h", *int_list)


class DJEngine:

    def __init__(self, conn):
        self.conn = conn
        self.queue = []
        self.istek_paths = set()
        self.played = []
        self.current = None
        self.current_index = -1
        self.current_duration = 0.0
        self.current_elapsed = 0.0
        self.auto_dj = False
        self.paused = False
        self._stop_flag = False
        self.mic_active = False
        self.auto_mic = False
        self.modelist = "sira"

        self.singles = []
        self.jingle_frames = None
        self.jingle_pos = 0
        self.jingle_gain = 0.9
        self.jingle_duck = 1.0
        self.jingle_duck_min = 0.05
        self._jingle_duck_min_df = 0.05
        self.jingle_title = ""
        self._anons_duck_restore = None
        self._anons_paused_was = None
        # BAS KONUS suresince sarki duraklatilir, birakilinca ayni yerden surer.
        self._ptt_paused = False

        self.ads_enabled = False
        self.ad_interval_min = 4
        self.next_ad_time = None
        self._ad_idx = 0
        self.ad_active = False

        self._start_ad = None
        self._deferred_song_change = None
        self._pending_voice_anons = None
        self._voice_anons_active = False
        self._voice_stream_done = True
        self.voice_anons_enabled = True

        self._istek_voice = {}
        self._deferred_song_start = None
        # Sarki calarken gelen anonslar burada bekler; sarki bitmeden
        # hicbir anons muzigi bolmez.
        self._anons_kuyrugu = []
        self._sinir_bekliyor = False

        self.on_ad_state = lambda active, title: None

        self.normal_volume = 1.0
        self.master_volume = 1.0
        self.mic_gain = 1.0
        self.duck_enabled = True
        self.duck_volume = 0.02

        self.duck_current = 1.0
        # Konuşma başında müzik 0,25 sn boyunca tam sesde kalıyordu.
        # Daha hızlı duck, ilk hecelerin müzik altında kalmasını önler.
        self.duck_speed_down = 0.25
        self.duck_speed_up = 0.012

        # Sarki gecislerinde sert kesilme olmasin: yeni sarki yavasca
        # acilir, biten sarki yavasca kapanir (hem yayin hem yerel ses).
        self.fade_in_sec = 1.5
        self.fade_out_sec = 2.5

        self.mic_gate_thresh = 240.0
        self.mic_lpf = [0.0, 0.0]
        self.mic_hpf = [0.0, 0.0]
        self._mic_floor = 0.0
        self._mic_floor_missing = True

        # Profesyonel konusma zinciri:
        # - 85 Hz'de cift kademeli high-pass (24 dB/oct): ruzgar, masa
        #   titremesi, sebeke ve dis kaynakli dusuk frekanslar kalmaz.
        # - 9.5 kHz low-pass: mikrofon/hata hissiri ve tiz cıplakligi keser.
        # - 3 kHz'de hafif varlik (presence) EQ: soz anlasilirligi artar.
        self.mic_hpf_hz = 85.0
        self.mic_lpf_hz = 9500.0
        self.mic_denoise = True
        self.mic_agc = True
        self.mic_gate = True
        self.mic_eq = True
        self.mic_comp = True
        self.mic_deesser = True
        # 50/60 Hz sebeke ugultusu ve katlari dar bantlarla bastirilir.
        self.mic_hum_filter = True
        self._hum_mask = None
        self._noise_psd = None
        self._noise_gain_prev = None
        self._noise_power = 0.0
        self._den_win = None
        self._den_in_tail = None
        self._den_out_carry = None

        # Yanki onleme: lokal dinlemeye giden (mikrofon ONCESI) ses referans
        # alinir; kulakliktan mikrofona donen ayni ses frekans alaninda
        # bastirilir. Boylece kendi sesin/kulaklik sesi tekrar yayina gitmez.
        self.mic_echo_cancel = True
        # Kulaklik kacagi ve oda yankisi daha sert bastirilir; konusma
        # bantlarinda referans enerjisi yoksa kazanc etkilenmez.
        self.mic_echo_leak = 1.6
        self._echo_ref_buffer = []
        self._echo_ref_lock = threading.Lock()
        self._echo_tail = None
        self._echo_gain_prev = None

        self._gate_open = False
        self._gate_env = 0.0
        self._gate_hold = 0
        self._agc_gain = 1.0
        self._hp2 = None
        self._hp2_a0 = 1.0
        self._peq = None
        self._peq_a0 = 1.0
        self._eq_state = [0.0, 0.0]
        self._comp_env = 0.0
        self._deesser_lp1 = 0.0
        self._deesser_lp2 = 0.0
        self._deesser_env = 0.0

        self.mic_boost = 8.0
        self.mic_boost_db = 18.0

        self._frames = None
        self._frame_pos = 0
        self._mic_buffer = []
        self._mic_lock = threading.Lock()
        self._mic_stream = None
        self._pa = None
        self._pa_thread = None
        # Mikrofon stream'i tak/cikar sonrasi yeniden acilir. _mic_gen
        # degistiginde eski MicThread kendi dongusunden cikar; boylece olü
        # stream'i okumaya devam etmez (programi kapatip acmaya gerek kalmaz).
        self._mic_reopen_lock = threading.RLock()
        self._mic_gen = 0
        self._mic_thread_active = False
        self._mic_device_aktif = None
        self._giris_imzasi = None
        self._play_thread = None
        self._running = False
        self._enc = None

        self._lock = threading.RLock()

        self._preloaded = None
        self._planned_index = None
        self._zorla_yol = None
        self._preload_thread = None
        self._preload_gen = 0

        self._booth_enabled = True
        self._booth_manual = False
        self._booth_stream = None
        self._booth_pa = None
        self._booth_opened = False
        self.booth_mute = False
        self.audio_device_auto = True
        self._booth_cihaz_imzasi = None
        self._booth_refresh_lock = threading.Lock()
        self._cihaz_izleyici = None
        self._cihaz_bilgisi = None
        self.on_audio_device_change = lambda info: None
        self._booth_q = queue.Queue(maxsize=16)
        self._booth_thread = None
        self._booth_stop = threading.Event()

        self._is_talking = False
        self._talking_lock = threading.Lock()
        self._talk_samples = 0
        self._auto_speaking = False
        self.mic_peak_level = 0.0
        self.music_level = 0.0

        self.mic_device_index = None

        self.output_device_index = None
        self.bt_headset_auto = True

        self.on_status = lambda text: None
        self.on_song_change = lambda title: None
        self.on_talking_change = lambda talking: None
        self.on_single_state = lambda active, title: None

    def list_input_devices(self):
        if not _HAS_PYAUDIO:
            return []
        try:
            with _PYAUDIO_LOCK:
                pa = pyaudio.PyAudio()
                try:
                    out = []
                    for i in range(pa.get_device_count()):
                        d = pa.get_device_info_by_index(i)
                        if (d.get("maxInputChannels") or 0) > 0:
                            out.append((i, d.get("name", f"Cihaz {i}")))
                finally:
                    pa.terminate()
            return out
        except Exception:
            return []

    def set_mic_device(self, index):
        eski = getattr(self, "mic_device_index", None)
        self.mic_device_index = index
        # Ayarlar'dan cihaz secildiğinde stream'i hemen yenile; eski kod
        # sadece degiskeni degistirir, calisan stream'i kapatmazdi.
        if eski != index and getattr(self, "_running", False):
            self._mic_stream_yenile()

    def list_output_devices(self):
        if not _HAS_PYAUDIO:
            return []
        try:
            with _PYAUDIO_LOCK:
                pa = pyaudio.PyAudio()
                try:
                    out = []
                    for i in range(pa.get_device_count()):
                        d = pa.get_device_info_by_index(i)
                        if (d.get("maxOutputChannels") or 0) > 0:
                            out.append((i, d.get("name", f"Cihaz {i}")))
                finally:
                    pa.terminate()
            return out
        except Exception:
            return []

    def set_output_device(self, index=None):
        # Config'den cikis cihazi okunmuyor; cikis.py otokontrol eder.
        # Gelen index (eski config'den) bilincli olarak yok sayilir.
        self.output_device_index = None
        self._booth_cihazi_yenile()

    def set_bt_headset_auto(self, flag):
        self.bt_headset_auto = bool(flag)
        self._booth_cihazi_yenile()

    def set_booth_enabled(self, enabled, manual=False):
        """Lokal dinlemeyi aç/kapat. ``manual`` ise otomatik algılamayı askıya alır."""
        self._booth_enabled = bool(enabled)
        if manual:
            self._booth_manual = True
            self.audio_device_auto = False
            self._cihaz_izleyici_durdur()
        if not self._booth_enabled and self._booth_opened:
            self._close_booth()

    def set_audio_device_auto(self, enabled):
        """Kulaklık/hoparlör tak-çıkar algılamasını aç/kapat."""
        enabled = bool(enabled)
        self.audio_device_auto = enabled
        if enabled:
            self._booth_manual = False
        else:
            self._cihaz_izleyici_durdur()
            return
        try:
            from core.audio_devices import CihazIzleyici, SesCihazlari
        except Exception:
            return
        if self._cihaz_izleyici is None:
            self._cihaz_izleyici = CihazIzleyici(aralik=1.5)
        self._cihaz_izleyici.start(self._cihaz_degisti)
        self._cihaz_degisti(SesCihazlari.durumu())

    def _cihaz_izleyici_durdur(self):
        if self._cihaz_izleyici is not None:
            self._cihaz_izleyici.stop()
            self._cihaz_izleyici = None

    @staticmethod
    def _cikis_imza(bilgi):
        """Lokal dinlemeyi etkileyen çıkış cihazı imzası.

        Mikrofon değişimlerinde çıkış stream'i gereksiz yeniden açılmasın
        diye yalnızca çıkış cihaz listesi ve varsayılan çıkış dikkate alınır.
        """
        b = bilgi or {}
        cikislar = tuple(
            (d.get("index"), d.get("ad"))
            for d in b.get("cihazlar", []) if d.get("cikis"))
        return (b.get("cikis_adi", ""), b.get("cikis_index"), cikislar)

    def _giris_imza(self, bilgi):
        """Mikrofon akisini etkileyen giris cihazi imzasi.

        Kulaklik/mikrofon tak-cikar sonrasi varsayilan giris degisir; eski
        stream artik veri uretmez. Bu imza degistiginde stream yenilenir.
        Kullanici Ayarlar'dan sabit cihaz secmissse o index sabit kalir.
        """
        b = bilgi or {}
        return (self.mic_device_index, b.get("giris_index"),
                b.get("giris_adi", ""))

    def _cihaz_degisti(self, bilgi):
        """Cihazı izle; lokal dinleme kulaklıkta da hoparlörde de açık kalsın.

        Çıkış cihazı gerçekten değiştiğinde (kulaklık takılması/çıkarılması)
        Kaydet ile aynı yoldan stream kapatılıp yeni cihazda yeniden açılır.
        Aynı cihazsa stream'e dokunulmaz; her 1.5 saniyede klik oluşmaz.

        Hoparlörde yankı, lokal dinlemeyi kapatarak değil; PTT sırasında
        lokal sesi geçici keserek önlenir (bkz. ``_booth_write``).
        """
        self._cihaz_bilgisi = dict(bilgi or {})
        # Mikrofon girisi degistiyse (tak/çıkar) stream'i yenile. Bu, lokal
        # dinleme/cikis ayarlarindan bagimsizdir; mikrofon her zaman acik
        # tutulur (PTT basinca gecikme olmasin diye).
        giris_imza = self._giris_imza(bilgi)
        ilk_giris = getattr(self, "_giris_imzasi", None) is None
        if giris_imza != self._giris_imzasi:
            self._giris_imzasi = giris_imza
            if not ilk_giris and self._running:
                self._mic_stream_yenile()
        if (self.audio_device_auto and bilgi.get("var")
                and self._booth_enabled and self._running):
            hedef = self._wasapi_output_index(self._cikis_cihaz_indeksi())
            imza = (hedef,) + self._cikis_imza(bilgi)
            if imza != getattr(self, "_booth_cihaz_imzasi", None):
                self._booth_cihaz_imzasi = imza
                self._booth_cihazi_yenile()
            else:
                self._ensure_booth()
        try:
            self.on_audio_device_change(self._cihaz_bilgisi)
        except Exception:
            pass

    @staticmethod
    def _wasapi_output_index(hedef_idx=None):
        # Tek karar merkezi cikis.py - config'den cihaz okunmuyor.
        if _cikis is not None:
            try:
                idx = _cikis.cikis_index()
                if idx is not None:
                    return idx
            except Exception:
                pass
        if not _HAS_PYAUDIO:
            return hedef_idx
        try:
            with _PYAUDIO_LOCK:
                pa = pyaudio.PyAudio()
                try:
                    wasapi_idx = None
                    for i in range(pa.get_host_api_count()):
                        info = pa.get_host_api_info_by_index(i)
                        if "WASAPI" in (info.get("name") or "").upper():
                            wasapi_idx = i
                            break
                    if wasapi_idx is None:
                        return hedef_idx

                    # "Sistem varsayilani" seciliyken host API'nin kendi
                    # defaultOutputDevice degerini kullan. PyAudio'nun
                    # get_device_info_by_index() sonucunda isDefaultOutputDevice
                    # anahtari BULUNMUYOR; eski mantik bayragi hic bulamadigi
                    # icin listedeki son cihazi (devre disi bir hoparloru)
                    # seciyordu. Kulaklik tak-çikar burada bozuluyordu.
                    if hedef_idx is None:
                        try:
                            api = pa.get_host_api_info_by_index(wasapi_idx)
                            varsayilan = api.get("defaultOutputDevice")
                            if varsayilan is not None and int(varsayilan) >= 0:
                                d = pa.get_device_info_by_index(int(varsayilan))
                                if (d.get("maxOutputChannels") or 0) > 0:
                                    return int(varsayilan)
                        except Exception:
                            pass
                        try:
                            return int(pa.get_default_output_device_info()
                                       .get("index"))
                        except Exception:
                            return None

                    d = pa.get_device_info_by_index(hedef_idx)
                    hedef_ad = (d.get("name") or "").strip().lower()

                    en_iyisi = None
                    en_iyi_skor = -1
                    for i in range(pa.get_device_count()):
                        d = pa.get_device_info_by_index(i)
                        if d.get("hostApi") != wasapi_idx:
                            continue
                        if (d.get("maxOutputChannels") or 0) <= 0:
                            continue
                        ad = (d.get("name") or "").strip().lower()
                        skor = 0
                        if hedef_ad:
                            if ad == hedef_ad:
                                skor = 100
                            elif hedef_ad in ad or ad in hedef_ad:
                                skor = 50
                            if any(k in ad for k in DJEngine._BT_KESIN):
                                if any(k in hedef_ad for k in DJEngine._BT_KESIN):
                                    skor += 30
                        else:
                            skor = 1
                            if d.get("isDefaultOutputDevice"):
                                skor = 10
                        if skor > en_iyi_skor:
                            en_iyi_skor = skor
                            en_iyisi = i

                    if hedef_ad and en_iyisi is not None and en_iyi_skor >= 10:
                        return en_iyisi
                    return hedef_idx
                finally:
                    pa.terminate()
        except Exception:
            return hedef_idx

    _BT_KESIN = ("bluetooth", "le audio", "wireless", "a2dp",
                 "hands-free", "handsfree", "kablosuz")
    _BT_YARDIMCI = ("headset", "headphone", "kulaklik")

    def bt_headset_output_index(self):
        if not _HAS_PYAUDIO:
            return None
        try:
            with _PYAUDIO_LOCK:
                pa = pyaudio.PyAudio()
                try:
                    adaylar = []
                    for i in range(pa.get_device_count()):
                        d = pa.get_device_info_by_index(i)
                        if (d.get("maxOutputChannels") or 0) <= 0:
                            continue
                        ad = (d.get("name") or "").lower()
                        if not any(k in ad for k in self._BT_KESIN):
                            continue
                        skor = 3 if ("bluetooth" in ad or "le audio" in ad) else 1
                        if any(k in ad for k in self._BT_YARDIMCI):
                            skor += 4
                        elif "hands-free" in ad or "handsfree" in ad:
                            skor -= 2
                        kanal = d.get("maxOutputChannels") or 0
                        adaylar.append((skor, kanal, i))
                    if not adaylar:
                        return None
                    adaylar.sort(key=lambda x: (x[0], x[1]), reverse=True)
                    return adaylar[0][2]
                finally:
                    pa.terminate()
        except Exception:
            return None

    def _booth_cihazi_yenile(self):
        # Izleyici ve arayuz ayni anda yenileme yapabilir; tek lock ile
        # stream'in iki kez kapatilip acilmasi (klik/kesik) onlenir.
        with self._booth_refresh_lock:
            try:
                if not getattr(self, "_running", False):
                    return
                if self._booth_opened:
                    self._close_booth()
                self._ensure_booth()
            except Exception:
                pass

    def _cikis_cihaz_indeksi(self):
        # Cikis cihazi config'de tutulmuyor; daima cikis.py'den sorulur.
        if _cikis is not None:
            idx = _cikis.cikis_index()
            if idx is not None:
                return idx
        if self.bt_headset_auto:
            bt = self.bt_headset_output_index()
            if bt is not None:
                return bt
        return None

    def start(self):
        if self._running:
            return
        self._running = True
        self._init_encoder()
        self._start_mic()
        if self._play_thread is None or not self._play_thread.is_alive():
            self._play_thread = threading.Thread(
                target=self._play_loop, daemon=True,
                name="DJPlayThread")
            self._play_thread.start()

    def stop(self):
        self._running = False
        self._play_thread = None
        self._close_booth()
        self._stop_mic()
        if self._enc is not None:
            enc = self._enc
            self._enc = None
            try:
                tail = enc.flush()
            except Exception:
                tail = b""
            try:
                if tail and self.conn.is_connected:
                    self.conn.send_bytes(tail)
            except Exception:
                pass
        # Yayin kapatilinca calan sarki durumunu temizle. Aksi halde bir
        # sonraki baslatmada eski sarki kaldigi yerden devam edebiliyor.
        with self._lock:
            self._frames = None
            self._frame_pos = 0
            self.current = None
            self.current_index = -1
            self.current_duration = 0.0
            self.current_elapsed = 0.0
            self.paused = False
            self._ptt_paused = False
            self._stop_flag = False
            self._planned_index = None
            self._preloaded = None
            self._preload_gen += 1
            self._zorla_yol = None
            self._deferred_song_change = None
            self._deferred_song_start = None
            self.jingle_frames = None
            self.jingle_pos = 0
            self._voice_anons_active = False
            self._voice_stream_done = True
            self._pending_voice_anons = None
            self._anons_paused_was = None
            self._anons_duck_restore = None
            self.jingle_duck_min = self._jingle_duck_min_df
            self.jingle_title = ""
            self._start_ad = None
            self.ad_active = False
            self.duck_current = 1.0
        try:
            self.on_song_change("")
        except Exception:
            pass

    def play_first_normal(self):
        """Kuyruktaki istek olmayan ilk sarkiyi calar.

        ``!radyo baslat`` komutunda yayin acildiktan sonra normal listeden
        1. siradaki sarkinin baslamasi icin kullanilir. Istek sarkilari
        atlanir; istek yoksa ilk sarki calinir.
        """
        with self._lock:
            if not self.queue:
                self._frames = None
                self.current = None
                self.current_index = -1
                self._planned_index = None
                self.on_status("Kuyruk bos - eklenecek sarki yok")
                return False
            while self.queue:
                idx = None
                for i, (path, _title) in enumerate(self.queue):
                    if self._istek_key(path) not in self.istek_paths:
                        idx = i
                        break
                if idx is None:
                    idx = 0
                onceki = len(self.queue)
                self.current_index = idx
                self._invalidate_preload()
                if self._load_current():
                    return True
                # Bozuk sarki kuyruktan cikarildi; bir sonraki normal
                # sarkiyi denemek icin donguye devam et.
                if len(self.queue) >= onceki:
                    break
            self.on_status("Calinabilecek sarki bulunamadi")
            return False

    def stop_music(self):
        with self._lock:
            if self._play_thread is not None and self._play_thread.is_alive():
                self._stop_flag = True
            else:
                self._stop_flag = False
                self._frames = None
                self.current = None
                self.current_index = -1
                self.current_elapsed = 0.0
                self.paused = False
                self._deferred_song_change = None
                self.on_song_change("")
                self.on_status("Sarki durduruldu - yayin sessizlik ile suruyor.")

    def _init_encoder(self):
        if self._enc is not None:
            return
        if _HAS_LAME:
            self._enc = lameenc.Encoder()
            self._enc.set_channels(CHANNELS)
            self._enc.set_in_sample_rate(SAMPLE_RATE)
            bitrate = getattr(self.conn, "bitrate", None) or 128
            self._enc.set_bit_rate(int(bitrate))
            self._enc.set_quality(0)

    def _start_mic(self):
        if not _HAS_PYAUDIO:
            return
        with self._mic_reopen_lock:
            if self._mic_stream is not None:
                return
            self._open_mic_stream()

    def _open_mic_stream(self):
        """Yeni PortAudio giris akisini acar ve MicThread'i baslatir."""
        gen = self._mic_gen
        try:
            with _PYAUDIO_LOCK:
                pa = pyaudio.PyAudio()
                fmt = pyaudio.paInt16
                kw = dict(format=fmt, channels=1, rate=SAMPLE_RATE,
                          input=True, frames_per_buffer=FRAME_SIZE)
                idx = self.mic_device_index
                if idx is None:
                    bilgi = getattr(self, "_cihaz_bilgisi", None) or {}
                    idx = bilgi.get("giris_index")
                if idx is not None:
                    kw["input_device_index"] = int(idx)
                stream = pa.open(**kw)
            self._pa = pa
            self._mic_stream = stream
            self._mic_device_aktif = idx
            self._mic_thread_active = True
            self._pa_thread = threading.Thread(
                target=self._mic_loop, args=(gen,), daemon=True,
                name="MicThread")
            self._pa_thread.start()
        except Exception as e:
            self._mic_stream = None
            self._pa = None
            self._mic_thread_active = False
            self.on_status(f"Mikrofon acilamadi: {e}")

    def _mic_loop(self, gen=None):
        # Mikrofon thread'i de calma/broadcast thread'leri gibi oncelikli
        # olsun; CPU yukunde blok dusmesi (kesik konusma) onlenir.
        try:
            from core.oncelik import ses_thread_oncelik
            ses_thread_oncelik(True)
        except Exception:
            pass
        hata = 0
        while (self._running and gen == self._mic_gen
               and self._mic_thread_active):
            stream = self._mic_stream
            if stream is None:
                break
            try:
                data = stream.read(FRAME_SIZE, exception_on_overflow=False)
                floats = _pcm_to_float(data, 2)
                hata = 0
                if gen != self._mic_gen:
                    continue
                with self._mic_lock:
                    self._mic_buffer.extend(floats)
                    if len(self._mic_buffer) > _MIC_BUFFER_MAX:
                        self._mic_buffer = self._mic_buffer[-_MIC_BUFFER_MAX:]
            except Exception:
                hata += 1
                if hata >= 3:
                    # Cihaz cikarildi/ölü stream: programi kapatmadan yenile.
                    # Eski thread kendini join etmesin diye ayri thread acilir.
                    threading.Thread(
                        target=self._mic_stream_yenile, daemon=True,
                        name="MicYenile").start()
                    return
                time.sleep(0.02)

    def _mic_stream_yenile(self):
        """Giris cihazi degistiğinde/okuma hatasinda stream'i yeniden acar."""
        if not _HAS_PYAUDIO or not self._running:
            return
        with self._mic_reopen_lock:
            eski_thread = self._pa_thread
            # Nesli once degistir: eski dongu bir sonraki kontrolunde cikar.
            self._mic_gen += 1
            self._mic_thread_active = False
            with _PYAUDIO_LOCK:
                try:
                    if self._mic_stream:
                        self._mic_stream.stop_stream()
                        self._mic_stream.close()
                except Exception:
                    pass
                try:
                    if self._pa:
                        self._pa.terminate()
                except Exception:
                    pass
            self._mic_stream = None
            self._pa = None
            if (eski_thread is not None
                    and eski_thread is not threading.current_thread()
                    and eski_thread.is_alive()):
                eski_thread.join(timeout=1.0)
            self._open_mic_stream()

    def _stop_mic(self):
        self._mic_gen += 1
        self._mic_thread_active = False
        eski_thread = self._pa_thread
        with self._mic_reopen_lock:
            with _PYAUDIO_LOCK:
                try:
                    if self._mic_stream:
                        self._mic_stream.stop_stream()
                        self._mic_stream.close()
                except Exception:
                    pass
                try:
                    if self._pa:
                        self._pa.terminate()
                except Exception:
                    pass
            self._mic_stream = None
            self._pa = None
        if (eski_thread is not None
                and eski_thread is not threading.current_thread()
                and eski_thread.is_alive()):
            eski_thread.join(timeout=1.0)
        self._pa_thread = None

    def _ensure_booth(self):
        if not _HAS_PYAUDIO:
            self.on_status("PyAudio yok - lokal dinleme aktif degil.")
            return
        if not self._booth_enabled:
            return
        if self._booth_opened and self._booth_stream:
            return
        try:
            with _PYAUDIO_LOCK:
                if self._pa is None:
                    self._pa = pyaudio.PyAudio()
                try:
                    stream = self._pa.open(
                        format=pyaudio.paInt16, channels=1, rate=SAMPLE_RATE,
                        output=True, frames_per_buffer=FRAME_SIZE,
                        output_device_index=self._wasapi_output_index(
                            self._cikis_cihaz_indeksi()))
                except Exception:
                    stream = self._pa.open(
                        format=pyaudio.paInt16, channels=1, rate=SAMPLE_RATE,
                        output=True, frames_per_buffer=FRAME_SIZE)
            self._booth_stream = stream
            self._booth_opened = True
            self._booth_stop.clear()
            self._booth_q = queue.Queue(maxsize=32)
            self._booth_thread = threading.Thread(
                target=self._booth_writer, daemon=True, name="BoothThread")
            self._booth_thread.start()
            self.on_status("Lokal dinleme (hoparlor) acik - sarki sesi size geliyor.")
        except Exception as e:
            self._booth_stream = None
            self.on_status(f"Hoparlor acilamadi: {e}")

    def _booth_writer(self):
        try:
            from core.oncelik import ses_thread_oncelik
            ses_thread_oncelik(True)
        except Exception:
            pass
        while not self._booth_stop.is_set():
            try:
                data = self._booth_q.get(timeout=0.2)
            except queue.Empty:
                continue
            if data is None:
                break
            try:
                self._booth_stream.write(data)
            except Exception:
                pass

    def _close_booth(self):
        try:
            if self._booth_thread is not None:
                self._booth_stop.set()
                try:
                    self._booth_q.put_nowait(None)
                except Exception:
                    pass
                self._booth_thread.join(timeout=0.5)
        except Exception:
            pass
        self._booth_thread = None
        with _PYAUDIO_LOCK:
            try:
                if self._booth_stream:
                    self._booth_stream.stop_stream()
                    self._booth_stream.close()
            except Exception:
                pass
        self._booth_stream = None
        self._booth_opened = False

    def set_booth_mute(self, muted):
        self.booth_mute = bool(muted)
        self.on_status("Lokal dinleme SESSIZ - yayin devam ediyor." if muted
                       else "Lokal dinleme ACIK.")

    def set_mic(self, active):
        active = bool(active)
        if active and not self.mic_active:
            # PTT'ye basıldığında birikmiş bayat oda sesini ve eski gürültü
            # profilini at; yalnızca canlı konuşma yayına gitsin.
            with self._mic_lock:
                self._mic_buffer.clear()
            self._reset_mic_dsp()
            # BAS KONUS: muzik durmaz, %1'e iner; mikrofon one cikar.
            # Sarki normal akista devam ettigi icin birakinca kendiliğinden
            # kaldigi yerden duyulmaya devam eder.
            self._ptt_paused = True
            self.duck_current = _PTT_MUSIC_LEVEL
            self.on_status(
                "BAS KONUS: muzik %%1'e indi, sesiniz yayinda.")
        elif not active and self.mic_active:
            if self._ptt_paused:
                self._ptt_paused = False
                self.on_status("BAS KONUS bitti: muzik geri geliyor.")
        self.mic_active = active
        self._recalc_talking()

    def _recalc_talking(self):
        talking = bool(self.mic_active or (self.auto_mic and self._auto_speaking))
        with self._talking_lock:
            changed = talking != self._is_talking
            self._is_talking = talking
        if changed:
            self.on_talking_change(talking)

    def set_auto_mic(self, enabled):
        self.auto_mic = enabled
        if not enabled:
            self._auto_speaking = False
            self._talk_samples = 0
        self._recalc_talking()

    def set_duck_enabled(self, enabled):
        self.duck_enabled = bool(enabled)
        if self.duck_enabled and not self.is_talking:
            self.duck_current = 1.0

    def set_master_volume(self, frac):
        self.master_volume = max(0.0, min(1.0, float(frac)))

    def set_mic_gain(self, frac):
        self.mic_gain = max(0.0, min(1.0, float(frac)))

    def set_mic_boost_db(self, db):
        db = max(0.0, min(30.0, float(db)))
        self.mic_boost_db = db
        self.mic_boost = 10 ** (db / 20.0)

    def set_denoise_enabled(self, enabled):
        """Spectral gürültü engellemeyi aç/kapat."""
        self.mic_denoise = bool(enabled)
        self._reset_mic_dsp()

    def set_agc_enabled(self, enabled):
        """Otomatik seviye (AGC + yumuşak limiter) aç/kapat."""
        self.mic_agc = bool(enabled)
        self._agc_gain = 1.0

    def set_clean_audio(self, enabled):
        """Temiz ses zinciri: gürültü engelleme + AGC + gate + yankı önleme."""
        enabled = bool(enabled)
        self.set_denoise_enabled(enabled)
        self.set_agc_enabled(enabled)
        self.mic_gate = True
        self.mic_eq = enabled
        self.mic_comp = enabled
        self.mic_deesser = enabled
        self.mic_echo_cancel = enabled

    def _reset_mic_dsp(self):
        """PTT başında eski gürültü geçmişini sıfırla."""
        self.mic_hpf = [0.0, 0.0, 0.0, 0.0]   # iki high-pass kademesi
        self.mic_lpf = [0.0, 0.0]
        self._mic_floor = 0.0
        self._mic_floor_missing = True
        self._noise_psd = None
        self._noise_gain_prev = None
        self._noise_power = 0.0
        self._den_win = None
        self._den_in_tail = None
        self._den_out_carry = None
        self._echo_tail = None
        self._echo_gain_prev = None
        with self._echo_ref_lock:
            self._echo_ref_buffer.clear()
        self._gate_open = False
        self._gate_env = 0.0
        self._gate_hold = 0
        self._agc_gain = 1.0
        self._eq_state = [0.0, 0.0]
        self._comp_env = 0.0
        self._deesser_lp1 = 0.0
        self._deesser_lp2 = 0.0
        self._deesser_env = 0.0

    def _push_echo_ref(self, block):
        """Lokal dinlemeye giden, mikrofon karışmamış sesi referans yapar.

        Referans mikrofonu bastırmak için değil; kulaklıktan/hoparlörden
        geri mikrofona kaçan sesi tanımak için kullanılır. Mikrofonun kendisi
        referansa girmez, aksi halde DJ'in sesi de bastırılırdı.
        """
        if not self.mic_echo_cancel or not block:
            return
        with self._echo_ref_lock:
            self._echo_ref_buffer.append(list(block))
            if len(self._echo_ref_buffer) > 4:
                del self._echo_ref_buffer[:-4]

    def _pull_echo_ref(self):
        if not self.mic_echo_cancel:
            return None
        with self._echo_ref_lock:
            if self._echo_ref_buffer:
                return self._echo_ref_buffer.pop(0)
        return None

    def _init_mic_coeffs(self):
        """Cift high-pass + low-pass + 3 kHz presence EQ."""
        fs = float(SAMPLE_RATE)

        def biquad(freq, highpass):
            w0 = 2.0 * math.pi * min(max(freq, 20.0), fs * 0.45) / fs
            alpha = math.sin(w0) / (2.0 * 0.707)
            cosw = math.cos(w0)
            a0 = 1.0 + alpha
            if highpass:
                b0, b1, b2 = (1 + cosw) / 2, -(1 + cosw), (1 + cosw) / 2
            else:
                b0, b1, b2 = (1 - cosw) / 2, 1 - cosw, (1 - cosw) / 2
            return (dict(b0=b0, b1=b1, b2=b2,
                         a1=-2 * cosw, a2=1 - alpha), a0)

        hp, hp_a0 = biquad(self.mic_hpf_hz, True)
        self._hp, self._hp_a0 = hp, hp_a0
        self._hp2, self._hp2_a0 = hp, hp_a0
        self._lp, self._lp_a0 = biquad(self.mic_lpf_hz, False)

        # 3 kHz / +3 dB / Q=1.0: radyo konusmasi icin anlasilirlik bandi.
        f0 = 3000.0
        A = 10 ** (3.0 / 40.0)
        w0 = 2.0 * math.pi * f0 / fs
        alpha = math.sin(w0) / 2.0
        cosw = math.cos(w0)
        a0 = 1.0 + alpha / A
        self._peq = dict(b0=(1 + alpha * A) / a0,
                         b1=(-2 * cosw) / a0,
                         b2=(1 - alpha * A) / a0,
                         a1=(-2 * cosw) / a0,
                         a2=(1 - alpha / A) / a0)
        self._peq_a0 = 1.0
        alpha_lp = 1.0 - math.exp(-2.0 * math.pi * 6500.0 / fs)
        self._deesser_a = min(0.95, max(0.0, alpha_lp))

    def _denoise_block(self, vals, ref=None):
        """Spektral gürültü sıyırma + yankı bastırma - WOLA (sqrt-Hann, %50).

        Blok sınırlarındaki klikleri önlemek için analiz/sentez penceresi ve
        overlap-add kullanılır. ``ref`` verilirse (lokal dinlemeye giden,
        mikrofon karışmamış ses), aynı frekans bantlarında referansın gücü
        mikrofon gücüne eklenir ve Wiener benzeri bir katsayıyla bastırılır.
        Böylece kulaklıktan mikrofona kaçan müzik/kendi sesi tekrar yayına
        gitmez; referans olmadan davranış değişmez.
        """
        if not _HAS_NUMPY or len(vals) < 64:
            return vals
        if not (self.mic_denoise or getattr(self, "mic_hum_filter", False)):
            return vals
        try:
            N = len(vals)
            H = N // 2
            if self._den_win is None or len(self._den_win) != N:
                self._den_win = _np.sqrt(_np.hanning(N)).astype(_np.float32)
                self._den_in_tail = _np.zeros(H, dtype=_np.float32)
                self._den_out_carry = _np.zeros(H, dtype=_np.float32)

            win = self._den_win
            x_new = _np.asarray(vals, dtype=_np.float32) / 32768.0
            # Önceki girdinin son yarısı + yeni blok -> 2 çerçeve üretilecek.
            stream = _np.concatenate((self._den_in_tail, x_new))

            # Yankı referansı da aynı WOLA örtüşmesiyle hizalanır.
            rstream = None
            if self.mic_echo_cancel and ref is not None and _HAS_NUMPY:
                try:
                    if self._echo_tail is None or len(self._echo_tail) != H:
                        self._echo_tail = _np.zeros(H, dtype=_np.float32)
                    r_new = _np.asarray(ref, dtype=_np.float32) / 32768.0
                    if len(r_new) < N:
                        r_new = _np.concatenate(
                            (r_new, _np.zeros(N - len(r_new), dtype=_np.float32)))
                    elif len(r_new) > N:
                        r_new = r_new[-N:]
                    rstream = _np.concatenate((self._echo_tail, r_new))
                except Exception:
                    rstream = None

            # Sebeke ugultusu: 50 Hz (TR) ve 60 Hz (USB/ground loop) + katlari.
            # Cok dar bantlar bastirilir; konusma (300 Hz ustu) etkilenmez.
            hum_mask = None
            if getattr(self, "mic_hum_filter", False):
                if (self._hum_mask is None
                        or len(self._hum_mask) != N // 2 + 1):
                    mask = _np.ones(N // 2 + 1, dtype=_np.float32)
                    # FFT cozunurlugu ~21.5 Hz/bin; frekans toleransi yerine
                    # en yakin bin ve komsulari bastirilir (kacan harmonik olmaz).
                    adim = SAMPLE_RATE / float(N)
                    for taban in (50.0, 60.0):
                        for k in range(1, 7):
                            f = taban * k
                            if f > 380.0:
                                break
                            merkez = int(round(f / adim))
                            for ofs, kazanc in ((0, 0.01), (-1, 0.2), (1, 0.2)):
                                idx = merkez + ofs
                                if 0 <= idx < len(mask):
                                    mask[idx] = min(float(mask[idx]), kazanc)
                    self._hum_mask = mask
                hum_mask = self._hum_mask

            parcalar = []
            carry = self._den_out_carry
            pos = 0
            while pos + N <= len(stream):
                frame = stream[pos:pos + N]
                basla = pos          # döngü içinde pos bir sonraki konum
                pos += H
                spec = _np.fft.rfft(frame * win)
                p = spec.real * spec.real + spec.imag * spec.imag + 1e-12
                mean_p = float(p.mean())
                if self._noise_psd is None:
                    # Ilk cerceve konusma icerebilir; tamamini gurultu
                    # profili yaparsak ilk sozler bastirilir. Dusuk baslangic.
                    self._noise_psd = p.copy() * 0.25
                    self._noise_power = mean_p * 0.25
                elif mean_p < max(self._noise_power * 1.5, 1e-10):
                    self._noise_psd = _np.minimum(self._noise_psd, p) * 0.92 + p * 0.08
                    self._noise_power = self._noise_power * 0.92 + mean_p * 0.08
                else:
                    self._noise_psd *= 0.9997

                gain = 1.0 - (1.2 * self._noise_psd) / p
                # Zemin 0.04 (-28 dB) sesi boguyordu; 0.18 ile konusma korunur.
                _np.clip(gain, 0.18, 1.0, out=gain)
                prev = self._noise_gain_prev
                if prev is None or prev.shape != gain.shape:
                    self._noise_gain_prev = gain.copy()
                else:
                    # Zaman yumuşatması: müzikal gürültü (chirp) oluşmasın.
                    _np.maximum(gain, prev * 0.82, out=gain)
                    self._noise_gain_prev = gain.copy()

                if not self.mic_denoise:
                    # Sadece ugultu filtresi acik: gurultu siyirma yapilmaz.
                    gain[:] = 1.0

                if rstream is not None:
                    try:
                        rframe = rstream[basla:basla + N]
                        if len(rframe) == N:
                            R = _np.fft.rfft(rframe * win)
                            see = float(self.mic_echo_leak) * (
                                R.real * R.real + R.imag * R.imag)
                            # Referansın olduğu bantta mikrofon kazancını indir.
                            ge = p / (p + see + 1e-12)
                            prev_e = self._echo_gain_prev
                            if prev_e is None or prev_e.shape != ge.shape:
                                self._echo_gain_prev = ge.copy()
                            else:
                                ge = 0.5 * ge + 0.5 * prev_e
                                self._echo_gain_prev = ge.copy()
                            _np.clip(ge, 0.06, 1.0, out=ge)
                            gain = gain * ge
                    except Exception:
                        pass

                if hum_mask is not None:
                    gain = gain * hum_mask
                y = _np.fft.irfft(spec * gain, n=N) * win
                parcalar.append(y[:H] + carry)   # overlap-add
                carry = y[H:]

            self._den_in_tail = stream[-H:].copy()
            self._den_out_carry = carry
            if rstream is not None:
                self._echo_tail = rstream[-H:].copy()
            if not parcalar:
                return vals
            return (_np.concatenate(parcalar) * 32768.0).tolist()
        except Exception:
            return vals

    @staticmethod
    def _mic_limit(v, knee=24000.0, ceiling=32000.0):
        """Sert kırpma yerine yumuşak doyma (hışırtı/distortion önleme)."""
        av = abs(v)
        if av <= knee:
            return v
        span = ceiling - knee
        nv = knee + span * (1.0 - math.exp(-(av - knee) / span))
        return nv if v >= 0 else -nv

    def _process_mic(self, floats, ref=None):
        if not floats:
            return []
        n = len(floats)
        peak = max(1.0, max(abs(v) for v in floats))

        if self._mic_floor_missing:
            # Ilk blok konusma olabilir; esik konusmanin ustunde kalmasin.
            self._mic_floor = min(float(peak) * 0.50, 250.0)
            self._mic_floor_missing = False
        elif peak < self._mic_floor:
            self._mic_floor = self._mic_floor * 0.90 + peak * 0.10
        elif peak < 1200.0:
            # Surekli dusuk seviyeli oda/kulaklik arka plani: tabani cabuk
            # takip et, gate dis sesi konusma sanip acmasin.
            self._mic_floor = self._mic_floor * 0.95 + peak * 0.05
        else:
            # Gercek konusmada taban yavas buyur; uzun konusmada esik
            # 900'u gecip sessiz bir mikrofona donmesin.
            self._mic_floor = min(
                self._mic_floor * 0.999 + peak * 0.001, 900.0)

        if not hasattr(self, "_lp"):
            self._init_mic_coeffs()

        lp, hpb, peq = self._lp, self._hp, self._peq
        lpa0, hpa0 = self._lp_a0, self._hp_a0
        hd1, hd2, hd3, hd4 = self.mic_hpf
        ld1, ld2 = self.mic_lpf
        ed1, ed2 = self._eq_state
        hb0, hb1, hb2 = hpb["b0"], hpb["b1"], hpb["b2"]
        ha1, ha2 = hpb["a1"], hpb["a2"]
        lb0, lb1, lb2 = lp["b0"], lp["b1"], lp["b2"]
        la1, la2 = lp["a1"], lp["a2"]
        eb0, eb1, eb2 = peq["b0"], peq["b1"], peq["b2"]
        ea1, ea2 = peq["a1"], peq["a2"]
        filtreli = []
        ekle = filtreli.append
        for v in floats:
            # Cift kademeli high-pass: dis/dusuk frekans sesleri 24 dB/oct
            # ile surelir, 85 Hz ustundeki konusma korunur.
            y1 = (hb0 * v + hd1) / hpa0
            hd1 = hb1 * v - ha1 * y1 + hd2
            hd2 = hb2 * v - ha2 * y1
            y2 = (hb0 * y1 + hd3) / hpa0
            hd3 = hb1 * y1 - ha1 * y2 + hd4
            hd4 = hb2 * y1 - ha2 * y2
            y3 = (lb0 * y2 + ld1) / lpa0
            ld1 = lb1 * y2 - la1 * y3 + ld2
            ld2 = lb2 * y2 - la2 * y3
            if self.mic_eq:
                xeq = y3
                y3 = eb0 * xeq + ed1
                ed1 = eb1 * xeq - ea1 * y3 + ed2
                ed2 = eb2 * xeq - ea2 * y3
            ekle(y3)
        self.mic_hpf = [hd1, hd2, hd3, hd4]
        self.mic_lpf = [ld1, ld2]
        self._eq_state = [ed1, ed2]

        temiz = self._denoise_block(filtreli, ref=ref)

        # Dinamik de-esser: saptanan tizlikte sinyali iki kademeli 6.5 kHz
        # alçak geçirene yumusacik karistirir; 3 kHz presence bandi korunur.
        if self.mic_deesser:
            a = getattr(self, "_deesser_a", 0.65)
            lp1 = self._deesser_lp1
            lp2 = self._deesser_lp2
            env = self._deesser_env
            ds = []
            for v in temiz:
                lp1 += a * (v - lp1)
                lp2 += a * (lp1 - lp2)
                ah = abs(v - lp1)
                if ah > env:
                    env = 0.60 * env + 0.40 * ah
                else:
                    env = 0.96 * env + 0.04 * ah
                kesme = min(0.95, (env - 700.0) / 800.0) if env > 700.0 else 0.0
                ds.append(v * (1.0 - kesme) + lp2 * kesme)
            self._deesser_lp1 = lp1
            self._deesser_lp2 = lp2
            self._deesser_env = env
            temiz = ds

        # Histerezisli, yumuşak geçişli noise gate (kesik kesik konuşma yok).
        rms = math.sqrt(sum(v * v for v in temiz) / max(1, n))
        taban = max(self._mic_floor * 1.4, 30.0)
        acilis = taban * (0.75 if self.mic_denoise else 1.0)
        if not self._gate_open and rms > acilis:
            self._gate_open = True
            self._gate_hold = 4          # ~180 ms: hece aralarinda kapani
            # BAS KONUS'a basilan ilk hece yumusatilmadan direk yayina gider.
            self._gate_env = 1.0
        elif self._gate_open:
            if rms < acilis * 0.55:
                if self._gate_hold > 0:
                    self._gate_hold -= 1
                else:
                    self._gate_open = False
            else:
                self._gate_hold = 4
        hedef = 1.0 if (self.mic_gate and self._gate_open) else 0.0
        katsayi = 0.50 if hedef > self._gate_env else 0.08
        self._gate_env += (hedef - self._gate_env) * katsayi
        if self._gate_env < 0.001:
            return [0] * n

        g = self.mic_boost * self.mic_gain * self._gate_env
        out = [v * g for v in temiz]

        # Yumusak kompresor (3:1): patlamalari ve mesafe degisimlerini
        # dengelemeden sert kisik ses uretmeden seviyeyi sabitler.
        if self.mic_comp:
            env = self._comp_env
            komprese = []
            for v in out:
                av = abs(v)
                if av > env:
                    env = 0.65 * env + 0.35 * av
                else:
                    env = 0.94 * env + 0.06 * av
                if env > 5000.0:
                    gr = (20.0 * math.log10(env / 5000.0)) * (1.0 - 1.0 / 3.0)
                    kats = 10.0 ** (-gr / 20.0)
                else:
                    kats = 1.0
                komprese.append(v * kats)
            self._comp_env = env
            out = komprese

        if self.mic_agc:
            out_rms = math.sqrt(sum(v * v for v in out) / max(1, n))
            if out_rms > 1.0:
                istenen = min(4.0, max(0.35, (0.20 * 32768.0) / out_rms))
                # Toparlanma 0.03 (~1,5 sn) oldugu icin bir patlama sonrasi
                # ses uzun sure kisik kaliyordu; 0.10 ile cabuk normale doner.
                k = 0.20 if istenen < self._agc_gain else 0.10
                self._agc_gain += (istenen - self._agc_gain) * k
            out = [v * self._agc_gain for v in out]

        return [int(self._mic_limit(v)) for v in out]

    @property
    def mic_floor(self):
        return getattr(self, "_mic_floor", 0.0)

    @property
    def is_talking(self):
        with self._talking_lock:
            return self._is_talking

    @property
    def remaining_seconds(self):
        if not self._frames:
            return 0
        return max(0.0, (len(self._frames) - self._frame_pos)
                   / float(SAMPLE_RATE))

    AUDIO_EXTS = (".mp3", ".ogg", ".wav", ".flac", ".m4a", ".aac", ".wma",
                  ".opus", ".webm")

    def scan_folder(self, folder):
        exts = self.AUDIO_EXTS
        found = []
        if os.path.isdir(folder):
            for root, _, files in os.walk(folder):
                for fn in sorted(files):
                    if fn.lower().endswith(exts):
                        found.append((os.path.join(root, fn), fn))
        with self._lock:
            self._invalidate_preload()
            self.queue.extend(found)
        return found

    def add_song(self, path, index=None, istek=False):
        title = os.path.basename(path)
        with self._lock:
            self._invalidate_preload()
            if istek:
                key = self._istek_key(path)
                idx = 0
                for i, (p, _t) in enumerate(self.queue):
                    if self._istek_key(p) in self.istek_paths:
                        idx = i + 1
                self.queue.insert(idx, (path, title))
                self.istek_paths.add(key)
                if self.current_index >= idx:
                    self.current_index += 1
                self._planned_index = self.first_istek_index()
                self._start_preload()
                return (path, title)
            if index is None:
                self.queue.append((path, title))
            else:
                idx = min(max(index, 0), len(self.queue))
                self.queue.insert(idx, (path, title))
                if self.current_index >= idx:
                    self.current_index += 1
                if idx == 0 and self.current_index >= 0:
                    self._planned_index = 0
                    self._zorla_yol = path
                self._start_preload()
        return (path, title)

    def _istek_key(self, path):
        return os.path.normcase(os.path.normpath(path))

    def is_istek(self, index_or_path):
        with self._lock:
            if isinstance(index_or_path, int):
                if 0 <= index_or_path < len(self.queue):
                    return self._istek_key(
                        self.queue[index_or_path][0]) in self.istek_paths
                return False
            return self._istek_key(index_or_path) in self.istek_paths

    def istek_count(self):
        with self._lock:
            return len(self.istek_paths)

    def first_istek_index(self):
        with self._lock:
            for i, (p, _t) in enumerate(self.queue):
                if self._istek_key(p) in self.istek_paths:
                    return i
            return None

    def istek_sirasi(self, path):
        key = self._istek_key(path)
        with self._lock:
            n = 0
            for (p, _t) in self.queue:
                if self._istek_key(p) in self.istek_paths:
                    n += 1
                    if self._istek_key(p) == key:
                        return n
            return 0

    def remove_song(self, index):
        with self._lock:
            if 0 <= index < len(self.queue):
                self._invalidate_preload()
                self.istek_paths.discard(self._istek_key(self.queue[index][0]))
                return self.queue.pop(index)
        return None

    def reorder_queue(self, old_index, new_index):
        with self._lock:
            self._invalidate_preload()
            if not (0 <= old_index < len(self.queue)):
                return False
            if not (0 <= new_index < len(self.queue)):
                return False
            if old_index == new_index:
                return False
            item = self.queue.pop(old_index)
            self.queue.insert(new_index, item)
            if self.current_index == old_index:
                self.current_index = new_index
            elif self.current_index > old_index and self.current_index <= new_index:
                self.current_index -= 1
            elif self.current_index < old_index and self.current_index >= new_index:
                self.current_index += 1
        return True

    def reorder_played(self, old_index, new_index):
        if not (0 <= old_index < len(self.played)):
            return False
        if not (0 <= new_index < len(self.played)):
            return False
        if old_index == new_index:
            return False
        item = self.played.pop(old_index)
        self.played.insert(new_index, item)
        return True

    def clear_queue(self):
        with self._lock:
            self._invalidate_preload()
            self.queue = []
            self.istek_paths = set()

    def add_single(self, path):
        title = os.path.basename(path)
        try:
            frames = self._decode_file(path)
            duration = len(frames) / float(SAMPLE_RATE)
        except Exception:
            frames = None
            duration = 0.0
        self.singles.append((path, title, duration, frames))
        return duration

    def remove_single(self, index):
        if 0 <= index < len(self.singles):
            return self.singles.pop(index)
        return None

    def clear_singles(self):
        self.singles = []

    def play_single_index(self, index):
        if not (0 <= index < len(self.singles)):
            return False
        path, title, dur, frames = self.singles[index]
        if frames is None:
            try:
                frames = self._decode_file(path)
            except Exception:
                return False
            self.singles[index] = (path, title, dur, frames)
        self._voice_stream_done = True
        self.jingle_frames = frames
        self.jingle_pos = 0
        self.jingle_title = title
        self.ad_active = False
        self.on_single_state(True, title)
        self.on_status(f"Single caliyor: {title}")
        return True

    def stop_single(self):
        was_ad = self.ad_active
        self.jingle_frames = None
        self.jingle_pos = 0
        self._voice_anons_active = False
        self._pending_voice_anons = None
        self.on_single_state(False, self.jingle_title)
        if was_ad:
            self.ad_active = False
            self.on_ad_state(False, self.jingle_title)
        self._restore_anons_duck()
        self.jingle_title = ""
        self._jingle_bitti_aftermath()
        self.on_status("Single durduruldu, sarki sesi acildi.")

    def enqueue_voice_anons(self, frames, title="Sesli Anons",
                            mute_music=False):
        """Anonsu calan sarkiyi kesmeden siradaki sarki gecisine alir."""
        frames = list(frames or [])
        if not frames or not self.voice_anons_enabled:
            return False
        with self._lock:
            self._anons_kuyrugu.append((frames, title, bool(mute_music)))
            # Cok birikirse en eski anonsu dusur; sarkilar arka arkaya
            # anonsa bogulmasin.
            while len(self._anons_kuyrugu) > 6:
                self._anons_kuyrugu.pop(0)
        return True

    def play_voice_anons(self, frames, title="Sesli Anons", mute_music=False):
        frames = list(frames or [])
        if not frames:
            return False
        if not self.voice_anons_enabled:
            return False
        if self.ad_active and self.jingle_frames is not None:
            self._pending_voice_anons = (frames, title, bool(mute_music))
            return True
        # Sarki caliyorsa anonsu hemen baslatma; sarki bitince cal.
        # Duraklatilmis yayinda sarki "calmiyor" sayilir; anons hemen girsin.
        with self._lock:
            sarki_caliyor = (not self.paused
                             and self._frames is not None
                             and self._frame_pos < len(self._frames))
            baska_anons = (self._voice_anons_active
                           and self.jingle_frames is not None)
        if sarki_caliyor or baska_anons:
            return self.enqueue_voice_anons(frames, title, mute_music)
        return self._start_voice_anons_now(frames, title, mute_music)

    def begin_voice_anons_stream(self, title="Sesli Anons", mute_music=False):
        """TTS ilk parçasi gelmeden anonsu baslatir; parcalar sonradan eklenir."""
        if not self.voice_anons_enabled:
            return False
        # Sarki calarken canli akis baslatma; anons kuyruga alinacak.
        with self._lock:
            if (not self.paused and self._frames is not None
                    and self._frame_pos < len(self._frames)):
                return False
            if self.ad_active and self.jingle_frames is not None:
                return False
            if self._voice_anons_active and self.jingle_frames is not None:
                return False
        return self._start_voice_anons_now([], title, mute_music, stream=True)

    def append_voice_anons_frames(self, frames):
        if not frames or self.jingle_frames is None:
            return False
        # Akis bittiyse veya baska bir jingle ile degistirildiyse gec gelen
        # parcalari yanlis anonsa ekleme.
        if self._voice_stream_done:
            return False
        # Ilk parca gelene kadar calma dongusu sessizlik uretip jingle_pos'u
        # ilerletir. Yeni sesi tam o noktaya hizalamak icin arayi sifirla doldur.
        eksik = self.jingle_pos - len(self.jingle_frames)
        if eksik > 0:
            self.jingle_frames.extend([0.0] * eksik)
        self.jingle_frames.extend(frames)
        return True

    def finish_voice_anons_stream(self):
        self._voice_stream_done = True

    def _start_voice_anons_now(self, frames, title, mute_music=False,
                               stream=False):
        if self._running and self.paused:
            # Manuel/kullanici pause'u anons bitince geri yuklenir.
            # BAS KONUS artik paused kullanmiyor, bu yuzden sadece True.
            self._anons_paused_was = True
            self.paused = False
        else:
            self._anons_paused_was = None
        # Gelen mesaj anonslarinda muzik tamamen durur; diger anonslarda
        # arka planda kisik kalir. Bitis deger geri yuklenir.
        hedef = 0.0 if mute_music else 0.03
        self._anons_duck_restore = self.jingle_duck_min
        self.jingle_duck_min = hedef
        self.jingle_duck = hedef
        self.jingle_frames = frames
        self.jingle_pos = 0
        self.ad_active = False
        self._voice_anons_active = True
        self._voice_stream_done = not stream
        self.jingle_title = title
        self.on_single_state(True, title)
        self.on_status("Sesli anons caliniyor...")
        return True

    def _sinirda_anons_baslat(self):
        """Sarki bitti; bekleyen anonsu baslatir.

        True donerse anons basladi ve siradaki sarki anons bitince
        baslayacak. False donerse bekleyen anons yok.
        """
        with self._lock:
            if not self.voice_anons_enabled:
                self._anons_kuyrugu.clear()
                self._sinir_bekliyor = False
                return False
            if not self._anons_kuyrugu:
                self._sinir_bekliyor = False
                return False
            frames, title, mute = self._anons_kuyrugu.pop(0)
            self._sinir_bekliyor = True
        self._frames = None
        self.current = None
        self.current_index = -1
        self._start_voice_anons_now(frames, title, mute)
        return True

    def stop_voice_anons(self):
        self._pending_voice_anons = None
        with self._lock:
            self._anons_kuyrugu.clear()
            sinirda = self._sinir_bekliyor
            self._sinir_bekliyor = False
        if self._voice_anons_active and self.jingle_frames is not None:
            jtitle = self.jingle_title or ""
            self.jingle_frames = None
            self.jingle_pos = 0
            self.jingle_title = ""
            self._voice_anons_active = False
            self._voice_stream_done = True
            self.jingle_duck_min = self._jingle_duck_min_df
            self._restore_anons_duck()
            self.on_single_state(False, jtitle)
            self.on_status("Sesli anons kapatildi (aninda).")
            # Sarki gecisi anonsu durdurulduysa yayin sessizlikte kalmasin;
            # siradaki sarkiya devam et.
            if sinirda:
                try:
                    if (self.auto_dj or self.first_istek_index() is not None
                            or bool(self.queue)):
                        self.play_next()
                    else:
                        self._frames = None
                        self.current = None
                        self._deferred_song_change = None
                        self.on_song_change("")
                        self.on_status("Sarki bitti - siradaki yok")
                except Exception:
                    pass
            return True
        self._voice_anons_active = False
        self._voice_stream_done = True
        return False

    def _restore_anons_duck(self):
        if self._anons_duck_restore is not None:
            self.jingle_duck_min = self._anons_duck_restore
            self._anons_duck_restore = None
        if self._anons_paused_was is not None:
            self.paused = self._anons_paused_was
            self._anons_paused_was = None
        # BAS KONUS artik muzigi duraklatmiyor; sadece duck'ı %1'de tutuyor.
        # ptt_paused iken _play_loop zaten seviyeyi sabitliyor, burada
        # paused=açmak yanlis olur.

    @property
    def jingle_active(self):
        return self.jingle_frames is not None

    def reorder_singles(self, old_index, new_index):
        if not (0 <= old_index < len(self.singles)):
            return False
        if not (0 <= new_index < len(self.singles)):
            return False
        if old_index == new_index:
            return False
        item = self.singles.pop(old_index)
        self.singles.insert(new_index, item)
        return True

    def play_ad_index(self, index):
        if not (0 <= index < len(self.singles)):
            return False
        path, title, dur, frames = self.singles[index]
        if frames is None:
            try:
                frames = self._decode_file(path)
            except Exception:
                return False
            self.singles[index] = (path, title, dur, frames)
        self._voice_stream_done = True
        self.jingle_frames = frames
        self.jingle_pos = 0
        self.jingle_title = title
        self.ad_active = True
        self.on_single_state(True, title)
        self.on_ad_state(True, title)
        self.on_status(f"Reklam caliyor (muzik kislildi): {title}")
        return True

    def set_ads_enabled(self, enabled):
        self.ads_enabled = bool(enabled)
        if enabled:
            self.next_ad_time = time.time() + self.ad_interval_min * 60
            self.on_status(f"Oto-reklam ACIK - her {self.ad_interval_min} dk'da bir "
                           "radyo reklami calar, muzik kislir.")
        else:
            self.next_ad_time = None
            self.ad_active = False
            self._start_ad = None

    def set_ad_interval(self, minutes):
        self.ad_interval_min = max(1, int(minutes))
        if self.ads_enabled:
            self.next_ad_time = time.time() + self.ad_interval_min * 60

    def secs_to_next_ad(self):
        if not (self.ads_enabled and self.next_ad_time):
            return 0
        if self.jingle_active and self.ad_active:
            return 0
        return max(0.0, self.next_ad_time - time.time())

    def queue_start_ad(self, frames, title="Reklam"):
        frames = list(frames or [])
        if not frames:
            return False
        self._start_ad = (frames, title)
        return True

    def _ad_frames(self):
        if not self.singles:
            return None, ""
        idx = self._ad_idx % len(self.singles)
        self._ad_idx += 1
        path, title, dur, frames = self.singles[idx]
        if frames is None:
            try:
                frames = self._decode_file(path)
            except Exception:
                return None, ""
            self.singles[idx] = (path, title, dur, frames)
        return frames, title

    def _maybe_auto_ad(self):
        if not (self._running and self.ads_enabled and self.next_ad_time):
            return
        if not self.singles:
            self.next_ad_time = time.time() + self.ad_interval_min * 60
            return
        if time.time() < self.next_ad_time:
            return
        frames, title = self._ad_frames()
        self.next_ad_time = time.time() + self.ad_interval_min * 60
        if frames is None:
            return
        self._start_ad = (frames, title)

    def _start_ad_baslat(self):
        if self._start_ad is None or self.jingle_frames is not None:
            return False
        frames, title = self._start_ad
        self._start_ad = None
        self.jingle_frames = frames
        self.jingle_pos = 0
        self.jingle_title = title
        self.jingle_duck = 0.05
        self.ad_active = True
        self.on_single_state(True, title)
        self.on_ad_state(True, title)
        self.on_status("Reklam caliyor (sarki basinda, anons'tan once): " + title)
        return True

    def _flush_deferred_song_change(self):
        if self._deferred_song_change is None:
            return
        title = self._deferred_song_change
        self._deferred_song_change = None
        self.on_song_change(title)

    def _jingle_bitti_aftermath(self):
        # Sarki bitti, anonslar caliyor: once kalan anonslar, sonra sarki.
        if self._sinir_bekliyor:
            if self.jingle_frames is not None:
                # Baska bir anons araya girdi; once onun bitmesini bekle.
                return
            if self._sinirda_anons_baslat():
                return
            self._sinir_bekliyor = False
            if not self.paused and (self.auto_dj or
                                    self.first_istek_index()
                                    is not None or
                                    bool(self.queue)):
                self.play_next()
            else:
                self._frames = None
                self.current = None
                self._deferred_song_change = None
                self.on_song_change("")
                self.on_status("Sarki bitti - siradaki yok")
            return
        if self._deferred_song_start is not None:
            with self._lock:
                if self._stop_flag or not self._running or self.paused:
                    return
                idx, path, title, frames = self._deferred_song_start
                self._deferred_song_start = None
                self._start_song_frames(idx, path, title, frames)
            return
        bekleyen = self._pending_voice_anons
        self._pending_voice_anons = None
        if bekleyen is not None and self.jingle_frames is None:
            if len(bekleyen) == 3:
                frames, title, mute = bekleyen
            else:
                frames, title = bekleyen
                mute = False
            # Reklamdan sonra da sarkiyi kesme; anonsu sinirda cal.
            self.enqueue_voice_anons(frames, title, mute)
            self._flush_deferred_song_change()
            return
        self._flush_deferred_song_change()

    def move_played_to_queue(self, index, insert=0):
        with self._lock:
            if not (0 <= index < len(self.played)):
                return False
            item = self.played.pop(index)
            insert = max(0, min(insert, len(self.queue)))
            self.queue.insert(insert, item)
            self._invalidate_preload()
        return True

    def play_index(self, index):
        with self._lock:
            if 0 <= index < len(self.queue):
                self.current_index = index
                self._invalidate_preload()
                return self._load_current()
        return False

    def play_next(self):
        with self._lock:
            if not self.queue:
                self._frames = None
                self.current = None
                self.current_index = -1
                self._planned_index = None
                self.on_status("Kuyruk bos - eklenecek sarki yok")
                return False
            idx = self._planned_index
            if idx is None:
                idx = self._plan_next()
            if idx is None:
                return False
            if (self._zorla_yol is not None
                    and 0 <= idx < len(self.queue)
                    and self.queue[idx][0] == self._zorla_yol):
                self._zorla_yol = None
            if self._preloaded and self._preloaded[0] == idx:
                _, path, title, frames = self._preloaded
                self._preloaded = None
                self._apply_frames(idx, path, title, frames)
                return True
            self.current_index = idx
            return self._load_current()

    def _plan_next(self):
        with self._lock:
            if not self.queue:
                self._planned_index = None
                return None
            ist = self.first_istek_index()
            if ist is not None:
                self._planned_index = ist
                return ist
            if self._zorla_yol:
                for i, (p, _t) in enumerate(self.queue):
                    if p == self._zorla_yol:
                        self._planned_index = i
                        return i
                self._zorla_yol = None
            if self.auto_dj:
                # OTO DJ acikken liste karma (rastgele) calar.
                import random
                self._planned_index = random.randrange(len(self.queue))
            else:
                # OTO DJ kapaliyken liste bastan sona sirali calar.
                base = self.current_index if self.current_index >= 0 else -1
                self._planned_index = (base + 1) % len(self.queue)
            return self._planned_index

    def _start_preload(self):
        with self._lock:
            self._preloaded = None
            idx = self._plan_next()
            if idx is None or idx == self.current_index:
                return
            path, title = self.queue[idx]
            self._preload_gen += 1
            gen = self._preload_gen
        self._preload_thread = threading.Thread(
            target=self._preload_worker, args=(gen, idx, path, title),
            daemon=True, name="PreloadThread")
        self._preload_thread.start()

    def _preload_worker(self, gen, idx, path, title):
        try:
            frames = self._decode_file(path)
        except Exception:
            return
        if gen != self._preload_gen:
            return
        with self._lock:
            if gen == self._preload_gen:
                self._preloaded = (idx, path, title, frames)

    def _invalidate_preload(self):
        with self._lock:
            self._preload_gen += 1
            self._preloaded = None
            self._planned_index = None

    def _load_current(self):
        with self._lock:
            if not (0 <= self.current_index < len(self.queue)):
                return False
            path, title = self.queue[self.current_index]
            try:
                frames = self._decode_file(path)
            except Exception as e:
                self.on_status(f"Sarki yuklenemedi ({title}): {e}")
                self._invalidate_preload()
                self.istek_paths.discard(self._istek_key(path))
                self.queue.pop(self.current_index)
                self.on_status("Bozuk sarki kuyruktan cikarildi.")
                return False
            self._apply_frames(self.current_index, path, title, frames)
            return True

    def _decode_file(self, path):
        if _HAS_MINIAUDIO:
            try:
                return self._decode_miniaudio(path)
            except Exception:
                alt = self._ascii_copy(path)
                if alt:
                    try:
                        return self._decode_miniaudio(alt)
                    finally:
                        try:
                            os.remove(alt)
                        except Exception:
                            pass
                raise
        return self._load_wav(path)

    @staticmethod
    def _decode_miniaudio(path):
        dec = miniaudio.decode_file(
            path, miniaudio.SampleFormat.SIGNED16, CHANNELS, SAMPLE_RATE)
        return _pcm_to_float(bytes(dec.samples), 2)

    @staticmethod
    def _ascii_copy(path):
        try:
            if path.isascii():
                return None
        except Exception:
            return None
        try:
            tgt = os.path.join(
                tempfile.gettempdir(), "dj_" + uuid.uuid4().hex[:10] + ".mp3")
            shutil.copyfile(path, tgt)
            return tgt
        except Exception:
            return None

    def _apply_frames(self, idx, path, title, frames):
        key = self._istek_key(path)
        with self._lock:
            if (self.voice_anons_enabled and key in self.istek_paths
                    and self._istek_voice.get(key)):
                kisa = self._istek_voice.pop(key)
                self._deferred_song_start = (idx, path, title, frames)
                self._frames = None
                self.current = None
                self.current_index = -1
                # Onceki sesli anons akisi varsa kapat; gec gelen parcalar
                # bu yeni jingle'a eklenmesin.
                self._voice_stream_done = True
                self._anons_paused_was = None
                self.paused = False
                self.jingle_frames = kisa
                self.jingle_pos = 0
                self.jingle_title = "Istek Anons"
                self.ad_active = False
                self._voice_anons_active = True
                self.on_single_state(True, "Istek Anons")
                self.on_status("Istek anonsu caliniyor, sarki anonstan sonra baslar...")
                return
            self._start_song_frames(idx, path, title, frames)

    def _start_song_frames(self, idx, path, title, frames):
        with self._lock:
            self._frames = frames
            self._frame_pos = 0
            self.current_index = idx
            self.current = (path, title)
            self.paused = False
            self._sinir_bekliyor = False
            self.jingle_duck = 1.0
            self.current_duration = len(frames) / float(SAMPLE_RATE)
            self.current_elapsed = 0.0
            self.duck_current = 1.0
            self._deferred_song_start = None
            self._ensure_booth()
            self._maybe_auto_ad()
            if self._start_ad_baslat():
                self._deferred_song_change = title
            else:
                self._deferred_song_change = None
                self.on_song_change(title)
            self.on_status(f"Caliniyor: {title}")
            self._start_preload()

    def register_istek_anons(self, path, frames):
        frames = list(frames or [])
        if not frames:
            return False
        if not self.voice_anons_enabled:
            return False
        with self._lock:
            self._istek_voice[self._istek_key(path)] = frames
            if len(self._istek_voice) > 64:
                self._istek_voice = dict(list(self._istek_voice.items())[-64:])
            return True

    def peek_istek_anons(self, path):
        with self._lock:
            return self._istek_voice.get(self._istek_key(path)) is not None

    def _load_wav(self, path):
        with wave.open(path, "rb") as w:
            n = w.getnframes()
            data = w.readframes(n)
        return _pcm_to_float(data, 2)

    def mark_current_played(self):
        with self._lock:
            if self.current:
                path, title = self.current
                self.played[:] = [(p, t) for (p, t) in self.played if t != title]
                self.played.insert(0, (path, title))
                if len(self.played) > 200:
                    self.played = self.played[:200]
                k = self.current_index
                if 0 <= k < len(self.queue):
                    if self._planned_index is not None:
                        if self._planned_index == k:
                            self._planned_index = None
                        elif self._planned_index > k:
                            self._planned_index -= 1
                    self.istek_paths.discard(self._istek_key(self.queue[k][0]))
                    self.queue.pop(k)
                self.current_index = -1

    def _gecis_kazanci(self):
        """Sarki basi/sonu icin fade-in + fade-out carpanı (0..1)."""
        frames = self._frames
        if not frames:
            return 1.0
        toplam = len(frames)
        if toplam <= 0:
            return 1.0
        pos = max(0, self._frame_pos)
        # Cok kisa parcalarda fade suresi parcanin kendisini asmasin.
        sinir = max(1, toplam // 4)
        fi = min(int(self.fade_in_sec * SAMPLE_RATE), sinir)
        fo = min(int(self.fade_out_sec * SAMPLE_RATE), sinir)
        kazanc = 1.0
        if fi > 0 and pos < fi:
            kazanc = min(kazanc, pos / float(fi))
        kalan = toplam - pos
        if fo > 0 and kalan < fo:
            kazanc = min(kazanc, kalan / float(fo))
        return max(0.0, min(1.0, kazanc))

    def _play_loop(self):
        block_dur = FRAME_SIZE / float(SAMPLE_RATE)
        _zamanlayici = False
        try:
            from core.oncelik import ses_thread_oncelik, zamanlayici_basla
            ses_thread_oncelik(True)
            _zamanlayici = bool(zamanlayici_basla(1))
        except Exception:
            _zamanlayici = False
        _eski_gc = None
        try:
            _eski_gc = gc.get_threshold()
            gc.set_threshold(60000, 100, 100)
        except Exception:
            _eski_gc = None
        while self._running:
            try:
                self._maybe_auto_ad()
                if self._stop_flag:
                    self._stop_flag = False
                    self._frames = None
                    self.current = None
                    self.current_index = -1
                    self.paused = True
                    self._ptt_paused = False
                    self._deferred_song_change = None
                    self._deferred_song_start = None
                    self._sinir_bekliyor = False
                    self.on_song_change("")
                    self.on_status("Sarki durduruldu - yayin sessizlik ile suruyor.")
                if self.paused:
                    self._play_silence(block_dur,
                                       jingle=self.jingle_frames is not None)
                    continue
                if self._frames is None:
                    if self._deferred_song_start is not None:
                        with self._lock:
                            idx, path, title, frames = self._deferred_song_start
                            self._deferred_song_start = None
                            self._start_song_frames(idx, path, title, frames)
                        continue
                    if self.jingle_frames is not None:
                        self._play_silence(block_dur, jingle=True)
                    else:
                        self._play_silence(block_dur)
                    continue

                deadline = time.monotonic()
                while self._running and self._frame_pos < len(self._frames):
                    if self._stop_flag:
                        break
                    if self.paused:
                        time.sleep(0.01)
                        deadline = time.monotonic()
                        continue

                    deadline += block_dur
                    block = self._frames[
                        self._frame_pos:self._frame_pos + FRAME_SIZE]
                    self._frame_pos += FRAME_SIZE
                    self.current_elapsed = self._frame_pos / float(SAMPLE_RATE)

                    talking = self.is_talking
                    if self._ptt_paused:
                        # BAS KONUS: muzik %1'de sabit kalsin, mikrofon one ciksin.
                        self.duck_current = _PTT_MUSIC_LEVEL
                    elif talking and self.duck_enabled:
                        self.duck_current -= self.duck_speed_down
                    else:
                        self.duck_current += self.duck_speed_up
                    alt_sinir = (_PTT_MUSIC_LEVEL if self._ptt_paused
                                 else self.duck_volume)
                    self.duck_current = max(
                        alt_sinir, min(1.0, self.duck_current))

                    if self.jingle_frames is not None:
                        self.jingle_duck = max(
                            self.jingle_duck_min, self.jingle_duck - 0.12)
                    else:
                        self.jingle_duck = min(1.0, self.jingle_duck + 0.02)

                    gecis = self._gecis_kazanci()
                    mvol = (self.master_volume * self.duck_current
                            * self.jingle_duck * gecis)
                    music = _scale_list(block, mvol)
                    if mvol > 0.001:
                        peak = max(abs(v) for v in music) / 12000.0
                        self.music_level = max(peak, self.music_level * 0.78)
                    else:
                        self.music_level = max(0.0, self.music_level * 0.5)
                    self.music_level = min(1.0, self.music_level)

                    mix_src = music
                    if self.jingle_frames is not None:
                        jb = self.jingle_frames[self.jingle_pos:
                                                self.jingle_pos + FRAME_SIZE]
                        self.jingle_pos += FRAME_SIZE
                        if len(jb) < FRAME_SIZE:
                            jb = jb + [0.0] * (FRAME_SIZE - len(jb))
                        if max(jb) > 0.0:
                            jb_gain = [int(v * self.jingle_gain) for v in jb]
                            summed = [a + b for a, b in zip(music, jb_gain)]
                            mix_src = _soft_limit(summed)
                        if (self.jingle_pos >= len(self.jingle_frames)
                                and self._voice_stream_done):
                            jtitle = self.jingle_title or ""
                            self.jingle_frames = None
                            self.jingle_pos = 0
                            self.jingle_title = ""
                            self._voice_anons_active = False
                            self._restore_anons_duck()
                            self.on_single_state(False, jtitle)
                            if self.ad_active:
                                self.ad_active = False
                                self.on_ad_state(False, jtitle)
                            self.on_status(
                                "Single/reklam bitti, sarki sesi acildi.")
                            self._jingle_bitti_aftermath()

                    # Yanki referansi: lokal dinlemeye/hoparlore giden ses.
                    # Anons da referansa girer (mikrofona kacan anonsu bastirir).
                    self._push_echo_ref(mix_src)
                    # Muzik + jingle/TTS ayni referansta: lokal dinlemede de
                    # anons ve reklam duyulsun (yayinla birebir ayni mix).
                    booth_src = mix_src
                    if talking:
                        mic_ref = self._pull_echo_ref()
                        mic = self._process_mic(self._pull_mic(), ref=mic_ref)
                        mixed = _soft_limit(_mix_pcm(mix_src, mic, 1.0, 1.0))
                        # Kulaklikta kendi sesini duyabilmek icin mikrofon
                        # lokal dinlemeye de karisir. Hoparlor geri beslemesi
                        # _booth_write icinde cihaz turune gore kesilir.
                        booth = _soft_limit(_mix_pcm(booth_src, mic, 1.0, 1.0))
                    else:
                        mixed = mix_src
                        booth = booth_src

                    mp3 = self.conn_ready() and self._encode_chunk(mixed)
                    if self.conn.is_connected and mp3:
                        self.conn.send_bytes(mp3)

                    self._booth_write(booth)

                    now = time.monotonic()
                    if now < deadline:
                        diff = deadline - now
                        if diff > 0.003:
                            time.sleep(diff - 0.0015)
                        while time.monotonic() < deadline:
                            pass
                    else:
                        deadline = time.monotonic()

                if not self._running:
                    self._frames = None
                    self.current = None
                    self.current_index = -1
                    self.paused = False
                    self._deferred_song_change = None
                    self._sinir_bekliyor = False
                    self.on_song_change("")
                    self.on_status("Yayin durduruldu - sarki calmiyor.")
                    break
                if self._stop_flag:
                    self._stop_flag = False
                    self._frames = None
                    self.current = None
                    self.current_index = -1
                    self.paused = True
                    self._ptt_paused = False
                    self._deferred_song_change = None
                    self._deferred_song_start = None
                    self._sinir_bekliyor = False
                    self.on_song_change("")
                    self.on_status("Sarki durduruldu - yayin sessizlik ile suruyor.")
                    continue
                self.mark_current_played()
                # Once bekleyen anonslari cal; hicbir anons sarkiyi bolmesin.
                if self._sinirda_anons_baslat():
                    continue
                if not self.paused and (self.auto_dj or
                                        self.first_istek_index()
                                        is not None or
                                        bool(self.queue)):
                    self.play_next()
                else:
                    self._frames = None
                    self.current = None
                    self._deferred_song_change = None
                    self.on_song_change("")
                    self.on_status("Sarki bitti - siradaki yok")
            except Exception as e:
                self.on_status(f"Calma hatasi: {e}")
                time.sleep(0.1)
        try:
            from core.oncelik import zamanlayici_bitir
            if _zamanlayici:
                zamanlayici_bitir(1)
        except Exception:
            pass
        if _eski_gc is not None:
            try:
                gc.set_threshold(*_eski_gc)
            except Exception:
                pass

    def conn_ready(self):
        return self.conn.is_connected

    def _encode_chunk(self, int_list):
        if not self._enc:
            return b""
        try:
            data = _to_s16_bytes(int_list)
            mp3 = self._enc.encode(data)
            if len(mp3) > MP3_CHUNK_BYTES * 2:
                mp3 = mp3[: MP3_CHUNK_BYTES * 2]
            return mp3
        except Exception:
            return b""

    def _play_silence(self, block_dur, jingle=False):
        silence = [0] * FRAME_SIZE
        # PTT duraklatmasinda duck'ı dusuk tut; birakinca muzik yumusacik
        # yukselecek. Diger sessizlik durumlarinda eski davranis korunur.
        if not self._ptt_paused:
            self.duck_current = 1.0
        out = silence
        if jingle and self.jingle_frames is not None:
            jb = self.jingle_frames[self.jingle_pos: self.jingle_pos + FRAME_SIZE]
            self.jingle_pos += FRAME_SIZE
            if len(jb) < FRAME_SIZE:
                jb = jb + [0.0] * (FRAME_SIZE - len(jb))
            if max(jb) > 0.0:
                out = _soft_limit([int(v * self.jingle_gain) for v in jb])
            self.music_level = min(1.0, max(
                max(abs(v) for v in jb) / 12000.0, self.music_level * 0.85))
            if (self.jingle_pos >= len(self.jingle_frames)
                    and self._voice_stream_done):
                jtitle = self.jingle_title or ""
                self.jingle_frames = None
                self.jingle_pos = 0
                self.jingle_title = ""
                self._voice_anons_active = False
                self._restore_anons_duck()
                self.on_single_state(False, jtitle)
                if self.ad_active:
                    self.ad_active = False
                    self.on_ad_state(False, jtitle)
                self.on_status("Single/reklam bitti, sarki sesi acildi.")
                self._jingle_bitti_aftermath()
        else:
            self.music_level = max(0.0, self.music_level - 0.03)
        # Duraklatılmış yayında da PTT çalışmalı (önceden mikrofon sessizdi).
        # Referans mikrofon karışımından önceki lokal sestir (yankı kaynağı).
        self._push_echo_ref(out)
        # Jingle/TTS lokal dinlemede de duyulsun; sarki yokken tek ses
        # kaynagi anons oldugu icin referansin kendisi kullanilir.
        booth_base = out
        if self.is_talking:
            mic_ref = self._pull_echo_ref()
            mic = self._process_mic(self._pull_mic(), ref=mic_ref)
            out = _soft_limit(_mix_pcm(out, mic, 1.0, 1.0))
            booth_out = _soft_limit(_mix_pcm(booth_base, mic, 1.0, 1.0))
        else:
            booth_out = booth_base
        mp3 = self._encode_chunk(out)
        if self.conn.is_connected and mp3:
            self.conn.send_bytes(mp3)
        self._booth_write(booth_out)
        deadline = time.monotonic() + block_dur
        now = time.monotonic()
        if now < deadline:
            diff = deadline - now
            if diff > 0.003:
                time.sleep(diff - 0.0015)
            while time.monotonic() < deadline:
                pass
        else:
            time.sleep(0.001)

    def _pull_mic(self):
        # Mikrofon thread'i 2048'lik bloklar uretir. Calma dongusu ile
        # aralarindaki kucuk zaman sapmasi eksik blok uretir; karisim
        # gerisini sessizlikle doldurduğu icin saniyede ~21 klik (pit pit)
        # duyulur. Tam blok gelene kadar kisa sure bekle.
        son = time.monotonic() + _MIC_PULL_WAIT_SEC
        while True:
            with self._mic_lock:
                if len(self._mic_buffer) >= FRAME_SIZE:
                    out = self._mic_buffer[:FRAME_SIZE]
                    del self._mic_buffer[:FRAME_SIZE]
                    break
            if time.monotonic() >= son:
                with self._mic_lock:
                    out = self._mic_buffer[:FRAME_SIZE]
                    del self._mic_buffer[:len(out)]
                if len(out) < FRAME_SIZE:
                    # Sifir dolgusu ani 0'a atlayip geri donerek klik uretir.
                    # Son ornegi tutmak (sample-and-hold) yumusak kalir;
                    # high-pass filtre olusan DC'yi zaten temizler.
                    out = list(out) + ([out[-1]] if out else [0]) * (
                        FRAME_SIZE - len(out))
                break
            time.sleep(0.0005)
        if self.auto_mic and out:
            peak = max(1.0, max(abs(v) for v in out))
            f = getattr(self, "_auto_floor", None)
            if f is None:
                f = float(peak)
            elif peak < f:
                f = f * 0.994 + peak * 0.006
            else:
                f = f * 0.9999 + peak * 0.0001
            self._auto_floor = f
            if f > 900.0:
                esik = min(f * 1.8, 6000.0)
            else:
                esik = 900.0
            loud = peak > esik
            if loud != self._auto_speaking:
                with self._talking_lock:
                    self._auto_speaking = loud
                self._recalc_talking()
        if out:
            p = max(abs(v) for v in out) / 4000.0
            self.mic_peak_level = min(1.0, max(p, self.mic_peak_level * 0.8))
        if self.mic_active or self.auto_mic:
            return [int(v) for v in out]
        return []

    def _booth_write(self, int_list):
        if self.booth_mute or not self._booth_opened:
            return
        # Hoparlör kullanılırken PTT açıkken lokal sesi kes: mikrofon
        # hoparlörden gelen müziği alıp yankı yapmasın. Kulaklıkta bu
        # gerekmez, konuşurken de müzik duyulmaya devam eder.
        bilgi = getattr(self, "_cihaz_bilgisi", None) or {}
        if bilgi.get("hoparlor") and not bilgi.get("kulaklik"):
            if self.is_talking:
                return
        try:
            data = _to_s16_bytes(int_list)
            try:
                self._booth_q.put_nowait(data)
            except queue.Full:
                try:
                    self._booth_q.get_nowait()
                except queue.Empty:
                    pass
                self._booth_q.put_nowait(data)
        except Exception:
            pass
