
import asyncio
import array as _array
import os
import re as _re
import struct
import subprocess
import sys as _sys
import tempfile
import uuid
import threading
import time

from core.app_paths import data_dir

# edge-tts ve google-genai agir paketlerdir (toplam ~3 sn import). Sadece
# gercekten ses uretilirken yuklenirler; boylece program acilisi hizlanir.
_edge_tts_mod = None
_edge_tts_denendi = False
_genai_mod = None
_genai_denendi = False


def _edge_tts_al():
    global _edge_tts_mod, _edge_tts_denendi
    if _edge_tts_mod is not None:
        return _edge_tts_mod
    if _edge_tts_denendi:
        return None
    _edge_tts_denendi = True
    try:
        import edge_tts as mod
        _edge_tts_mod = mod
    except Exception:
        _edge_tts_mod = None
    return _edge_tts_mod


def _genai_al():
    global _genai_mod, _genai_denendi
    if _genai_mod is not None:
        return _genai_mod
    if _genai_denendi:
        return None
    _genai_denendi = True
    try:
        from google import genai as mod
        _genai_mod = mod
    except Exception:
        _genai_mod = None
    return _genai_mod


def _genai_var():
    return _genai_al() is not None


try:
    import miniaudio
    _HAS_MINIAUDIO = True
except Exception:
    _HAS_MINIAUDIO = False

_EDGE_VOICES = {
    "emel": "tr-TR-EmelNeural",
    "ahmet": "tr-TR-AhmetNeural",
    "nuray": "tr-TR-NurayNeural",
    "zeynep": "tr-TR-NurayNeural",
}
_DEFAULT_VOICE = "emel"
_EDGE_RATE = "-10%"
_EDGE_PITCH = "-10Hz"

_LIVE_MODEL = "models/gemini-2.5-flash-native-audio-latest"
_LIVE_VOICES = {
    "mert": "Charon",
    "selin": "Kore",
    "kaan": "Puck",
    "baran": "Fenrir",
    "ece": "Aoede",
    "zeynep": "Leda",
    "emre": "Orus",
    "melis": "Zephyr",
}
_LIVE_ALIAS = {
    "charon": "mert",
    "kore": "selin",
    "puck": "kaan",
    "fenrir": "baran",
    "aoede": "ece",
    "leda": "zeynep",
    "orus": "emre",
    "zephyr": "melis",
}
_LIVE_RATE = 24000
# Gemini canli ses 32768 tepede gelebiliyor; parca bazli sabit kazanc.
_LIVE_STREAM_GAIN = 26000.0 / 32768.0

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

_WINRT_PS1 = r"""
param([string]$TextFile, [string]$OutFile, [string]$WantGender)
$text = Get-Content -LiteralPath $TextFile -Raw
Add-Type -AssemblyName System.Runtime.WindowsRuntime | Out-Null
[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime] | Out-Null
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}
$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
try {
    $voices = @([Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -eq 'tr-TR' })
    $voice = $null
    if ($WantGender -and $WantGender -ne '') {
        $voice = $voices | Where-Object { $_.Gender.ToString() -eq $WantGender } | Select-Object -First 1
        if (-not $voice) { Write-Error 'Istenen cinsiyette Turkce ses bulunamadi'; exit 3 }
    }
    if (-not $voice) { $voice = $voices | Select-Object -First 1 }
    if (-not $voice) { Write-Error 'Turkce ses bulunamadi'; exit 2 }
    $synth.Voice = $voice
    $stream = Await ($synth.SynthesizeTextToStreamAsync($text)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
    $fs = [System.IO.File]::Create($OutFile)
    $inStream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)
    $inStream.CopyTo($fs)
    $inStream.Dispose()
    $fs.Dispose()
    $stream.Dispose()
} finally {
    $synth.Dispose()
}
Write-Output "OK"
"""


