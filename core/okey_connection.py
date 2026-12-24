
import asyncio
import json
import re
import ssl
import threading
import time

try:
    import websockets
except Exception:
    websockets = None

from core.irc_connection import (
    ConnectionState, _kanal_key, _kanal_mi,
)

LOBI = "#Lobi"
PROTO = "Mtr697"
VARSAYILAN_SUNUCU = "hayatokey.mtroyun.com"
VARSAYILAN_PORT = 10941

_MAKS_UZUNLUK = 200
_GONDERIM_ARALIGI = 0.9
_PING_ARALIGI = 10.0
_SESSIZLIK_SINIRI = 75.0

_IRC_KODU = re.compile(
    r"\x03(?:\d{1,2}(?:,\d{1,2})?)?|\x0f|\x02|\x16|\x1d|\x1f|\x07")
_KONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _ssl_baglami():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def url_olustur(sunucu, port=VARSAYILAN_PORT):
    s = str(sunucu or "").strip()
    if not s:
        s = VARSAYILAN_SUNUCU
    scheme = "wss"
    if s.startswith("https://"):
        s = s[len("https://"):]
    elif s.startswith("http://"):
        s = s[len("http://"):]
        scheme = "ws"
    elif s.startswith("wss://"):
        s = s[len("wss://"):]
    elif s.startswith("ws://"):
        s = s[len("ws://"):]
        scheme = "ws"
    s = s.split("/", 1)[0].strip()
    try:
        p = int(port or VARSAYILAN_PORT)
    except Exception:
        p = VARSAYILAN_PORT
    if re.search(r":\d+$", s):
        return "%s://%s/" % (scheme, s)
    return "%s://%s:%d/" % (scheme, s, p)


def metin_temizle(text):
    t = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    t = _IRC_KODU.sub("", t)
    t = t.replace("\u200b", "").replace("\ufeff", "")
    t = _KONTROL.sub("", t)
    return t.strip()


def _parcala(text, limit):
    limit = max(20, int(limit or _MAKS_UZUNLUK))
    text = str(text or "").strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]
    out = []
    while len(text) > limit:
        kes = text.rfind(" ", 0, limit + 1)
        if kes < limit // 2:
            kes = limit
        parca = text[:kes].rstrip()
        if parca:
            out.append(parca)
        text = text[kes:].lstrip()
    if text:
        out.append(text)
    return out


def _hata_metni(exc):
    ad = type(exc).__name__
    msg = str(exc or "").strip()
    return ("%s: %s" % (ad, msg)) if msg else ad


class _ServerAdapter:

    def __init__(self, conn):
        self._conn = conn

    def is_connected(self):
        return self._conn.is_connected

    def privmsg(self, target, message):
        return self._conn.send_message(message, target)

    def notice(self, target, message):
        return self._conn.send_private_message(target, message)

    def send_raw(self, raw_line):
        return False


