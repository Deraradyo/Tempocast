
import base64
import re
import socket
import threading
import time
from collections import deque
from urllib.parse import quote

CONTENT_TYPE_MP3 = "audio/mpeg"
CONTENT_TYPE_OGG = "application/ogg"
CONTENT_TYPE_AAC = "audio/aac"

# Canli yayin icin kisa zamanlar: eskiden 10 sn sessiz header + 5 sn
# prebuffer = 15 sn gecikme vardi. Mikrofon anlik iletilmeli.
HEADER_TIMEOUT = 1.0
WRITE_TIMEOUT = 3.0
_PREBUFFER_SN = 0.2
_HEADER_OK_SN = 0.35

# Shoutcast v1 admin.cgi, "song" degerini Latin-1/cp1252 olarak yorumlar.
# UTF-8 baytlari (%C3%BC) gonderildiginde istasyon "SÃ¼perstar" gosterir.
# Ayrica bazi kaynaklar (yt-dlp baskisi, Windows dosya adi) zaten bozuk
# "SÃ¼perstar" metnini verir; onu da geri ceviriyoruz.
_META_MOJIBAKE_ISARETLERI = (
    "Ã", "Â", "â€", "Å", "Ä°", "ÄŸ", "Ä±", "ÅŸ", "Ð", "Ñ",
)
_TR_LATIN_KARSILOGI = {
    "İ": "I", "ı": "i", "Ğ": "G", "ğ": "g", "Ş": "S", "ş": "s",
}


def duzelt_meta_metin(deger):
    """UTF-8 baytlarinin Latin-1 olarak okunmasindan olusan bozulmayi duzeltir.

    ``SÃ¼perstar`` -> ``Süperstar``. Zaten duzgun olan metin degismez;
    Latin-1'e cevrilemeyen bozuk diziler oldugu gibi birakilir.
    """
    s = str(deger or "").strip()
    if not s or not any(k in s for k in _META_MOJIBAKE_ISARETLERI):
        return s
    for kaynak in ("latin-1", "cp1252"):
        try:
            aday = s.encode(kaynak).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if aday != s and "\ufffd" not in aday:
            return aday
    return s


def _icy_latin1(deger):
    s = duzelt_meta_metin(deger)
    s = "".join(_TR_LATIN_KARSILOGI.get(ch, ch) for ch in s)
    return s.encode("latin-1", "replace").decode("latin-1")


def _song_sorgu_degeri(song, server_type):
    """admin.cgi icin 'song' parametresini sunucunun bekledigi kodlamaya cevirir."""
    s = duzelt_meta_metin(song)
    if (server_type or "").strip().lower() != "shoutcast":
        # Icecast ve Shoutcast v2 metadata UTF-8 bekler.
        return quote(s, safe="")
    # Shoutcast v1 (DNAS 1.9.x) 'song' degerini Latin-1/cp1252 okur.
    # cp1252'de olmayan Turkce harfleri en yakin Latin harfine cevir.
    s = "".join(_TR_LATIN_KARSILOGI.get(ch, ch) for ch in s)
    return quote(s, safe="", encoding="cp1252", errors="replace")


def fetch_station_name(host, port, server_type="shoutcast"):
    if not host:
        return ""
    try:
        port = int(port)
    except Exception:
        port = 0
    attempts = []
    if server_type == "shoutcast":
        attempts = [port, port + 1]
    else:
        attempts = [port]
    for p in sorted(set(attempts), reverse=True):
        try:
            sock = socket.create_connection((host, p), HEADER_TIMEOUT)
            sock.settimeout(WRITE_TIMEOUT)
            try:
                sock.sendall(b"GET / HTTP/1.0\r\n\r\n")
                data = b""
                end = time.time() + 4
                while time.time() < end and len(data) < 8192:
                    try:
                        chunk = sock.recv(2048)
                    except socket.timeout:
                        break
                    if not chunk:
                        break
                    data += chunk
                    if b"\r\n\r\n" in data:
                        break
                head, _, _ = data.partition(b"\r\n\r\n")
                txt = head.decode("latin-1", "ignore")
                m = re.search(r"icy-name:\s*([^\r\n]+)", txt, re.I)
                if not m:
                    m = re.search(r"ServerName:\s*([^\r\n]+)", txt, re.I)
                if m:
                    name = duzelt_meta_metin(m.group(1).strip())
                    if name:
                        return name
            finally:
                try:
                    sock.close()
                except Exception:
                    pass
        except Exception:
            continue
    return ""