def _winrt_frames(text, out_path, voice_key=None):
    txt_file = os.path.join(tempfile.gettempdir(),
                            "dj_voice_ann_%s.txt" % uuid.uuid4().hex[:8])
    ps_file = os.path.join(tempfile.gettempdir(),
                           "dj_voice_ann_%s.ps1" % uuid.uuid4().hex[:8])
    want = "Female" if str(voice_key or "").lower() == "emel" else "Male"
    try:
        with open(txt_file, "w", encoding="utf-8") as f:
            f.write(text)
        with open(ps_file, "w", encoding="utf-8") as f:
            f.write(_WINRT_PS1)
        cmd = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", ps_file,
            "-TextFile", txt_file,
            "-OutFile", out_path,
            "-WantGender", want,
        ]
        subprocess.run(cmd, timeout=30, check=True,
                       creationflags=_CREATE_NO_WINDOW)
        if not os.path.exists(out_path) or os.path.getsize(out_path) < 100:
            return None
        dec = miniaudio.decode_file(
            out_path, miniaudio.SampleFormat.SIGNED16, 1, 44100)
        if not dec.samples or len(dec.samples) <= 0:
            return None
        return list(dec.samples)
    except Exception:
        return None
    finally:
        for p in (txt_file, ps_file):
            try:
                os.remove(p)
            except Exception:
                pass


def _loop_kapat(loop):
    try:
        pending = asyncio.all_tasks(loop)
        for t in pending:
            t.cancel()
        if pending:
            loop.run_until_complete(
                asyncio.gather(*pending, return_exceptions=True))
    except Exception:
        pass
    try:
        loop.close()
    except Exception:
        pass


_LOOP_LOCK = threading.Lock()
_TTS_LOOP = None
_TTS_LOOP_THREAD = None


def _ensure_loop():
    global _TTS_LOOP, _TTS_LOOP_THREAD
    with _LOOP_LOCK:
        if _TTS_LOOP is None or _TTS_LOOP.is_closed():
            _TTS_LOOP = asyncio.new_event_loop()
            _TTS_LOOP_THREAD = threading.Thread(
                target=lambda: _TTS_LOOP.run_forever(),
                daemon=True, name="TTSSesLoop")
            _TTS_LOOP_THREAD.start()
        return _TTS_LOOP


def _run_coro(coro, timeout=45.0):
    loop = _ensure_loop()
    fut = asyncio.run_coroutine_threadsafe(coro, loop)
    if timeout is None:
        return fut.result()
    return fut.result(timeout=timeout)


def _tts_kapat():
    global _TTS_LOOP, _TTS_LOOP_THREAD
    loop = None
    with _LOOP_LOCK:
        loop = _TTS_LOOP
        _TTS_LOOP = None
        _TTS_LOOP_THREAD = None
    if loop is not None and not loop.is_closed():
        loop.call_soon_threadsafe(loop.stop)
        time.sleep(0.2)
        _loop_kapat(loop)


def _edge_frames(text, out_path, voice_key="ahmet"):
    voice = _EDGE_VOICES.get(str(voice_key or "").lower(),
                             _EDGE_VOICES[_DEFAULT_VOICE])

    async def _gen():
        com = _edge_tts_al().Communicate(text, voice,
                                         rate=_EDGE_RATE, pitch=_EDGE_PITCH)
        await com.save(out_path)

    try:
        _run_coro(_gen())
    except Exception:
        _live_hata_log("Edge TTS calistirma hatasi")
        return None
    if not os.path.exists(out_path):
        return None
    dec = miniaudio.decode_file(
        out_path, miniaudio.SampleFormat.SIGNED16, 1, 44100)
    if not dec.samples or len(dec.samples) <= 0:
        return None
    return list(dec.samples)


def _raw_pcm16_to_wav(path, pcm, rate):
    with open(path, "wb") as f:
        data_len = len(pcm)
        byte_rate = rate * 1 * 2
        f.write(b"RIFF")
        f.write(struct.pack("<I", 36 + data_len))
        f.write(b"WAVEfmt ")
        f.write(struct.pack("<IHHIIHH", 16, 1, 1, rate, byte_rate, 2, 16))
        f.write(b"data")
        f.write(struct.pack("<I", data_len))
        f.write(pcm)


