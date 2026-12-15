"""Verbindung zu allen KI-Anbietern.

Ein einheitlicher Aufruf `chat(model_ref, messages, tools)` für alle Anbieter.
model_ref hat die Form "anbieter:modellname", z. B. "nvidia:nvidia/llama-3.3-nemotron-super-49b-v1.5".
Nachrichten sind intern im OpenAI-Format; für Claude wird umgewandelt.
"""
from __future__ import annotations
from .fehler import swallowed

import asyncio
import json
import re
import time
from dataclasses import dataclass, field

import anthropic
import httpx

from .config import settings


class ProviderError(Exception):
    def __init__(self, msg: str, retryable: bool = False, tools_unsupported: bool = False):
        super().__init__(msg)
        self.retryable = retryable
        self.tools_unsupported = tools_unsupported


@dataclass
class Reply:
    text: str = ""
    tool_calls: list = field(default_factory=list)  # [{"id","name","arguments":dict}]
    thinking: str = ""
    raw: list | None = None  # Claude: Original-Blöcke (müssen unverändert zurück)
    model: str = ""
    usage: dict = field(default_factory=dict)
    stop: str = ""


def split_ref(ref: str) -> tuple[str, str]:
    if ":" not in ref:
        raise ProviderError(f"Modell '{ref}' braucht die Form anbieter:modell")
    p, m = ref.split(":", 1)
    return p.strip(), m.strip()


_http: httpx.AsyncClient | None = None
import contextvars as _cv
EFFORT: _cv.ContextVar = _cv.ContextVar("flexano_effort", default="")  # vom Stärke-Regler gesetzt
FAST_FAIL: _cv.ContextVar = _cv.ContextVar("flexano_fast_fail", default=False)  # Gespräch: bei Limit sofort zum nächsten Modell, nicht warten
_usage_cb = None  # wird von memory.py gesetzt


def set_usage_callback(cb):
    global _usage_cb
    _usage_cb = cb


def http() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient(timeout=httpx.Timeout(settings.get("models.request_timeout", 180), connect=20),
                                  follow_redirects=True)
    return _http


def provider_conf(name: str) -> dict:
    provs = settings.providers()
    if name not in provs:
        raise ProviderError(f"Unbekannter Anbieter '{name}'")
    conf = provs[name]
    if not conf.get("enabled", True):
        raise ProviderError(f"Anbieter '{name}' ist ausgeschaltet")
    keys = settings.api_keys(name)
    if not keys and not conf.get("no_key"):
        raise ProviderError(f"Für '{conf['label']}' fehlt der API-Key (Dashboard → Modelle & Keys)")
    return {**conf, "key": keys[0] if keys else "", "keys": keys}


# ------------------------------------------------------------------ Key-Rotation
KEY_COOLDOWN: dict[tuple, float] = {}   # (anbieter, key-nummer) -> bis wann überspringen
KEY_ACTIVE: dict[str, int] = {}         # anbieter -> zuletzt erfolgreich benutzter Key


def _limit_or_bad_key(msg: str) -> int:
    """Wie lange (Sek.) ein Key pausieren soll: 0 = kein Key-Problem."""
    m = msg.lower()
    if msg.startswith(("401", "403")) or "ungültig" in m or "invalid api key" in m or "unauthorized" in m:
        return 6 * 3600          # Key ungültig/gesperrt
    if "quota" in m or "per day" in m or "per-day" in m or msg.startswith("402") or "credits" in m:
        return 3600              # Tageskontingent
    if msg.startswith("429") or "rate limit" in m or "limit erreicht" in m:
        return 120               # kurzzeitiges Limit
    return 0


def keys_status() -> dict:
    now = time.time()
    out = {}
    for p in settings.providers():
        n = len(settings.api_keys(p))
        if n:
            out[p] = {"count": n, "active": KEY_ACTIVE.get(p, 0),
                      "paused": {i: int(KEY_COOLDOWN[(p, i)] - now) for i in range(n) if KEY_COOLDOWN.get((p, i), 0) > now}}
    return out


THINK_RE = re.compile(r"<think(?:ing)?>(.*?)</think(?:ing)?>", re.S)


def _strip_think(text: str) -> tuple[str, str]:
    thoughts = "\n".join(m.strip() for m in THINK_RE.findall(text or ""))
    clean = THINK_RE.sub("", text or "")
    # offenes <think> ohne Ende (abgeschnitten)
    if "<think>" in clean:
        before, _, after = clean.partition("<think>")
        thoughts += after
        clean = before
    return clean.strip(), thoughts.strip()