def fetch_listener_count(host, port, password, server_type="icecast",
                         mount="/live", timeout=5.0):
    if not host or not password:
        return None
    try:
        port = int(port)
    except Exception:
        port = 0
    if port <= 0:
        return None
    import urllib.request
    st = (server_type or "icecast").lower()
    gec = quote(password, safe="")
    url = None
    if st.startswith("shoutcast"):
        url = (f"http://{host}:{port}/admin.cgi?sid=1&mode=viewxml"
               f"&pass={gec}")
    else:
        mnt = quote(str(mount or "/live"), safe="")
        url = (f"http://{host}:{port}/admin/stats?pass={gec}"
               f"&sid=1&mount={mnt}")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Tempocast/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read().decode("utf-8", "ignore")
    except Exception:
        return None
    kaliplar = [
        re.compile(r"<CURRENTLISTENERS>\s*(\d+)", re.I),
        re.compile(r"<currentlisteners>\s*(\d+)", re.I),
        re.compile(r"<Listeners>\s*(\d+)</Listeners>", re.I),
        re.compile(r'"Listeners"\s*:\s*(\d+)', re.I),
        re.compile(r'"listeners"\s*:\s*(\d+)', re.I),
        re.compile(r"CURRENTLISTENERS[^>]*>\s*(\d+)", re.I),
    ]
    for k in kaliplar:
        m = k.search(data)
        if m:
            try:
                return int(m.group(1))
            except Exception:
                return None
    sayi = re.search(r"<(\d+)>", data)
    if sayi:
        try:
            return int(sayi.group(1))
        except Exception:
            return None
    return None