def _live_hata_log(msg):
    try:
        import time as _t
        yol = os.path.join(data_dir(), "anons_hata.log")
        with open(yol, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (_t.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def _tts_debug(msg):
    try:
        import time as _t
        yol = os.path.join(data_dir(), "anons_debug.log")
        with open(yol, "a", encoding="utf-8") as f:
            f.write("[%s] TTS | %s\n"
                    % (_t.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def _ses_seviyesi(frames, hedef_tepe=26000, en_fazla=4.0):
    """TTS seviyesini hedef tepeye getirir; kırpmayı ve hışırtıyı önler.

    Gemini canlı ses bazen 32768 (tam ölçek) tepede geliyor; bunu düşürüp
    MP3 kodlayıcıya kırpmaya yakın sinyal verilmesini engelliyoruz.
    """
    if not frames:
        return frames
    try:
        tepe = max(abs(int(v)) for v in frames)
        if tepe <= 0:
            return frames
        olcek = min(en_fazla, float(hedef_tepe) / float(tepe))
        if 0.96 <= olcek <= 1.05:
            return frames
        return [int(max(-32000, min(32000, v * olcek))) for v in frames]
    except Exception:
        return frames


def _dilim_parca(metin, hedef=400):
    satirlar = [s for s in (metin or "").splitlines() if s.strip()]
    if not satirlar:
        return []
    parcalar, cur = [], ""
    for satir in satirlar:
        for kelime in _re.findall(r"\S+\s*", satir):
            if cur and len(cur) + len(kelime) > hedef:
                parcalar.append(cur.strip())
                cur = ""
            cur += kelime
            while len(cur) >= hedef:
                parcalar.append(cur[:hedef].strip())
                cur = cur[hedef:]
        if cur:
            cur += "\n"
    if cur.strip():
        parcalar.append(cur.strip())
    return [p for p in parcalar if p.strip()]


def _parca_birlestir(toplam, yeni, fade_ms=30):
    """Ayrı TTS oturumlarından gelen parçaları tıksız birleştirir."""
    if not yeni:
        return toplam
    if not toplam:
        return list(yeni)
    n = min(int(44100 * fade_ms / 1000.0), len(toplam), len(yeni))
    if n < 8:
        toplam.extend(yeni)
        return toplam
    birlesik = [
        int(toplam[-n + i] * (1.0 - i / float(n)) + yeni[i] * (i / float(n)))
        for i in range(n)
    ]
    toplam[-n:] = birlesik
    toplam.extend(yeni[n:])
    return toplam


def _live_yayin(text, voice_key, api_key):
    parcalar = _dilim_parca(text, 300)
    if not parcalar:
        return None
    toplam = []
    for p in parcalar:
        basarili = False
        for den in range(4):
            if den:
                time.sleep(1.5)
            try:
                f = _live_frames(p, voice_key, api_key)
                if not f:
                    continue
                sure = len(f) / 44100.0
                beklenen = max(2.0, len(p) / 20.0)
                if sure < beklenen * 0.45:
                    _live_hata_log(
                        "Canli parca erken bitti (%ds/%dkr) - tekrar "
                        "deneniyor" % (sure, len(p)))
                    continue
                toplam = _parca_birlestir(toplam, f)
                basarili = True
                break
            except Exception as e:
                _live_hata_log(
                    "Canli parca deneme %d hata: %r" % (den + 1, e))
                continue
        if not basarili:
            _live_hata_log(
                "Canli parca uretilemedi (%dkr) - anons atlandi" % len(p))
            return None
    return toplam or None


def _pcm16_parca_to_frames(data):
    """Gemini 24 kHz PCM16 parcasini 44.1 kHz float listeye cevirir."""
    if not data:
        return []
    data = bytes(data)
    if len(data) % 2:
        data = data[:-1]
    samp = _array.array("h")
    samp.frombytes(data)
    if _sys.byteorder != "little":
        samp.byteswap()
    if len(samp) < 2:
        return []
    n = int(len(samp) * 44100.0 / _LIVE_RATE)
    if n <= 0:
        return []
    oran = _LIVE_RATE / 44100.0
    son = samp[-1]
    kazanc = _LIVE_STREAM_GAIN
    out = []
    for i in range(n):
        pos = i * oran
        j = int(pos)
        if j >= len(samp) - 1:
            out.append(int(son * kazanc))
            continue
        f = pos - j
        out.append(int((samp[j] * (1.0 - f) + samp[j + 1] * f) * kazanc))
    return out


def _live_frames(text, voice_key, api_key, on_chunk=None):
    genai = _genai_al()
    if genai is None:
        _live_hata_log("Canli ses: google-genai paketi yuklu degil (exe eksik)")
        return None
    if not api_key:
        _live_hata_log("Canli ses: API anahtari bos (ai_api_key)")
        return None
    key = str(voice_key or "").lower()
    voice_name = _LIVE_VOICES.get(key)
    if not voice_name:
        _live_hata_log("Canli ses: bilinmeyen ses anahtari: %r" % (voice_key,))
        return None
    try:
        from google.genai import types
    except Exception as e:
        _live_hata_log("Canli ses: types import hatasi: %s" % e)
        return None
    collected = bytearray()

    async def _gen():
        client = genai.Client(api_key=api_key,
                              http_options={"api_version": "v1alpha"})
        try:
            config = types.LiveConnectConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=voice_name))),
                system_instruction=(
                    "Sen bir radyo dj sin ve dinleyici değilsin "
                    "ve SU ANDA YAYINDASIN; dinleyicilere konusuyorsun."
                    "\nSana iletilecek metin, yayinda okuman gereken "
                    "SUNUCU METNIDIR."
                    "\nKESIN KURALLAR:"
                    "\n- Metni BIREBIR, aynen ve tamamiyla oku; eksiltme, "
                    "genisletme, kelime degistirme YAPMA."
                    "\n- Kendini kesinlikle 'yapay zeka', 'bot', "
                    "'program', 'model', 'asistan' diye TANITMA; sen bu "
                    "kanalin radyo DJ'i Tom'sun."
                    "\n- 'sarki calamam', 'sarki gonderemem', 'bunu "
                    "yapamam', 'edemem', 'yapamiyorum' gibi red ve "
                    "caresizlik cumleleri ASLA KURMA; sen yayinda sozun "
                    "ustasisin, verilen metni okuyorsun."
                    "\n- Soru sorma, aciklama ekleme, sarkiyi/tanimlamayi "
                    "yorumlama, dinleyiciyi selamlama, program tanitimi "
                    "yapma; sadece verilen metni oku."),
            )
            async with client.aio.live.connect(
                    model=_LIVE_MODEL, config=config) as session:
                await session.send_client_content(
                    turns={"parts": [{"text": (
                        "Birebir okumak icin mikrofon metni: " + text)}]},
                    turn_complete=True)
                async for resp in session.receive():
                    sc = resp.server_content
                    if sc is not None and sc.model_turn and sc.model_turn.parts:
                        for part in sc.model_turn.parts:
                            if part.inline_data is not None:
                                if on_chunk is not None:
                                    try:
                                        parca = _pcm16_parca_to_frames(
                                            part.inline_data.data)
                                        if parca:
                                            on_chunk(parca)
                                    except Exception as e:
                                        _live_hata_log(
                                            "Canli parca iletim hatasi: %r" % (e,))
                                else:
                                    collected.extend(part.inline_data.data)
                    if sc is not None and sc.turn_complete:
                        break
        finally:
            try:
                await client.aio.close()
            except Exception:
                pass

    try:
        _run_coro(_gen())
    except Exception as e:
        _live_hata_log("Canli ses iletisim hatasi: %s" % e)
        return None
    if on_chunk is not None:
        return None
    if not collected:
        _live_hata_log("Canli ses: ses parcasi gelmedi (bos yanit)")
        return None
    # 16-bit PCM çift baytlık örneklerden oluşur; tek bayt kaymaya neden olur.
    if len(collected) % 2:
        del collected[-1]
    wav = os.path.join(tempfile.gettempdir(),
                       "dj_voice_live_%s.wav" % uuid.uuid4().hex[:8])
    try:
        _raw_pcm16_to_wav(wav, bytes(collected), _LIVE_RATE)
        dec = miniaudio.decode_file(
            wav, miniaudio.SampleFormat.SIGNED16, 1, 44100)
        if not dec.samples or len(dec.samples) <= 0:
            _live_hata_log("Canli ses: cozumlenen ornek yok")
            return None
        return list(dec.samples)
    except Exception as e:
        _live_hata_log("Canli ses: wav cozumleme hatasi: %s" % e)
        return None
    finally:
        try:
            os.remove(wav)
        except Exception:
            pass