# ------------------------------------------------------------------ OpenAI-kompatibel
def _to_openai_messages(messages: list, flatten_tools: bool) -> list:
    out = []
    for m in messages:
        role = m["role"]
        if role == "tool":
            if flatten_tools:
                out.append({"role": "user", "content": f"[Ergebnis von Werkzeug {m.get('name', '')}]\n{m['content']}"})
            else:
                out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"] or "(leer)"})
        elif role == "assistant":
            msg = {"role": "assistant", "content": m.get("content") or ""}
            tcs = m.get("tool_calls") or []
            if tcs and flatten_tools:
                calls = "\n".join("```json\n" + json.dumps({"tool": t["name"], "args": t["arguments"]}, ensure_ascii=False) + "\n```" for t in tcs)
                msg["content"] = (msg["content"] + "\n" + calls).strip()
            elif tcs:
                msg["tool_calls"] = [{"id": t["id"], "type": "function",
                                      "function": {"name": t["name"], "arguments": json.dumps(t["arguments"], ensure_ascii=False)}}
                                     for t in tcs]
                if not msg["content"]:
                    msg["content"] = None
            out.append(msg)
        elif role == "user" and m.get("images"):
            parts = [{"type": "text", "text": m["content"] or "Was ist auf dem Bild?"}]
            for im in m["images"]:
                parts.append({"type": "image_url", "image_url": {"url": f"data:{im['mime']};base64,{im['data']}"}})
            out.append({"role": "user", "content": parts})
        else:
            out.append({"role": role, "content": m["content"]})
    # gleiche Rollen hintereinander zusammenführen (manche Anbieter mögen das nicht)
    merged = []
    for m in out:
        if merged and m["role"] in ("user", "system") and merged[-1]["role"] == m["role"] and isinstance(m["content"], str) and isinstance(merged[-1]["content"], str):
            merged[-1]["content"] += "\n\n" + m["content"]
        else:
            merged.append(m)
    return merged