class OkeyConnection:

    platform = "okey"

    def __init__(self):
        self.client = None
        self.server_obj = _ServerAdapter(self)
        self.server = VARSAYILAN_SUNUCU
        self.port = VARSAYILAN_PORT
        self.nickname = "Tom"
        self.channel = LOBI
        self.password = ""
        self.hash = ""
        self.url = url_olustur(self.server, self.port)
        self.state = ConnectionState.DISCONNECTED
        self.connection_count = 0
        self.is_oper = False
        self.maxlen = _MAKS_UZUNLUK
        self.settings = {}
        self.last_send_error = None

        self.auto_reconnect_enabled = True
        self.nick_auto_retry = False
        self._max_reconnect = 20
        self._reconnect_delay = 5
        self._auto_reconnect = True
        self._reconnect_attempts = 0
        self._user_disconnected = False
        self._running = False
        self._fatal = False

        self._loop = None
        self._aqueue = None
        self._ws = None
        self._thread = None
        self._son_rx = 0.0
        self._oturum_no = 0

        self.on_connected_callback = None
        self.on_disconnected_callback = None
        self.on_message_callback = None
        self.on_status_callback = None
        self.on_user_join_callback = None
        self.on_user_part_callback = None
        self.on_error_callback = None
        self.on_banned_callback = None
        self.on_channel_list_callback = None
        self.on_names_callback = None
        self.on_quit_callback = None
        self.on_reconnecting_callback = None
        self.on_reconnect_failed_callback = None
        self.on_who_info_callback = None
        self.on_whois_info_callback = None
        self.on_notice_callback = None
        self.on_privmsg_callback = None
        self.on_webrtc_signal_callback = None
        self.on_same_ip_callback = None
        self.on_nick_change_callback = None
        self.on_auth_failed_callback = None

    def set_callbacks(self, **kwargs):
        for key, val in kwargs.items():
            setattr(self, "on_%s_callback" % key, val)

    @property
    def is_connected(self):
        return self.state == ConnectionState.CONNECTED

    def allowed_channels(self):
        k = _kanal_key(self.channel or LOBI)
        return [k] if k else ["lobi"]

    def is_allowed_channel(self, ad):
        k = _kanal_key(ad)
        return bool(k) and k in self.allowed_channels()

    def connect(self, server, port, nickname, channel, password="", hash=""):
        self.disconnect(sessiz=True)
        eski = self._thread
        if eski is not None and eski.is_alive():
            try:
                eski.join(2.5)
            except Exception:
                pass

        self.server = str(server or VARSAYILAN_SUNUCU).strip() or VARSAYILAN_SUNUCU
        try:
            self.port = int(port or VARSAYILAN_PORT)
        except Exception:
            self.port = VARSAYILAN_PORT
        self.nickname = str(nickname or "Tom").strip() or "Tom"
        self.channel = LOBI
        self.password = password or ""
        self.hash = str(hash or "").strip()
        if not self.hash:
            aday = str(self.password or "").strip()
            if re.fullmatch(r"[0-9a-fA-F]{32}", aday):
                self.hash = aday
        self.url = url_olustur(self.server, self.port)

        self.state = ConnectionState.CONNECTING
        self._user_disconnected = False
        self._running = True
        self._fatal = False
        self._reconnect_attempts = 0
        self._auto_reconnect = bool(self.auto_reconnect_enabled)
        self._notify("status", "Baglaniyor...", ConnectionState.CONNECTING)

        if websockets is None:
            self._running = False
            self.state = ConnectionState.DISCONNECTED
            self._notify("error", "websockets modulu kurulu degil "
                                  "(pip install websockets)")
            self._notify("status", "websockets eksik", ConnectionState.DISCONNECTED)
            return
        if not self.hash:
            self._running = False
            self.state = ConnectionState.DISCONNECTED
            self._notify("error", "Okey hash bulunamadi. "
                                  "Ayarlar > HASH AL ile giris yapin.")
            self._notify("auth_failed")
            self._notify("status", "Hash gerekli", ConnectionState.DISCONNECTED)
            return

        self._oturum_no += 1
        self._thread = threading.Thread(
            target=self._thread_main, args=(self._oturum_no,),
            daemon=True, name="OkeyWS")
        self._thread.start()

    def disconnect(self, sessiz=False):
        self._oturum_no += 1
        self._user_disconnected = True
        self._running = False
        self._auto_reconnect = False
        loop = self._loop
        ws = self._ws
        if loop is not None and loop.is_running() and ws is not None:
            try:
                asyncio.run_coroutine_threadsafe(self._kapat(ws), loop)
            except Exception:
                pass
        onceki = self.state
        self.state = ConnectionState.DISCONNECTED
        if not sessiz and onceki != ConnectionState.DISCONNECTED:
            self._notify("disconnected")
            self._notify("status", "Baglanti Kesildi",
                         ConnectionState.DISCONNECTED)

    async def _kapat(self, ws):
        if ws is not None:
            try:
                await ws.close()
            except Exception:
                pass

    def _thread_main(self, no=0):
        loop = asyncio.new_event_loop()
        if no == self._oturum_no:
            self._loop = loop
        try:
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self._runner(no))
        except Exception as e:
            if no == self._oturum_no:
                self._notify("error", "Okey baglanti hatasi: "
                                      + _hata_metni(e))
        finally:
            try:
                asyncio.set_event_loop(None)
            except Exception:
                pass
            if self._loop is loop:
                self._loop = None
            try:
                loop.close()
            except Exception:
                pass
            if no == self._oturum_no and self.state != ConnectionState.DISCONNECTED:
                self.state = ConnectionState.DISCONNECTED
                self._notify("disconnected")
                self._notify("status", "Baglanti Koptu",
                             ConnectionState.DISCONNECTED)

    async def _runner(self, no=0):
        deneme = 0
        while (self._running and not self._user_disconnected
               and no == self._oturum_no):
            try:
                await self._oturum(no)
            except asyncio.CancelledError:
                break
            except Exception as e:
                if (self._running and not self._user_disconnected
                        and no == self._oturum_no):
                    self._notify("error", "Okey baglanti hatasi: "
                                          + _hata_metni(e))
            if (not self._running or self._user_disconnected
                    or self._fatal or no != self._oturum_no):
                break
            if not self._auto_reconnect:
                break
            deneme += 1
            if deneme > self._max_reconnect:
                self._notify("reconnect_failed", deneme)
                self._notify("status", "Yeniden Baglanti Basarisiz",
                             ConnectionState.DISCONNECTED)
                break
            gecikme = min(60, self._reconnect_delay * deneme)
            self.state = ConnectionState.RECONNECTING
            self._notify("reconnecting", deneme, gecikme)
            self._notify(
                "status",
                "Yeniden Baglaniyor... (%d/%d)" % (deneme, self._max_reconnect),
                ConnectionState.RECONNECTING)
            await asyncio.sleep(gecikme)

    async def _oturum(self, no=0):
        ctx = _ssl_baglami()
        async with websockets.connect(
                self.url, ssl=ctx, ping_interval=None, open_timeout=15,
                close_timeout=5, max_size=2 ** 23) as ws:
            if no != self._oturum_no:
                return
            self._ws = ws
            self._aqueue = asyncio.Queue()
            self._son_rx = time.time()
            await self._giris_gonder(ws)
            gonderici = asyncio.create_task(self._gonderici(ws))
            pingleyici = asyncio.create_task(self._pingleyici(ws))
            try:
                while (self._running and not self._user_disconnected
                       and no == self._oturum_no):
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    except asyncio.TimeoutError:
                        if (self.state == ConnectionState.CONNECTED
                                and time.time() - self._son_rx
                                > _SESSIZLIK_SINIRI):
                            raise ConnectionError("Sunucu yanit vermiyor")
                        continue
                    self._son_rx = time.time()
                    self._isle(raw)
            finally:
                for gorev in (gonderici, pingleyici):
                    gorev.cancel()
                if self._ws is ws:
                    self._ws = None
                    self._aqueue = None
                if (no == self._oturum_no
                        and self.state == ConnectionState.CONNECTED):
                    self.state = ConnectionState.DISCONNECTED
                    self._notify("disconnected")
                    self._notify("status", "Baglanti Koptu",
                                 ConnectionState.DISCONNECTED)

    async def _giris_gonder(self, ws):
        veri = [
            {"prm": "USER"}, {"prm": "GIRIS"},
            {"prm": self.nickname}, {"prm": self.hash},
            {"prm": "0"}, {"prm": "0"}, {"prm": "0"},
            {"prm": "1920"}, {"prm": "1080"},
            {"prm": "1920"}, {"prm": "1080"},
            {"prm": "0"}, {"prm": "0"},
        ]
        await ws.send(json.dumps({"proto": PROTO, "veri": veri},
                                 ensure_ascii=False))

    async def _pingleyici(self, ws):
        while True:
            await asyncio.sleep(_PING_ARALIGI)
            try:
                await ws.send(json.dumps(
                    {"proto": PROTO, "veri": [
                        {"prm": "USER"}, {"prm": "OTOPING"},
                        {"prm": str(int(time.time() * 1000))}]}))
            except Exception:
                break

    async def _gonderici(self, ws):
        while True:
            payload = await self._aqueue.get()
            try:
                await ws.send(payload)
            except Exception:
                break
            await asyncio.sleep(_GONDERIM_ARALIGI)

    def _isle(self, raw):
        try:
            data = json.loads(raw)
        except Exception:
            return
        if not isinstance(data, dict):
            return
        parcalar = data.get("veri")
        if not isinstance(parcalar, list):
            return
        for item in parcalar:
            if not isinstance(item, dict):
                continue
            kmt = str(item.get("kmt") or "").strip()
            alt = str(item.get("altkmt") or "").strip()
            param = item.get("param") or []
            if not isinstance(param, list):
                param = [param]
            if kmt and kmt != "USER":
                if kmt in ("HATA", "ERROR"):
                    self._hatayi_bildir(param)
                continue
            self._user_isle(alt, param)

    def _hatayi_bildir(self, param):
        p = param[0] if param and isinstance(param[0], dict) else {}
        msg = p.get("msj") or p.get("sebep") or p.get("s") or "Bilinmeyen hata"
        self._notify("error", "Okey sunucu: " + str(msg))

    def _user_isle(self, alt, param):
        alt = (alt or "").upper()
        if alt == "BAGKABUL":
            p = param[0] if param and isinstance(param[0], dict) else {}
            self.settings = p or {}
            try:
                self.maxlen = int(str(p.get("maxlen", _MAKS_UZUNLUK)))
            except Exception:
                self.maxlen = _MAKS_UZUNLUK
            if self.maxlen < 20:
                self.maxlen = _MAKS_UZUNLUK
            self.state = ConnectionState.CONNECTED
            self.connection_count += 1
            self._reconnect_attempts = 0
            self._notify("connected")
            self._notify("status", "Baglandi", ConnectionState.CONNECTED)
            return

        if alt in ("GIRIS1", "GIRIS1A"):
            isimler = []
            for p in param:
                if isinstance(p, dict):
                    ad = str(p.get("kull") or "").strip()
                    if ad:
                        isimler.append(ad)
            self._notify("names", self.channel, isimler)
            return

        if alt == "GIRIS":
            for p in param:
                if not isinstance(p, dict):
                    continue
                ad = str(p.get("kull") or "").strip()
                if ad:
                    self._notify("user_join", self.channel, ad, "", "")
            return

        if alt in ("CIKIS", "CIKIS1"):
            for p in param:
                if not isinstance(p, dict):
                    continue
                ad = str(p.get("kull") or "").strip()
                if ad:
                    self._notify("user_part", self.channel, ad, "", "")
                    self._notify("quit", ad, "", "")
            return

        if alt == "LMESAJ":
            for p in param:
                if not isinstance(p, dict):
                    continue
                kull = str(p.get("kull") or "").strip()
                msj = str(p.get("msj") or "")
                if kull and msj:
                    self._notify("message", self.channel, kull, msj)
            return

        if alt == "OMESAJ":
            for p in param:
                if not isinstance(p, dict):
                    continue
                gonderen = str(p.get("kull") or "").strip()
                msj = str(p.get("msj") or "")
                if gonderen and msj:
                    self._notify("privmsg", gonderen, msj)
            return

        if alt == "SIFREYANLIS":
            self._fatal = True
            self._running = False
            self.state = ConnectionState.DISCONNECTED
            self._notify("auth_failed")
            self._notify(
                "error",
                "Okey girisi reddedildi (SIFREYANLIS). Hash gecersiz veya "
                "suresi dolmus. Ayarlar > HASH AL ile yeni hash alin.")
            self._notify("status", "Sifre/Hash gecersiz",
                         ConnectionState.DISCONNECTED)
            self._notify("disconnected")
            return

        if alt == "KILL":
            p = param[0] if param and isinstance(param[0], dict) else {}
            msj = str(p.get("msj") or "Oturum sonlandirildi.")
            self._fatal = True
            self._running = False
            self.state = ConnectionState.DISCONNECTED
            self._notify("error", "Okey oturumu kapatildi: " + msj)
            self._notify("status", "Oturum kapandi",
                         ConnectionState.DISCONNECTED)
            self._notify("disconnected")
            return

        if alt in ("HATA", "HATAOZEL", "MESAJILETILEMEDIOZEL"):
            self._hatayi_bildir(param)
            return


    def _gonder(self, veri):
        if self.state != ConnectionState.CONNECTED:
            return False
        loop = self._loop
        q = self._aqueue
        if loop is None or q is None or not loop.is_running():
            return False
        try:
            payload = json.dumps({"proto": PROTO, "veri": veri},
                                 ensure_ascii=False)
            loop.call_soon_threadsafe(q.put_nowait, payload)
            return True
        except Exception as e:
            self.last_send_error = _hata_metni(e)
            return False

    def send_message(self, message, target=None):
        hedef = str(target or self.channel or "").strip()
        if not hedef:
            return False
        if _kanal_mi(hedef) and not self.is_allowed_channel(hedef):
            self.last_send_error = "kanal disi gonderim engellendi: %s" % hedef
            return False
        if self.state != ConnectionState.CONNECTED:
            return False
        metin = metin_temizle(message)
        if not metin:
            return False
        gonderildi = False
        for parca in _parcala(metin, self.maxlen):
            gonderildi = self._gonder([
                {"prm": "USER"}, {"prm": "LMESAJ"}, {"prm": parca}]) or gonderildi
        return gonderildi

    def send_private_message(self, nick, message):
        nick = str(nick or "").strip()
        if not nick or nick.startswith("#"):
            return False
        if self.state != ConnectionState.CONNECTED:
            return False
        metin = metin_temizle(message)
        if not metin:
            return False
        gonderildi = False
        for parca in _parcala(metin, self.maxlen):
            gonderildi = self._gonder([
                {"prm": "USER"}, {"prm": "OMESAJ"}, {"prm": nick},
                {"prm": parca}]) or gonderildi
        return gonderildi

    def send_notice(self, nick, message):
        return self.send_private_message(nick, message)

    def send_raw(self, raw_line):
        self.last_send_error = "Okey baglantisinda ham IRC komutu desteklenmez"
        return False

    def join_channel(self, channel):
        return False

    def part_channel(self, channel=None):
        return False

    def request_channel_list(self):
        return False

    def request_names(self, channel):
        return self.state == ConnectionState.CONNECTED

    def ban_user(self, channel, hostmask):
        return False

    def unban_user(self, channel, hostmask):
        return False

    def kick_user(self, channel, nick, reason=""):
        return False

    def who_user(self, nick):
        return False

    def whois_user(self, nick):
        return False

    def set_mode(self, target, modestring):
        return False

    def set_topic(self, channel, topic):
        return False

    def oper_login(self, username, password):
        return False

    def change_nick(self, nick):
        return False

    def _notify(self, event_type, *args):
        cb = getattr(self, "on_%s_callback" % event_type, None)
        if cb:
            try:
                cb(*args)
            except Exception:
                pass