def stream_voice_anons(text, voice=None, api_key=None, on_chunk=None):
    """Ses parçasi gelir gelmez on_chunk'a verir; tamamini beklemez."""
    text = (text or "").strip()
    if not text or on_chunk is None:
        return False
    voice = _LIVE_ALIAS.get(str(voice or "").lower(), str(voice or "").lower())
    if voice not in _LIVE_VOICES or not _genai_var() or not api_key:
        _live_hata_log("Canli streaming uygun degil (ses=%r)" % (voice,))
        return False
    alindi = [False]

    def _parca(frames):
        alindi[0] = True
        on_chunk(frames)

    try:
        _tts_debug("Canli streaming basladi | ses=%s | %s" % (voice, text[:70]))
        _live_frames(text, voice, api_key, on_chunk=_parca)
    except Exception as e:
        _live_hata_log("Canli streaming hatasi: %r" % (e,))
    _tts_debug("Canli streaming bitti | parca=%s" % ("EVET" if alindi[0] else "YOK"))
    return alindi[0]


def play_voice_anons_streaming(engine, text, voice, api_key,
                               title="Sesli Anons", mute_music=False):
    """Anonsu ilk PCM parçasiyla baslatir; ses gecikmesini ortadan kaldirir.

    Sarki caliyorsa anons hemen baslatilmaz; parcalar toplanip siradaki
    sarki gecisine (kuyruga) birakilir. Boylece anons sarkiyi bolmez.
    """
    if engine is None:
        return False
    basladi = [False]
    denendi = [False]
    biriken = []

    def _parca(frames):
        if not frames:
            return
        # Ilk parcadan sonra tekrar baslatma denemesi yapma; aksi halde
        # anons cumle ortasindan baslayabilir.
        if not denendi[0]:
            denendi[0] = True
            basladi[0] = bool(engine.begin_voice_anons_stream(
                title, mute_music=mute_music))
        if basladi[0]:
            engine.append_voice_anons_frames(frames)
        else:
            biriken.append(list(frames))

    ok = stream_voice_anons(text, voice, api_key, _parca)
    if basladi[0]:
        engine.finish_voice_anons_stream()
        return bool(ok)
    if biriken:
        parcalar = [v for parca in biriken for v in parca]
        return bool(engine.play_voice_anons(
            parcalar, title, mute_music=mute_music))
    return False