async def _openai_chat(conf, model, messages, tools, temperature, max_tokens) -> Reply:
    url = conf["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if conf.get("key"):
        headers["Authorization"] = f"Bearer {conf['key']}"
    if "openrouter" in url:
        headers["HTTP-Referer"] = "http://localhost"
        headers["X-Title"] = "Flexano"
    body = {"model": model, "messages": _to_openai_messages(messages, flatten_tools=not tools)}
    if tools:
        body["tools"] = [{"type": "function", "function": t} for t in tools]
        body["tool_choice"] = "auto"
    if temperature is not None:
        body["temperature"] = temperature
    if max_tokens:
        body["max_tokens"] = max_tokens

    for attempt in range(4):
        try:
            r = await http().post(url, headers=headers, json=body)
        except httpx.TimeoutException:
            # Modell hängt (z. B. Warteschlange beim Gratis-Anbieter) -> sofort zum nächsten Modell
            raise ProviderError(f"Zeitüberschreitung nach {settings.get('models.request_timeout', 90)} s (Modell überlastet)", retryable=True)
        except httpx.HTTPError as e:
            if attempt < 1:
                await asyncio.sleep(2 * (attempt + 1))
                continue
            raise ProviderError(f"Verbindung fehlgeschlagen: {e}", retryable=True)
        if r.status_code == 200:
            break
        txt = r.text[:600]
        low = txt.lower()
        if r.status_code == 400 and "temperature" in low and "temperature" in body:
            body.pop("temperature"); continue
        if r.status_code == 400 and "max_tokens" in low and "max_tokens" in body:
            body["max_completion_tokens"] = body.pop("max_tokens"); continue
        if r.status_code in (400, 404, 422) and tools and ("tool" in low or "function" in low):
            raise ProviderError(f"Modell kann keine Werkzeuge: {txt}", tools_unsupported=True)
        if r.status_code in (429, 500, 502, 503, 504):
            if attempt < 2 and not FAST_FAIL.get():
                wait = float(r.headers.get("retry-after", 0) or 0) or 3 * (attempt + 1)
                await asyncio.sleep(min(wait, 20))
                continue
            raise ProviderError(f"{r.status_code}: {txt}", retryable=True)
        raise ProviderError(f"{r.status_code}: {txt}", retryable=r.status_code in (401, 402, 403, 404))
    data = r.json()
    if "choices" not in data or not data["choices"]:
        raise ProviderError(f"Leere Antwort: {str(data)[:300]}", retryable=True)
    msg = data["choices"][0].get("message", {})
    text, thoughts = _strip_think(msg.get("content") or "")
    thoughts = (msg.get("reasoning_content") or msg.get("reasoning") or "") + thoughts
    calls = []
    for i, tc in enumerate(msg.get("tool_calls") or []):
        fn = tc.get("function", {})
        args = fn.get("arguments") or "{}"
        if isinstance(args, str):
            args = repair_json(args)
            if not isinstance(args, dict):
                args = {"_raw": fn.get("arguments")}
        calls.append({"id": tc.get("id") or f"call_{int(time.time()*1000)}_{i}", "name": fn.get("name", ""), "arguments": args})
    u = data.get("usage") or {}
    return Reply(text=text, tool_calls=calls, thinking=str(thoughts).strip(), model=model,
                 usage={"in": u.get("prompt_tokens", 0), "out": u.get("completion_tokens", 0)},
                 stop=data["choices"][0].get("finish_reason", ""))


# ------------------------------------------------------------------ Claude (Anthropic SDK)
_anthropic_clients: dict = {}
FALLBACK_MODELS = ("claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5")


def _anthropic_client(key: str, base_url: str) -> anthropic.AsyncAnthropic:
    k = (key, base_url)
    if k not in _anthropic_clients:
        _anthropic_clients[k] = anthropic.AsyncAnthropic(api_key=key, base_url=base_url or None, max_retries=2,
                                                         timeout=settings.get("models.request_timeout", 180) * 3)
    return _anthropic_clients[k]


def _to_anthropic(messages: list, model: str) -> tuple[str, list]:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    out: list = []

    def push(role, blocks):
        if out and out[-1]["role"] == role:
            out[-1]["content"].extend(blocks)
        else:
            out.append({"role": role, "content": list(blocks)})

    for m in messages:
        r = m["role"]
        if r == "system":
            continue
        if r == "user":
            blocks = [{"type": "image", "source": {"type": "base64", "media_type": im["mime"], "data": im["data"]}}
                      for im in (m.get("images") or [])]
            push("user", blocks + [{"type": "text", "text": m["content"] or "(leer)"}])
        elif r == "tool":
            push("user", [{"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"] or "(leer)",
                           **({"is_error": True} if m.get("is_error") else {})}])
        elif r == "assistant":
            if m.get("raw") and m.get("raw_model") == model:
                push("assistant", m["raw"])  # unverändert zurückgeben (Denk-Blöcke!)
            else:
                blocks = []
                if m.get("content"):
                    blocks.append({"type": "text", "text": m["content"]})
                for t in m.get("tool_calls") or []:
                    blocks.append({"type": "tool_use", "id": t["id"], "name": t["name"], "input": t["arguments"]})
                if blocks:
                    push("assistant", blocks)
    if out and out[0]["role"] != "user":
        out.insert(0, {"role": "user", "content": [{"type": "text", "text": "(Start)"}]})
    return system, out


async def _anthropic_chat(conf, model, messages, tools, max_tokens) -> Reply:
    client = _anthropic_client(conf["key"], conf.get("base_url"))
    system, msgs = _to_anthropic(messages, model)
    kwargs = {"model": model, "max_tokens": max(max_tokens or 16000, 16000), "messages": msgs}
    if system:
        kwargs["system"] = system
    if tools:
        kwargs["tools"] = [{"name": t["name"], "description": t.get("description", ""), "input_schema": t["parameters"]} for t in tools]
    effort = EFFORT.get() or settings.get("models.anthropic_effort", "medium")
    if effort:
        kwargs["output_config"] = {"effort": effort}
    if model in FALLBACK_MODELS:
        # Bei einer Ablehnung leitet die API automatisch an ein passendes Modell weiter
        kwargs["extra_headers"] = {"anthropic-beta": "server-side-fallback-2026-07-01"}
        kwargs["extra_body"] = {"fallbacks": "default"}
    for attempt in range(3):
        try:
            resp = await client.messages.create(**kwargs)
            break
        except anthropic.BadRequestError as e:
            # ältere Modelle kennen evtl. effort/fallbacks nicht -> ohne Extras nochmal
            if attempt == 0 and ("output_config" in kwargs or "extra_body" in kwargs):
                kwargs.pop("output_config", None); kwargs.pop("extra_body", None); kwargs.pop("extra_headers", None)
                continue
            raise ProviderError(f"Claude: {e.message}")
        except anthropic.AuthenticationError as e:
            raise ProviderError(f"Claude-Key ungültig: {e.message}", retryable=True)
        except anthropic.NotFoundError as e:
            raise ProviderError(f"Claude-Modell nicht gefunden: {e.message}", retryable=True)
        except anthropic.RateLimitError as e:
            raise ProviderError(f"Claude-Limit erreicht: {e.message}", retryable=True)
        except anthropic.APIStatusError as e:
            raise ProviderError(f"Claude {e.status_code}: {e.message}", retryable=True)
        except anthropic.APIConnectionError as e:
            raise ProviderError(f"Claude nicht erreichbar: {e}", retryable=True)
    text, thinking, calls = [], [], []
    for b in resp.content:
        if b.type == "text":
            text.append(b.text)
        elif b.type == "thinking":
            thinking.append(getattr(b, "thinking", "") or "")
        elif b.type == "tool_use":
            calls.append({"id": b.id, "name": b.name, "arguments": dict(b.input or {})})
    final = "\n".join(text).strip()
    if resp.stop_reason == "refusal":
        final = final or "(Claude hat diese Anfrage abgelehnt.)"
    raw = [b.model_dump(mode="json", exclude_none=True) for b in resp.content]
    u = resp.usage
    return Reply(text=final, tool_calls=calls, thinking="\n".join(thinking).strip(), raw=raw, model=resp.model or model,
                 usage={"in": u.input_tokens, "out": u.output_tokens}, stop=resp.stop_reason or "")


