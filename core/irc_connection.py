import irc.client
import threading
import time
from jaraco.stream import buffer as _stream_buffer


def _cap_channel(name):
    if not name:
        return name
    for pfx in ("#", "&", "+", "!"):
        if name.startswith(pfx) and len(name) > 1:
            return pfx + name[1:2].upper() + name[2:]
    if name[:1].isalpha():
        return name[0].upper() + name[1:]
    return name


_KANAL_ONEKLERI = "#&+!"


def _kanal_mi(ad):
    return bool(str(ad or "").strip()) and str(ad).strip()[0] in _KANAL_ONEKLERI


def _kanal_key(ad):
    s = str(ad or "").strip()
    if not s:
        return ""
    while s and (s[0] in _KANAL_ONEKLERI or s[0] == "@"):
        s = s[1:]
    return s.lower()


def _tek_kanal(ham):
    ilk = str(ham or "").split(",")[0].strip()
    if not ilk:
        ilk = "#Sohbet"
    return ilk if ilk[0] in _KANAL_ONEKLERI else f"#{ilk}"


def _decode_irc_line(raw):
    out = []
    iso_cnt = 0
    utf8_cnt = 0
    i, n = 0, len(raw)
    while i < n:
        b = raw[i]
        if b < 0x80:
            out.append(chr(b))
            i += 1
            continue
        if 0xC2 <= b <= 0xDF:
            ln = 2
        elif 0xE0 <= b <= 0xEF:
            ln = 3
        elif 0xF0 <= b <= 0xF4:
            ln = 4
        else:
            ln = 0
        if ln and i + ln <= n:
            try:
                out.append(raw[i:i + ln].decode("utf-8"))
                utf8_cnt += 1
                i += ln
                continue
            except UnicodeDecodeError:
                pass
        out.append(raw[i:i + 1].decode("iso-8859-9"))
        iso_cnt += 1
        i += 1
    enc = "iso-8859-9" if iso_cnt >= 3 and utf8_cnt == 0 else "utf-8"
    return enc, "".join(out)


class TurkishLineBuffer(_stream_buffer.DecodingLineBuffer):

    def lines(self):
        for line in _stream_buffer.LineBuffer.lines(self):
            enc, text = _decode_irc_line(line)
            on_decode = getattr(self, "on_decode", None)
            if on_decode:
                on_decode(enc)
            yield text


class ConnectionState:
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    BANNED = "banned"
    RECONNECTING = "reconnecting"