def generate_voice_anons(text, out_path=None, voice=None, api_key=None):
    text = (text or "").strip()
    if not text:
        return None
    voice = _LIVE_ALIAS.get(str(voice or "").lower(), str(voice or "").lower())
    is_live = voice in _LIVE_VOICES
    # Yerel ses yedegi YOK: secili DJ sesi (melis/baran) her zaman
    # kendi sesiyle anons eder; emel/ahmet ASLA anonsa karismaz.
    local_voice = voice
    wav = out_path or os.path.join(tempfile.gettempdir(),
                                   "dj_voice_anons_%s.wav" %
                                   uuid.uuid4().hex[:8])
    for p in (wav, wav + ".wma", wav + ".mp3"):
        try:
            if os.path.exists(p):
                os.remove(p)
        except Exception:
            pass

    _tts_debug("istenen ses=%s (canli=%s) metin=%s"
               % (voice or "?", is_live, text[:80]))

    if is_live:
        if not _HAS_MINIAUDIO:
            _live_hata_log(
                "Canli ses: miniaudio yok; baska ses kullanilmayacak - "
                "anons atlandi")
            _tts_debug("Canli ses: miniaudio yok")
            return None
        frames = _live_yayin(text, voice, api_key)
        if frames:
            _tts_debug("Gemini canli ses OK | %d frame" % len(frames))
            return _ses_seviyesi(frames)
        _live_hata_log(
            "Canli ses basarisiz; baska ses kullanilmayacak - anons atlandi")
        _tts_debug("Gemini canli ses YOK")
        return None

    if voice not in _EDGE_VOICES:
        _tts_debug("Bilinmeyen yerel ses: %r - anons atlandi" % (voice,))
        return None

    if _HAS_MINIAUDIO:
        try:
            wma = wav + ".wma"
            frames = _winrt_frames(text, wma, local_voice)
            if frames:
                _tts_debug("Windows yerel ses OK | %s | %d frame"
                           % (local_voice, len(frames)))
                return _ses_seviyesi(frames)
        except Exception as e:
            _tts_debug("Windows yerel ses hata | %r" % (e,))
    # Yerel Windows sesi yoksa cevrimici edge-tts ile oku.
    if _edge_tts_al() is not None and _HAS_MINIAUDIO:
        try:
            mp3 = wav + ".mp3"
            _live_hata_log("Yerel ses yok; edge-tts yedegi deneniyor")
            frames = _edge_frames(text, mp3, local_voice)
            if frames:
                _tts_debug("edge-tts OK | %s | %d frame"
                           % (local_voice, len(frames)))
                return _ses_seviyesi(frames)
            _tts_debug("edge-tts YOK | %s" % local_voice)
        except Exception as e:
            _tts_debug("edge-tts hata | %r" % (e,))
    _live_hata_log(
        "Yedek ses de yok (cinsiyete uygun yerel tr-TR ses yok) - "
        "anons yanlis sesle okunmadi diye atlanti")
    _tts_debug("TUM SES KAYNAKLARI BASARISIZ")

    return None