# ------------------------------------------------------------------ Öffentliche Funktionen
async def chat(ref: str, messages: list, tools: list | None = None, temperature: float | None = None,
               max_tokens: int | None = None) -> Reply:
    pname, model = split_ref(ref)
    conf = provider_conf(pname)
    max_tokens = max_tokens or settings.get("models.max_tokens", 8192)
    t0 = time.time()
    keys = conf["keys"] or [""]
    now = time.time()
    # Erst der zuletzt funktionierende Key, dann die anderen; pausierte Keys ganz hinten
    start = KEY_ACTIVE.get(pname, 0) % len(keys)
    order = [(start + i) % len(keys) for i in range(len(keys))]
    order = [i for i in order if KEY_COOLDOWN.get((pname, i), 0) <= now] + [i for i in order if KEY_COOLDOWN.get((pname, i), 0) > now]
    last_err = None
    for idx in order:
        c = {**conf, "key": keys[idx]}
        try:
            if c["kind"] == "anthropic":
                rep = await _anthropic_chat(c, model, messages, tools, max_tokens)
            else:
                rep = await _openai_chat(c, model, messages, tools, temperature, max_tokens)
            if KEY_ACTIVE.get(pname, 0) != idx and len(keys) > 1:
                from . import store
                store.log(f"{conf['label']}: arbeite jetzt mit Key Nr. {idx + 1}")
            KEY_ACTIVE[pname] = idx
            break
        except ProviderError as e:
            _record(ref, 0, 0, time.time() - t0, idx + 1, False, _err_kind(str(e)))
            pause = _limit_or_bad_key(str(e)) if len(keys) > 1 else 0
            if not pause:
                raise
            KEY_COOLDOWN[(pname, idx)] = time.time() + pause
            last_err = e
    else:
        raise last_err
    rep.model = ref
    _record(ref, rep.usage.get("in", 0), rep.usage.get("out", 0), time.time() - t0, idx + 1, True, "")
    return rep


def _err_kind(msg: str) -> str:
    m = msg.lower()
    if any(x in m for x in ("429", "rate", "quota", "limit", "too many", "402", "credit")):
        return "limit"
    if any(x in m for x in ("401", "403", "invalid", "unauthor", "api key")):
        return "key"
    if "timeout" in m or "timed out" in m:
        return "zeit"
    return "fehler"


def _record(ref, tin, tout, secs, key_no, ok, err):
    if not _usage_cb:
        return
    try:
        _usage_cb(ref, tin, tout, secs, key_no=key_no, ok=ok, err=err)
    except TypeError:
        if ok:
            _usage_cb(ref, tin, tout, secs)
    except Exception:
        swallowed()


_BILL: dict = {}