class IRCConnection:
    def __init__(self):
        self.client = None
        self.server_obj = None
        self.server = ""
        self.port = 6667
        self.nickname = "kullanici"
        self.channel = "#Sohbet"
        self.password = ""
        self.state = ConnectionState.DISCONNECTED
        self.connection_count = 0
        self.is_oper = False
        self._reconnect_attempts = 0
        self._max_reconnect = 5
        self._reconnect_delay = 3
        self._auto_reconnect = True
        self.auto_reconnect_enabled = True
        self.nick_auto_retry = True
        self._user_disconnected = False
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
        self._names_buffer = {}
        self._joined_channels = set()
        self._nick_host = {}
        self._host_nicks = {}
        self._running = False
        self.last_send_error = None

    def set_callbacks(self, **kwargs):
        for key, val in kwargs.items():
            setattr(self, f"on_{key}_callback", val)

    def connect(self, server, port, nickname, channel, password=""):
        self.server = server
        self.port = int(port)
        self.nickname = nickname
        fazlalar = [c.strip() for c in str(channel or "").split(",")[1:]
                    if c.strip()]
        self.channel = _tek_kanal(channel)
        self.password = password
        self.state = ConnectionState.CONNECTING
        self._user_disconnected = False
        self.is_oper = False
        self._reconnect_attempts = 0
        self._connect_nickname = nickname
        self._nick_inuse_attempt = 0
        self._auto_reconnect = self.auto_reconnect_enabled
        self._running = True
        self._joined_channels.clear()
        self._notify("status", "Baglaniyor...", ConnectionState.CONNECTING)
        if fazlalar:
            self._notify("status",
                         f"Kanal sabitligi: yalnizca {self.channel} kullanilir "
                         f"(yok sayilanlar: {', '.join(fazlalar)})")
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            self.client = irc.client.Reactor()
            self.server_obj = self.client.server()

            connect_kwargs = dict(
                server=self.server, port=self.port,
                nickname=self.nickname, ircname=self.nickname,
            )
            if self.password:
                connect_kwargs["password"] = self.password
            self.server_obj.connect(**connect_kwargs)

            tr_buf = TurkishLineBuffer()
            tr_buf.on_decode = self._update_transmit_encoding
            self.server_obj.buffer = tr_buf

            handlers = {
                "welcome": self._on_welcome,
                "pubmsg": self._on_pubmsg,
                "privmsg": self._on_privmsg,
                "notice": self._on_notice,
                "join": self._on_join,
                "part": self._on_part,
                "quit": self._on_quit,
                "nick": self._on_nick,
                "kick": self._on_kick,
                "ban": self._on_ban,
                "err_nicknameinuse": self._on_nick_in_use,
                "nicknameinuse": self._on_nick_in_use,
                "error": self._on_error,
                "disconnect": self._on_disconnect,
                "list": self._on_rpl_list,
                "listend": self._on_rpl_listend,
                "whoreply": self._on_rpl_who,
                "namreply": self._on_rpl_namreply,
                "endofnames": self._on_rpl_endofnames,
                "whoisuser": self._on_rpl_whois_user,
                "whoisserver": self._on_rpl_whois_server,
                "whoisoperator": self._on_rpl_whois_ircop,
                "whoisidle": self._on_rpl_whois_idle,
                "endofwhois": self._on_rpl_endofwhois,
                "whoischannels": self._on_rpl_whois_channels,
                "topic": self._on_topic,
                "currenttopic": self._on_rpl_topic,
                "mode": self._on_mode,
                "324": self._on_rpl_channelmodeis,
                "381": self._on_rpl_youreoper,
                "491": self._on_err_nooperhost,
                "464": self._on_err_passwdmismatch,
            }
            for event, handler in handlers.items():
                self.server_obj.add_global_handler(event, handler)

            while self._running:
                try:
                    self.client.process_forever(timeout=0.5)
                except irc.client.IRCError:
                    continue
                except Exception:
                    continue
        except Exception as e:
            self.state = ConnectionState.DISCONNECTED
            self._notify("error", f"Baglanti hatasi: {str(e)}")
            self._try_reconnect()

    def disconnect(self):
        self._user_disconnected = True
        self._auto_reconnect = False
        self._running = False
        self._joined_channels.clear()
        self._names_buffer.clear()
        self._nick_host.clear()
        self._host_nicks.clear()
        if self.server_obj:
            try:
                self.server_obj.disconnect("Gorusuruz!")
            except Exception:
                pass
        self.state = ConnectionState.DISCONNECTED
        self._notify("disconnected")
        self._notify("status", "Baglanti Kesildi", ConnectionState.DISCONNECTED)

    def _try_reconnect(self):
        if self._user_disconnected:
            return
        if not self._auto_reconnect:
            return
        if self._reconnect_attempts >= self._max_reconnect:
            self._notify("reconnect_failed", self._reconnect_attempts)
            self._notify("status", "Yeniden Baglanti Basarisiz", ConnectionState.DISCONNECTED)
            return

        self._reconnect_attempts += 1
        delay = self._reconnect_delay * self._reconnect_attempts
        self.state = ConnectionState.RECONNECTING
        self._notify("reconnecting", self._reconnect_attempts, delay)
        self._notify("status",
                      f"Yeniden Baglaniyor... ({self._reconnect_attempts}/{self._max_reconnect})",
                      ConnectionState.RECONNECTING)
        time.sleep(delay)
        if self._running and not self._user_disconnected:
            self.state = ConnectionState.CONNECTING
            self._notify("status", "Baglaniyor...", ConnectionState.CONNECTING)
            threading.Thread(target=self._run, daemon=True).start()

    def allowed_channels(self):
        k = _kanal_key(self.channel)
        return [k] if k else []

    def is_allowed_channel(self, ad):
        k = _kanal_key(ad)
        return bool(k) and k in self.allowed_channels()

    def send_message(self, message, target=None):
        hedef = str(target or self.channel or "").strip()
        if not hedef:
            return False
        if _kanal_mi(hedef) and not self.is_allowed_channel(hedef):
            self.last_send_error = f"kanal disi gonderim engellendi: {hedef}"
            return False
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.privmsg(hedef, message)
                return True
            except Exception:
                return False
        return False

    def join_channel(self, channel):
        if not channel.startswith("#"):
            channel = f"#{channel}"
        channel = _cap_channel(channel)
        if not self.is_allowed_channel(channel):
            return False
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.join(channel)
                return True
            except Exception:
                pass
        return False

    def part_channel(self, channel=None):
        if channel is None:
            channel = self.channel
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.part(channel, "Gorusuruz!")
                return True
            except Exception:
                pass
        return False

    def request_channel_list(self):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.list()
                return True
            except Exception:
                pass
        return False

    def request_names(self, channel):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self._names_buffer.pop(channel, None)
                self.server_obj.names(channel)
                return True
            except Exception:
                pass
        return False

    def send_private_message(self, nick, message):
        if self._can_send():
            try:
                self.server_obj.privmsg(nick, message)
                return True
            except Exception:
                return False
        return False

    def ban_user(self, channel, hostmask):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.mode(channel, f"+b {hostmask}")
                return True
            except Exception:
                return False
        return False

    def unban_user(self, channel, hostmask):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.mode(channel, f"-b {hostmask}")
                return True
            except Exception:
                return False
        return False

    def kick_user(self, channel, nick, reason=""):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.kick(channel, nick, reason)
                return True
            except Exception:
                return False
        return False

    def who_user(self, nick):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.who(nick)
                return True
            except Exception:
                return False
        return False

    def whois_user(self, nick):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.whois(nick)
                return True
            except Exception:
                return False
        return False

    def set_mode(self, target, modestring):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.mode(target, modestring)
                return True
            except Exception:
                return False
        return False

    def set_topic(self, channel, topic):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.topic(channel, topic)
                return True
            except Exception:
                return False
        return False

    def send_notice(self, nick, message):
        if self.server_obj and self.state == ConnectionState.CONNECTED:
            try:
                self.server_obj.notice(nick, message)
                return True
            except Exception:
                return False
        return False

    def _update_transmit_encoding(self, enc):
        try:
            if self.server_obj is not None:
                self.server_obj.transmit_encoding = enc
        except Exception:
            pass

    def _can_send(self):
        if not self.server_obj:
            return False
        if self.state == ConnectionState.CONNECTED:
            return True
        try:
            return self.server_obj.is_connected()
        except Exception:
            return False

    def send_raw(self, raw_line):
        self.last_send_error = None
        if self._can_send():
            try:
                self.server_obj.send_raw(raw_line)
                return True
            except Exception as e:
                import traceback
                self.last_send_error = f"{type(e).__name__}: {e}"
                try:
                    import tempfile
                    with open(
                            tempfile.gettempdir() + "/ircmaster_cmd.log",
                            "a", encoding="utf-8") as f:
                        f.write(traceback.format_exc() + "\n")
                except Exception:
                    pass
                return False
        self.last_send_error = "gonderim kosulu saglanmadi"
        return False

    def oper_login(self, username, password):
        return self.send_raw(f"OPER {username} {password}")

    def change_nick(self, nick):
        if self._can_send():
            try:
                self.nickname = nick
                self.server_obj.send_raw(f"NICK {nick}")
                return True
            except Exception:
                return False
        return False

    def _on_rpl_youreoper(self, connection, event):
        self.is_oper = True
        self._notify("oper_granted")

    def _on_err_nooperhost(self, connection, event):
        self.is_oper = False
        self._notify("oper_denied", "sifre hatali veya yetkisiz")

    def _on_err_passwdmismatch(self, connection, event):
        self.is_oper = False
        self._notify("oper_denied", "sifre uyumsuz")

    def _notify(self, event_type, *args):
        cb = getattr(self, f"on_{event_type}_callback", None)
        if cb:
            cb(*args)

    def _on_welcome(self, connection, event):
        self.state = ConnectionState.CONNECTED
        self.connection_count += 1
        self._reconnect_attempts = 0
        self._auto_reconnect = self.auto_reconnect_enabled
        self._notify("connected")
        self._notify("status", "Baglandi", ConnectionState.CONNECTED)
        if self.password:
            try:
                connection.privmsg("NickServ", f"IDENTIFY {self.password}")
            except Exception:
                pass
        chan_list = [c.strip() for c in str(self.channel or "").split(",")
                     if c.strip()] or [self.channel or "#Sohbet"]
        for ch in chan_list:
            if not self.is_allowed_channel(ch):
                continue
            try:
                connection.join(ch)
                self._joined_channels.add(ch)
            except Exception:
                pass
        try:
            connection.names(self.channel)
        except Exception:
            pass
        try:
            connection.list()
        except Exception:
            pass

    def _on_pubmsg(self, connection, event):
        nick = event.source.nick if hasattr(event.source, "nick") else str(event.source)
        message = event.arguments[0] if event.arguments else ""
        self._notify("message", event.target, nick, message)

    def _on_privmsg(self, connection, event):
        nick = event.source.nick if hasattr(event.source, "nick") else str(event.source)
        message = event.arguments[0] if event.arguments else ""
        if message.startswith("[WEBRTC:") and "]" in message:
            prefix_end = message.index("]")
            signal_type = message[8:prefix_end]
            signal_data = message[prefix_end + 1:]
            self._notify("webrtc_signal", nick, signal_type, signal_data)
        else:
            self._notify("privmsg", nick, message)

    def _source_parts(self, source):
        nick = getattr(source, "nick", None)
        user = getattr(source, "user", None)
        host = getattr(source, "host", None)
        if nick is None:
            nick = str(source) if source else ""
        return nick, user or "", host or ""

    def _register_nick(self, nick, host):
        if not nick:
            return
        key = nick.casefold()
        h = (host or "").strip().casefold()
        if not h or h in ("*", "none"):
            return
        prev = self._nick_host.get(key)
        if prev == h:
            return
        if prev:
            group = self._host_nicks.get(prev)
            if group:
                group.pop(key, None)
                if not group:
                    self._host_nicks.pop(prev, None)
        self._nick_host[key] = h
        self._host_nicks.setdefault(h, {})[key] = nick

    def _unregister_nick(self, nick):
        if not nick:
            return
        key = nick.casefold()
        h = self._nick_host.pop(key, None)
        if h:
            group = self._host_nicks.get(h)
            if group:
                group.pop(key, None)
                if not group:
                    self._host_nicks.pop(h, None)

    def _on_join(self, connection, event):
        nick, user, host = self._source_parts(event.source)
        ident = user or ""
        channel = event.target
        benim = nick.lower() == self.nickname.lower()
        if benim:
            self._joined_channels.add(channel)
        if not self.is_allowed_channel(channel):
            if benim:
                self._joined_channels.discard(channel)
                try:
                    self.server_obj.part(channel, "Tanimli olmayan kanal")
                except Exception:
                    pass
                self._notify(
                    "status",
                    f"{channel} tanimli kanal degil; kanaldan cikildi.")
            return
        if benim:
            try:
                self.server_obj.send_raw(f"MODE {channel}")
            except Exception:
                pass
        self._notify("user_join", channel, nick, ident, host)
        self._register_nick(nick, host)
        if host:
            key = host.strip().casefold()
            group = self._host_nicks.get(key) or {}
            others = [name for k, name in group.items()
                      if k != nick.casefold()]
            others.sort(key=str.casefold)
            if others:
                self._notify("same_ip", channel, nick, host, others)

    def _on_part(self, connection, event):
        nick, user, host = self._source_parts(event.source)
        ident = user or ""
        channel = event.target
        if nick.lower() == self.nickname.lower():
            self._joined_channels.discard(channel)
        self._unregister_nick(nick)
        self._notify("user_part", channel, nick, ident, host)

    def _on_quit(self, connection, event):
        nick, user, host = self._source_parts(event.source)
        ident = user or ""
        self._unregister_nick(nick)
        self._notify("quit", nick, ident, host)

    def _on_nick(self, connection, event):
        old, _, _ = self._source_parts(event.source)
        new = event.arguments[0] if event.arguments else ""
        if old and new and old.casefold() != new.casefold():
            if old.casefold() == self.nickname.casefold():
                self.nickname = new
            host = self._nick_host.get(old.casefold())
            self._unregister_nick(old)
            if host:
                self._register_nick(new, host)
        self._notify("nick_change", old, new)

    def _on_kick(self, connection, event):
        channel = event.target
        self._joined_channels.discard(channel)
        kicker = event.source.nick if hasattr(event.source, "nick") else str(event.source)
        reason = event.arguments[1] if len(event.arguments) > 1 else ""
        kicked = event.arguments[0] if event.arguments else ""
        if kicked:
            self._unregister_nick(kicked)
        self._notify("error", f"{kicker} sizi {channel} kanalindan atti: {reason}")

    def _on_ban(self, connection, event):
        self.state = ConnectionState.BANNED
        self._auto_reconnect = False
        channel = event.target
        self._joined_channels.discard(channel)
        banner = event.source.nick if hasattr(event.source, "nick") else str(event.source)
        self._notify("banned", f"{banner} sizi {channel} kanalindan engelledi!")
        self._notify("status", "Ban Yediniz!", ConnectionState.BANNED)

    def _on_nick_in_use(self, connection, event):
        if not self.nick_auto_retry:
            self._notify("error",
                         f"Nick '{self.nickname}' zaten kullanimda, "
                         f"degistirilmedi (otomatik giris kapali)")
            return
        self._nick_inuse_attempt = getattr(self, "_nick_inuse_attempt", 0) + 1
        base = getattr(self, "_connect_nickname", None) or self.nickname
        if self._nick_inuse_attempt >= 9:
            self._notify("error",
                         f"Nick '{base}' ve tum alternatifleri dolu - "
                         f"giris durduruldu")
            return
        new_nick = f"{base}_{self._nick_inuse_attempt}" if \
            self._nick_inuse_attempt > 1 else f"{base}_"
        self.nickname = new_nick
        try:
            connection.nick(new_nick)
        except Exception:
            pass
        self._notify("error", f"Nick zaten kullanimda, {new_nick} olarak degistirildi")

    def _on_error(self, connection, event):
        error_msg = event.arguments[0] if event.arguments else "Bilinmeyen hata"
        self._notify("error", f"Sunucu hatasi: {error_msg}")

    def _on_disconnect(self, connection, event):
        self.state = ConnectionState.DISCONNECTED
        self._joined_channels.clear()
        self._nick_host.clear()
        self._host_nicks.clear()
        self._notify("disconnected")
        self._try_reconnect()

    def _on_rpl_list(self, connection, event):
        channel = event.arguments[0] if len(event.arguments) > 0 else ""
        user_count = event.arguments[1] if len(event.arguments) > 1 else "0"
        topic = event.arguments[2] if len(event.arguments) > 2 else ""
        if channel and channel[0] not in ('&', '@', '!'):
            self._notify("channel_list", channel, user_count, topic)

    def _on_rpl_listend(self, connection, event):
        self._notify("channel_list_end")

    def _on_rpl_namreply(self, connection, event):
        try:
            channel = event.arguments[1] if len(event.arguments) > 1 else ""
            channel = channel.lstrip("=*@")
            names_str = event.arguments[2] if len(event.arguments) > 2 else ""
            names = [n for n in names_str.split() if n]
            if channel and names:
                if channel not in self._names_buffer:
                    self._names_buffer[channel] = []
                seen = set()
                for n in names:
                    clean = n.lstrip("~&@%+")
                    if clean not in seen:
                        seen.add(clean)
                        self._names_buffer[channel].append(n)
        except Exception:
            pass

    def _on_rpl_endofnames(self, connection, event):
        try:
            channel = event.arguments[0] if len(event.arguments) > 0 else ""
            channel = channel.lstrip("=*@")
            if channel and channel in self._names_buffer:
                all_names = self._names_buffer.pop(channel)
                self._notify("names", channel, all_names)
            elif channel:
                self._notify("names", channel, [])
        except Exception:
            pass

    def _on_topic(self, connection, event):
        channel = event.target
        topic = event.arguments[0] if event.arguments else ""
        self._notify("topic", channel, topic)

    def _on_rpl_topic(self, connection, event):
        channel = event.arguments[0] if len(event.arguments) > 0 else ""
        topic = event.arguments[1] if len(event.arguments) > 1 else ""
        if channel and topic:
            self._notify("topic", channel, topic)

    def _on_notice(self, connection, event):
        nick = event.source.nick if hasattr(event.source, "nick") else str(event.source)
        message = event.arguments[0] if event.arguments else ""
        self._notify("notice", nick, message)

    def _on_rpl_who(self, connection, event):
        channel = event.arguments[0] if len(event.arguments) > 0 else ""
        user = event.arguments[1] if len(event.arguments) > 1 else ""
        host = event.arguments[2] if len(event.arguments) > 2 else ""
        server = event.arguments[3] if len(event.arguments) > 3 else ""
        nick = event.arguments[4] if len(event.arguments) > 4 else ""
        realname = event.arguments[7] if len(event.arguments) > 7 else ""
        self._register_nick(nick, host)
        self._notify("who_info", channel, nick, user, host, server, realname)

    def _on_rpl_whois_user(self, connection, event):
        nick = event.arguments[0] if len(event.arguments) > 0 else ""
        user = event.arguments[1] if len(event.arguments) > 1 else ""
        host = event.arguments[2] if len(event.arguments) > 2 else ""
        realname = event.arguments[4] if len(event.arguments) > 4 else ""
        self._register_nick(nick, host)
        self._notify("whois_info", nick, "user", f"{user}@{host} ({realname})")

    def _on_rpl_whois_server(self, connection, event):
        nick = event.arguments[0] if len(event.arguments) > 0 else ""
        server_info = event.arguments[1] if len(event.arguments) > 1 else ""
        self._notify("whois_info", nick, "server", server_info)

    def _on_rpl_whois_ircop(self, connection, event):
        nick = event.arguments[0] if len(event.arguments) > 0 else ""
        self._notify("whois_info", nick, "ircop", "IRC Operator")

    def _on_rpl_whois_idle(self, connection, event):
        nick = event.arguments[0] if len(event.arguments) > 0 else ""
        idle = event.arguments[1] if len(event.arguments) > 1 else "0"
        self._notify("whois_info", nick, "idle", f"{idle} saniye")

    def _on_rpl_whois_channels(self, connection, event):
        nick = event.arguments[0] if len(event.arguments) > 0 else ""
        channels = event.arguments[1] if len(event.arguments) > 1 else ""
        self._notify("whois_info", nick, "channels", channels)

    def _on_rpl_endofwhois(self, connection, event):
        nick = event.arguments[0] if len(event.arguments) > 0 else ""
        self._notify("whois_info", nick, "end", "")

    def _on_mode(self, connection, event):
        target = event.target
        modes = event.arguments[0] if event.arguments else ""
        params = list(event.arguments[1:]) if event.arguments else []
        self._notify("mode_change", target, modes, params)

    def _on_rpl_channelmodeis(self, connection, event):
        channel = event.arguments[1] if len(event.arguments) > 1 else ""
        modes = event.arguments[2] if len(event.arguments) > 2 else ""
        if channel:
            self._notify("channel_modes", channel, modes)
