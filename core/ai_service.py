
import json
import time

import requests

_GEMINI_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
               "{model}:generateContent")
_OPENAI_URL = "{base}/chat/completions"
_DEFAULT_OPENAI_BASE = "https://api.openai.com/v1"

_MAX_TURNS = 5
_TIMEOUT = 15

_FALLBACK_KEY = ""


def set_fallback_key(k):
    global _FALLBACK_KEY
    _FALLBACK_KEY = (k or "").strip()


def _gemini_test_key():
    try:
        from core.settings_store import load_config
        cfg = (load_config() or {}).get("dj", {}) or {}
        return ((cfg.get("ai_api_key") or "").strip()
                or (cfg.get("ai_test_key") or "").strip())
    except Exception:
        return ""


class AIError(Exception):
    pass


def _clean_text(text):
    return (text or "").strip()


def _post_retry(url, headers, json_body):
    hata = None
    r = None
    for den in range(3):
        if den:
            time.sleep(1.5 * den)
        try:
            r = requests.post(url, headers=headers, json=json_body,
                              timeout=_TIMEOUT)
            hata = None
        except requests.RequestException as e:
            hata = e
            continue
        if r.status_code in (500, 502, 503, 504) and den < 2:
            continue
        return r
    if hata is not None:
        raise AIError("Gemini baglanti hatasi: %s" % hata)
    return r


def _gemini_safety():
    return [
        {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_ONLY_HIGH"},
        {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
        {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
        {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_MEDIUM_AND_ABOVE"},
    ]


def _gemini_call(api_key, model, contents, tools, handler, system=None):
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    body = {"contents": contents}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if tools:
        body["tools"] = [{"functionDeclarations": tools}]
    body["safetySettings"] = _gemini_safety()
    body["generationConfig"] = {"temperature": 0.3, "maxOutputTokens": 1024}

    bos_deneme = 0
    for _ in range(_MAX_TURNS):
        r = _post_retry(_GEMINI_URL.format(model=model), headers, body)
        if r.status_code != 200:
            detay = r.text[:300]
            if r.status_code == 429:
                detay = ("Kota/limit asildi. Gemini'de (Pro gibi) ucretli "
                         "modeller ve kotasi 0 olan yeni hesaplar 429 verir; "
                         "ucretsiz Flash modeli (gemini-3.5-flash) deneyin "
                         "veya AI Studio'da faturalandirma/kota acin. "
                         + r.text[:220])
            raise AIError("Gemini hatasi (%s): %s" % (r.status_code, detay))
        data = r.json()
        try:
            parts = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError):
            reason = data.get("promptFeedback", {}).get("blockReason",
                                                        "bos cevap")
            if bos_deneme < 2:
                bos_deneme += 1
                time.sleep(1.5)
                continue
            raise AIError("Gemini cevap vermedi (%s)" % reason)
        calls = [p.get("functionCall") for p in parts if "functionCall" in p]
        if not calls:
            return "\n".join(p.get("text", "") for p in parts if "text" in p)
        echo = {"role": "model", "parts": [
            {"functionCall": {"name": c["name"], "args": c.get("args", {})}
             } for c in calls]}
        body["contents"].append(echo)
        for c in calls:
            try:
                sonuc = handler(c["name"], c.get("args", {}) or {})
            except Exception as e:
                sonuc = "Hata: %s" % e
            body["contents"].append({
                "role": "user",
                "parts": [{"functionResponse": {
                    "name": c["name"],
                    "response": {"result": str(sonuc)}}}],
            })
    raise AIError("Gemini caga fazla dondu")


def _openai_call(base_url, api_key, model, messages, tools, handler):
    url = _OPENAI_URL.format(base=base_url.rstrip("/"))
    headers = {"Authorization": "Bearer %s" % api_key,
               "Content-Type": "application/json"}
    body = {"model": model, "messages": messages, "temperature": 0.3, "max_tokens": 200}
    if tools:
        body["tools"] = [{"type": "function", "function": t} for t in tools]

    for _ in range(_MAX_TURNS):
        r = _post_retry(url, headers, body)
        if r.status_code != 200:
            raise AIError("OpenAI hatasi (%s): %s" % (r.status_code,
                                                      r.text[:200]))
        data = r.json()
        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError):
            raise AIError("OpenAI cevap vermedi")
        calls = msg.get("tool_calls")
        if not calls:
            return _clean_text(msg.get("content"))
        messages.append({"role": "assistant", "content": msg.get("content") or None,
                         "tool_calls": calls})
        for call in calls:
            fn = call.get("function", {})
            name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except Exception:
                args = {}
            try:
                sonuc = handler(name, args)
            except Exception as e:
                sonuc = "Hata: %s" % e
            messages.append({"role": "tool",
                             "tool_call_id": call.get("id", ""),
                             "content": str(sonuc)})
    raise AIError("OpenAI caga fazla dondu")


class AIService:
    def __init__(self, provider="", api_key="", model="", base_url=""):
        self.provider = (provider or "").lower().strip()
        self.api_key = (api_key or "").strip()
        self.model = (model or "").strip()
        self.base_url = (base_url or "").strip()

    @property
    def ready(self):
        return bool(self.provider in ("gemini", "openai") and self.api_key
                    and self.model)

    def ask(self, system, user, tools=None, handler=None):
        if not self.ready:
            raise AIError("Yapay zeka ayarlari eksik (sağlayici/anahitar/model)")
        if self.provider == "gemini":
            contents = [{"role": "user", "parts": [{"text": _clean_text(user)}]}]
            try:
                return _gemini_call(self.api_key, self.model, contents,
                                    tools or [], handler or (lambda n, a: ""),
                                    system=_clean_text(system))
            except AIError as _e:
                if (_FALLBACK_KEY and _FALLBACK_KEY != self.api_key
                        and "429" in str(_e)):
                    return _gemini_call(
                        _FALLBACK_KEY, self.model, contents,
                        tools or [], handler or (lambda n, a: ""),
                        system=_clean_text(system))
                raise
        messages = [{"role": "system", "content": _clean_text(system)}]
        messages.append({"role": "user", "content": _clean_text(user)})
        base = self.base_url or _DEFAULT_OPENAI_BASE
        return _openai_call(base, self.api_key, self.model, messages,
                            tools or [], handler or (lambda n, a: ""))


def ai_test_question(provider, api_key, model, base_url="", question=(
        "Selam! Kisa bir cevap ver")):
    api_key = (api_key or "").strip()
    if provider == "gemini" and not api_key:
        api_key = _gemini_test_key()
    svc = AIService(provider, api_key, model, base_url)
    if not svc.ready:
        raise AIError("Eksik ayar: saglayici + anahtar + model")
    sonuc = svc.ask(
        "Sen kisa ve oz konusan yardimci bir yapay zekasin.",
        question)
    if not sonuc:
        raise AIError("AI bos cevap dondurdu - ayarlari kontrol edin")
    return sonuc