async def billing(pname: str) -> dict | None:
    """Echte Kontostände/Verbrauch direkt beim Anbieter (wo es das gibt). 5 Min. zwischengespeichert."""
    hit = _BILL.get(pname)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    conf = provider_conf(pname)
    keys = conf.get("keys") or []
    if not keys:
        return None
    out = None
    try:
        if pname == "openrouter":
            items = []
            for i, k in enumerate(keys):
                r = await http().get("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {k}"}, timeout=15)
                if r.status_code == 200:
                    d = r.json().get("data", {})
                    items.append({"key": i + 1, "used_usd": d.get("usage"), "limit_usd": d.get("limit"), "left_usd": d.get("limit_remaining"),
                                  "free_tier": d.get("is_free_tier"), "today_usd": d.get("usage_daily"), "month_usd": d.get("usage_monthly")})
            out = {"provider": pname, "label": "OpenRouter", "keys": items,
                   "hint": "Standard-Modelle (:free): je nach Konto 50–1000 Anfragen pro Tag."}
        elif pname == "deepseek":
            r = await http().get("https://api.deepseek.com/user/balance", headers={"Authorization": f"Bearer {keys[0]}"}, timeout=15)
            if r.status_code == 200:
                d = r.json()
                bi = (d.get("balance_infos") or [{}])[0]
                out = {"provider": pname, "label": "DeepSeek", "keys": [{"key": 1, "balance": bi.get("total_balance"), "currency": bi.get("currency")}]}
        elif pname == "moonshot":
            r = await http().get(conf["base_url"].rstrip("/") + "/users/me/balance", headers={"Authorization": f"Bearer {keys[0]}"}, timeout=15)
            if r.status_code == 200:
                d = r.json().get("data", {})
                out = {"provider": pname, "label": "Moonshot", "keys": [{"key": 1, "balance": d.get("available_balance"), "currency": "USD"}]}
    except Exception:
        out = None
    _BILL[pname] = (time.time(), out)
    return out


async def list_models(pname: str) -> list[str]:
    conf = provider_conf(pname)
    if conf["kind"] == "anthropic":
        client = _anthropic_client(conf["key"], conf.get("base_url"))
        return [m.id async for m in client.models.list()]
    headers = {"Authorization": f"Bearer {conf['key']}"} if conf.get("key") else {}
    r = await http().get(conf["base_url"].rstrip("/") + "/models", headers=headers)
    if r.status_code != 200:
        raise ProviderError(f"{r.status_code}: {r.text[:300]}")
    data = r.json()
    items = data.get("data", data if isinstance(data, list) else [])
    ids = []
    for it in items:
        mid = it.get("id") or it.get("name") if isinstance(it, dict) else str(it)
        if mid:
            ids.append(mid)
    return sorted(set(ids))


async def test(ref: str) -> dict:
    t0 = time.time()
    try:
        # Denkende Modelle brauchen Platz zum Nachdenken, sonst bleibt die Antwort leer
        rep = await chat(ref, [{"role": "user", "content": "Antworte nur mit dem Wort: OK"}], max_tokens=2000)
        if not rep.text.strip():
            return {"ok": False, "error": "Leere Antwort (Modell hat nur nachgedacht)", "seconds": round(time.time() - t0, 1)}
        return {"ok": True, "answer": rep.text[:200], "seconds": round(time.time() - t0, 1)}
    except Exception as e:
        return {"ok": False, "error": str(e)[:500]}


async def transcribe(audio: bytes, filename: str = "voice.ogg") -> str:
    """Sprache → Text: nimmt automatisch den besten verfügbaren Weg (siehe speech.py)."""
    from . import speech
    return await speech.transcribe(audio, filename)


# ------------------------------------------------------------------ JSON reparieren
def repair_json(s: str):
    """Versucht kaputtes JSON von schwachen Modellen zu retten."""
    if not isinstance(s, str):
        return s
    s = s.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    for candidate in (s, _fix(s)):
        try:
            return json.loads(candidate)
        except Exception:
            swallowed()
    # erstes {...} herausschneiden
    obj = extract_json_objects(s)
    return obj[0] if obj else None


def _fix(s: str) -> str:
    s = re.sub(r",\s*([}\]])", r"\1", s)  # Komma am Ende
    s = re.sub(r"(?<=[{,\s])'([^'\n]+?)'\s*:", r'"\1":', s)  # 'key':
    s = re.sub(r":\s*'([^'\n]*?)'(?=\s*[,}])", r': "\1"', s)  # : 'wert'
    s = s.replace("True", "true").replace("False", "false").replace("None", "null")
    if s.count("{") > s.count("}"):
        s += "}" * (s.count("{") - s.count("}"))
    return s


def extract_json_objects(text: str) -> list:
    out, depth, start, in_str, esc = [], 0, None, False, False
    for i, ch in enumerate(text or ""):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0 and start is not None:
                chunk = text[start:i + 1]
                for c in (chunk, _fix(chunk)):
                    try:
                        out.append(json.loads(c))
                        break
                    except Exception:
                        swallowed()
    return out