class BroadcastConnection:

    DEFAULT_PORT = 8000

    def __init__(self, host="", port=DEFAULT_PORT, password="", mount="/live",
                 name="", genre="", description="", bitrate=128, server_type="icecast"):
        self.host = host
        self.port = int(port or self.DEFAULT_PORT)
        self.password = password
        self.mount = mount if mount.startswith("/") else f"/{mount}"
        self.name = name
        self.genre = genre
        self.description = description
        self.bitrate = int(bitrate or 128)
        self.server_type = (server_type or "icecast").lower()
        self.source_port = self.port
        if self.server_type == "shoutcast":
            self.source_port = self.port + 1

        self._sock = None
        self._alive = False
        self._send_enabled = False
        self._queue = deque()
        self._thread = None
        self._stop_flag = False
        self._lock = threading.Lock()
        self._last_activity = 0.0
        self._reconnect_enabled = False
        self._reconnect_delay = 5.0
        self._kick_detected = False

        self.on_status = lambda text: None
        self.on_state_change = lambda connected: None
        self.on_kick = lambda: None

    def configure(self, host, port, password, mount, name="", genre="",
                  description="", bitrate=128, server_type="icecast"):
        self.host = host
        self.port = int(port or self.DEFAULT_PORT)
        self.password = password
        self.mount = mount if mount.startswith("/") else f"/{mount}"
        self.name = name
        self.genre = genre
        self.description = description
        self.bitrate = int(bitrate or 128)
        self.server_type = (server_type or "icecast").lower()
        self.source_port = self.port
        if self.server_type == "shoutcast":
            self.source_port = self.port + 1

    def start(self, reconnect=False, delay=5.0):
        # Onceki yayin thread'i kapaniyor olabilir. Hemen yeniden baslatma
        # isteginde eski thread'in bitmesini bekle; aksi halde yeni baglanti
        # acilmadan "radyo zaten acik" durumuna dusulebiliyor.
        eski = self._thread
        if (eski is not None and eski.is_alive()
                and eski is not threading.current_thread()):
            self._stop_flag = True
            eski.join(timeout=2.0)
        self._reconnect_enabled = reconnect
        self._reconnect_delay = delay
        self._stop_flag = False
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(
                target=self._run, daemon=True, name="BroadcastThread")
            self._thread.start()

    def stop(self):
        self._stop_flag = True
        self._reconnect_enabled = False
        # Baglanti durumunu aninda kapat. Thread'in finally blogunu beklemeden
        # durum guncellenmezse panel/komutlar radyoyu hala acik saniyor.
        self._alive = False
        self._send_enabled = False
        try:
            with self._lock:
                self._queue.clear()
        except Exception:
            pass
        try:
            if self._sock:
                self._sock.close()
        except Exception:
            pass
        self._notify_state(False)

    @property
    def is_connected(self):
        return self._alive and self._send_enabled

    def send(self, chunks):
        if not self.is_connected:
            return
        with self._lock:
            self._queue.append(chunks)
            # Eskiden 1024 parca (~47 sn) birikiyordu; canli ses icin kisa
            # tutulur, geciken parcalar atilir.
            if len(self._queue) > 96:
                self._queue.popleft()

    def send_bytes(self, data):
        self.send(data)

    def _metadata_url(self, song):
        """SHOUTcast / Icecast 'suan calan' guncelleme icin admin istek URL'i.

        Yayin akisini degistirmez; sadece ayrı bir HTTP istegi ile
        istasyon dizinindeki basligi gunceller. Dondurulen URL'de
        yayin sifresi bulunabilir (Shoutcast gerektirir), bu URL asla
        loglanmaz/konsola yazilmaz."""
        if not self.host or not self.password:
            return None
        try:
            port = int(self.port or 0)
        except Exception:
            return None
        if port <= 0:
            return None
        st = (self.server_type or "icecast").lower()
        song_q = _song_sorgu_degeri(song, st)
        if st in ("shoutcast", "shoutcast2"):
            pass_q = quote(str(self.password), safe="")
            return (
                f"http://{self.host}:{port}/admin.cgi"
                f"?sid=1&mode=updinfo&pass={pass_q}&song={song_q}"
            )
        mnt = quote(str(self.mount or "/live"), safe="")
        return (
            f"http://{self.host}:{port}/admin/metadata?"
            f"mount={mnt}&mode=updinfo&song={song_q}"
        )

    def send_metadata(self, song, on_result=None):
        """Calan sarki basligini SHOUTcast/Icecast metadata olarak gonderir.

        Yayini kesmez: ayri bir HTTP baglantisi ile gonderilir ve ses akisi
        surup devam eder. Sifre asla log dosyasina veya konsola yazilmaz."""
        if not self.is_connected:
            if on_result is not None:
                on_result(False)
            return
        url = self._metadata_url(song)
        if not url:
            if on_result is not None:
                on_result(False)
            return
        t = threading.Thread(target=self._send_metadata_now,
                             args=(url, on_result), daemon=True,
                             name="ShoutcastMetaThread")
        t.start()

    def _send_metadata_now(self, url, on_result=None):
        import urllib.error
        import urllib.request
        ok = False
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Tempocast/1.0"})
            st = (self.server_type or "icecast").lower()
            if not st.startswith("shoutcast"):
                auth = base64.b64encode(
                    f"admin:{self.password}".encode()).decode()
                req.add_header("Authorization", f"Basic {auth}")
            for _ in range(2):
                try:
                    with urllib.request.urlopen(req, timeout=5.0) as r:
                        kod = getattr(r, "status", 200)
                        r.read()
                    if 200 <= kod < 300:
                        ok = True
                        break
                except urllib.error.HTTPError as e:
                    if e.code in (400, 401, 403, 404):
                        break
                    raise
            if ok:
                self._notify_status("Yayin metadata guncellendi.")
            else:
                self._notify_status("Yayin metadata gonderilemedi: HTTP hatasi")
        except Exception as e:
            self._notify_status(
                f"Yayin metadata gonderilemedi: {type(e).__name__}")
        finally:
            if on_result is not None:
                try:
                    on_result(ok)
                except Exception:
                    pass

    def _notify_status(self, text):
        try:
            self.on_status(text)
        except Exception:
            pass

    def _notify_state(self, connected):
        try:
            self.on_state_change(connected)
        except Exception:
            pass

    def _notify_kick(self):
        try:
            self.on_kick()
        except Exception:
            pass

    def _run(self):
        try:
            from core.oncelik import ses_thread_oncelik
            ses_thread_oncelik(True)
        except Exception:
            pass
        attempts = 0
        while not self._stop_flag:
            try:
                self._connect()
                self._alive = True
                self._send_enabled = True
                self._kick_detected = False
                self._last_activity = time.time()
                attempts = 0
                self._notify_state(True)
                self._notify_status(
                    f"Yayin baglandi: {self.host}:{self.source_port}")
                self._stream_loop()
            except ConnectionRefusedError:
                self._alive = False
                self._send_enabled = False
                self._notify_state(False)
                self._notify_status(
                    f"Baglanti reddedildi ({self.host}:{self.source_port}) - sunucu acik mi?")
            except OSError as e:
                self._alive = False
                self._send_enabled = False
                self._notify_state(False)
                self._notify_status(f"Baglanti hatasi: {e}")
            except Exception as e:
                self._alive = False
                self._send_enabled = False
                self._notify_state(False)
                self._notify_status(f"Yayin hatasi: {type(e).__name__}: {e}")
            finally:
                self._alive = False
                self._send_enabled = False
                self._close_socket()

            if self._kick_detected:
                self._notify_kick()
                self._notify_status(
                    "Yayin sunucu tarafindan kesildi (kick) - yeniden baglaniliyor...")

            if self._stop_flag:
                break

            if self._reconnect_enabled:
                attempts += 1
                self.on_status(
                    f"Yeniden baglaniyor... ({attempts}) {self._reconnect_delay}s sonra")
                self._sleep(self._reconnect_delay)
            else:
                break

    def _connect(self):
        if not self.host or not self.password:
            raise ValueError("Host ve sifre gerekli")

        self._close_socket()
        sock = socket.create_connection((self.host, self.source_port), HEADER_TIMEOUT)
        sock.settimeout(WRITE_TIMEOUT)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 64 * 1024)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        self._sock = sock

        auth = base64.b64encode(f"source:{self.password}".encode()).decode()

        if self.server_type in ("shoutcast", "shoutcast2"):
            name = _icy_latin1(self.name)
            genre = _icy_latin1(self.genre)
            url = _icy_latin1(self.description)
            first = f"SOURCE {self.password}" if \
                self.server_type == "shoutcast2" else self.password
            lines = [
                first,
                f"icy-name:{name}",
                f"icy-genre:{genre}",
                f"icy-url:{url}",
                "icy-irc:",
                "icy-icq:0",
                "icy-aim:0",
                "icy-pub:1",
                f"icy-br:{self.bitrate}",
                "Content-type:audio/mpeg",
                "",
                "",
            ]
            request = "\r\n".join(lines)
            sock.sendall(request.encode("latin-1", "replace"))
        else:
            mount = self.mount or "/live"
            path = mount if mount.startswith("/") else f"/{mount}"
            try:
                port_for_header = self.port if self.port not in (80, 443) else "80"
            except Exception:
                port_for_header = self.port

            headers = [
                f"PUT {path} HTTP/1.0",
                f"Host: {self.host}:{port_for_header}",
                "User-Agent: IRC MASTER V 21 PRO DJ",
                f"Authorization: Basic {auth}",
                f"Content-Type: {CONTENT_TYPE_MP3}",
                f"ice-name: {_icy_latin1(self.name)}",
                f"ice-public: 0",
            ]
            if self.genre:
                headers.append(f"ice-genre: {_icy_latin1(self.genre)}")
            if self.description:
                headers.append(
                    f"ice-description: {_icy_latin1(self.description)}")
            headers.append("")
            headers.append("")
            request = "\r\n".join(headers)
            sock.sendall(request.encode("latin-1", "replace"))

        response_line = self._read_line(sock)
        if response_line:
            s = response_line.strip().lower()
            refused = (
                "401", "403", "400", "404", "500", "503",
                "error", "denied", "not allowed", "invalid",
                "in use", "occupied", "already", "forbidden",
                "unauthorized", "another source", "dolu",
            )
            if any(tok in s for tok in refused):
                if "in use" in s or "occupied" in s or "already" in s:
                    hint = " (yayin su an dolu: baska bir yayinci tarafindan "
                    hint += "acilmis; !kickradyo ile bosaltilmasi gerekir)"
                elif "invalid" in s or "401" in s or "403" in s:
                    hint = " (yayin sifresi hatali olabilir)"
                else:
                    hint = ""
                raise OSError(
                    f"Sunucu baglantiyi reddetti{hint}: "
                    f"{response_line.strip()[:120]}")

    def _stream_loop(self):
        try:
            kbps = float(self.bitrate or 128)
            hedef = max(4096, int(kbps * 1000 / 8 * _PREBUFFER_SN))
            bitis = time.time() + _PREBUFFER_SN + 0.5
            while not self._stop_flag and time.time() < bitis:
                with self._lock:
                    boy = sum(len(c) for c in self._queue)
                if boy >= hedef:
                    break
                time.sleep(0.1)
        except Exception:
            pass
        retries = 0
        while not self._stop_flag:
            giveup = False
            try:
                with self._lock:
                    if self._queue:
                        data = self._queue.popleft()
                    else:
                        data = None
                if data:
                    self._last_activity = time.time()
                    sent = False
                    try:
                        self._sock.sendall(bytes(data))
                        sent = True
                    except (socket.timeout, TimeoutError):
                        pass
                    if sent:
                        retries = 0
                    else:
                        retries += 1
                        if retries >= 2:
                            self._kick_detected = False
                            giveup = True
                            raise OSError(
                                "yazma zaman asimi: sunucuya veri gonderilemiyor")
                        time.sleep(0.2)
                else:
                    time.sleep(0.02)
            except OSError:
                if not giveup:
                    self._kick_detected = True
                raise

    def _read_line(self, sock):
        # SHOUTcast source baglantisinda sunucu cogunlukla yanit GONDERMEZ;
        # eski kod HEADER_TIMEOUT (10 sn) boyunca bekliyordu. Kisa bir sure
        # sadece "reddedildi" yanitini yakalamak icin kullanilir.
        buf = b""
        try:
            sock.settimeout(_HEADER_OK_SN)
            while b"\n" not in buf:
                chunk = sock.recv(2048)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > 4096:
                    break
        except socket.timeout:
            return b"HTTP/1.0 200 OK\r\n"
        finally:
            try:
                sock.settimeout(WRITE_TIMEOUT)
            except Exception:
                pass
        return buf.decode("latin-1", "ignore")

    def _close_socket(self):
        try:
            if self._sock:
                self._sock.close()
        except Exception:
            pass
        self._sock = None

    def _sleep(self, sec):
        end = time.time() + sec
        while time.time() < end and not self._stop_flag:
            time.sleep(0.1)
