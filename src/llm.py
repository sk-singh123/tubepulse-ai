"""One small interface over Groq, Gemini, Ollama or no LLM at all.

Every call: versioned prompt file, timeout, retries with backoff, JSON output
checked against a schema, a disk cache keyed by the exact prompt, and one log
line with tokens, cost and latency. Callers must handle LLMUnavailable by
falling back to rules; the app never depends on an LLM to work.
"""

from __future__ import annotations
import hashlib
import json
import logging
import random
import re
import string
import time
from dataclasses import dataclass, field
from typing import Any
import httpx
import jsonschema
from src.config import DATA, ROOT, setting

logger = logging.getLogger("tubepulse.llm")
PROMPTS = ROOT / "prompts"
CACHE = DATA / "llm_cache"
CALL_LOG = DATA / "llm_calls.jsonl"

# USD per million tokens (input, output). Groq's rate for llama-3.1-8b-instant was
# $0.05 / $0.08 on several price trackers in 2026, but one October 2026 page listed it
# as enterprise-only, so check console.groq.com before trusting the cost column.
# Models not listed here log cost_usd = null unless LLM_PRICE_IN / LLM_PRICE_OUT are set.
PRICES = {"llama-3.1-8b-instant": (0.05, 0.08)}
# gemini-2.0-flash was switched off on 25 May 2026, so the default is a current Flash-Lite.
DEFAULT_MODELS = {
    "groq": "llama-3.1-8b-instant",
    "gemini": "gemini-3.5-flash-lite",
    "ollama": "llama3.1:8b",
}


class LLMUnavailable(Exception):
    """No provider configured, or the provider failed after retries."""


@dataclass
class LLMResult:
    data: dict
    provider: str
    model: str
    prompt_version: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    latency_ms: float = 0.0
    cached: bool = False
    extra: dict = field(default_factory=dict)


def load_prompt(name: str) -> tuple[str, string.Template]:
    """Prompts live in prompts/<name>_v<N>.md; the highest N wins unless LLM_PROMPT_<NAME> pins one."""
    pinned = setting("LLM_PROMPT_" + name.upper())
    files = sorted(PROMPTS.glob(f"{name}_v*.md"), key=lambda p: int(p.stem.rsplit("_v", 1)[1]))
    if not files:
        raise FileNotFoundError(f"No prompt file prompts/{name}_v*.md")
    path = next((p for p in files if p.stem == pinned), files[-1])
    return path.stem, string.Template(path.read_text(encoding="utf-8"))


EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s-]{8,}\d)(?!\d)")
URL = re.compile(r"https?://\S+")


def redact(text: str) -> str:
    """Strip contact details a commenter may have typed before text leaves the machine."""
    return PHONE.sub("[phone]", EMAIL.sub("[email]", URL.sub("[link]", text)))


class Provider:
    name = "none"

    def __init__(self, model: str = "", timeout: float = 20.0, retries: int = 2):
        self.model = model
        self.timeout = timeout
        self.retries = retries

    def _send(self, prompt: str) -> tuple[str, int, int]:
        raise LLMUnavailable("LLM_PROVIDER is none.")

    def complete_json(self, prompt_name: str, variables: dict, schema: dict) -> LLMResult:
        version, template = load_prompt(prompt_name)
        prompt = template.safe_substitute(variables)
        key = hashlib.sha256(f"{self.name}|{self.model}|{prompt}".encode()).hexdigest()
        cached = CACHE / f"{key}.json"
        if cached.exists():
            hit = json.loads(cached.read_text(encoding="utf-8"))
            result = LLMResult(hit, self.name, self.model, version, cached=True)
            self._log(result, "cache_hit")
            return result
        began = time.perf_counter()
        data: dict | None = None
        tokens_in = tokens_out = 0
        last_error = "no attempt"
        for attempt in range(self.retries + 1):
            try:
                text, tokens_in, tokens_out = self._send(prompt)
                parsed = json.loads(text)
                jsonschema.validate(parsed, schema)
                data = parsed
                break
            except LLMUnavailable:
                raise
            except (httpx.HTTPError, ValueError, KeyError, jsonschema.ValidationError) as exc:
                last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
                status = getattr(getattr(exc, "response", None), "status_code", None)
                # A 4xx other than 429 (bad key, bad model name) won't fix itself.
                if status and 400 <= status < 500 and status != 429:
                    break
                if attempt < self.retries:
                    time.sleep(min(8, 2**attempt) + random.random() / 2)
        if data is None:
            self._log(
                LLMResult({}, self.name, self.model, version, latency_ms=_ms(began)),
                "failed",
                error=last_error,
            )
            raise LLMUnavailable(f"{self.name} failed after retries ({last_error}).")
        result = LLMResult(
            data,
            self.name,
            self.model,
            version,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            cost_usd=cost(self.model, tokens_in, tokens_out),
            latency_ms=_ms(began),
        )
        CACHE.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self._log(result, "ok")
        return result

    def _log(self, r: LLMResult, outcome: str, error: str | None = None) -> None:
        entry: dict[str, Any] = {
            "event": "llm_call",
            "ts": time.time(),
            "outcome": outcome,
            "provider": r.provider,
            "model": r.model,
            "prompt_version": r.prompt_version,
            "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens,
            "cost_usd": r.cost_usd,
            "latency_ms": r.latency_ms,
        }
        if error:
            entry["error"] = error
        logger.info(json.dumps(entry))
        try:
            CALL_LOG.parent.mkdir(parents=True, exist_ok=True)
            with CALL_LOG.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError:
            pass  # read-only disk: the log line above is enough


def cost(model: str, tokens_in: int, tokens_out: int) -> float | None:
    price_in, price_out = PRICES.get(model, (None, None))
    if setting("LLM_PRICE_IN") and setting("LLM_PRICE_OUT"):
        price_in, price_out = float(setting("LLM_PRICE_IN")), float(setting("LLM_PRICE_OUT"))
    if price_in is None or price_out is None:
        return None
    return round((tokens_in * price_in + tokens_out * price_out) / 1e6, 6)


def _ms(began: float) -> float:
    return round((time.perf_counter() - began) * 1000, 1)


class GroqProvider(Provider):
    name = "groq"

    def _send(self, prompt: str) -> tuple[str, int, int]:
        r = httpx.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": "Bearer " + setting("GROQ_API_KEY")},
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "response_format": {"type": "json_object"},
            },
            timeout=self.timeout,
        )
        r.raise_for_status()
        body = r.json()
        usage = body.get("usage", {})
        return (
            body["choices"][0]["message"]["content"],
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
        )


class GeminiProvider(Provider):
    name = "gemini"

    def _send(self, prompt: str) -> tuple[str, int, int]:
        r = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            headers={"x-goog-api-key": setting("GEMINI_API_KEY")},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
            },
            timeout=self.timeout,
        )
        r.raise_for_status()
        body = r.json()
        usage = body.get("usageMetadata", {})
        return (
            body["candidates"][0]["content"]["parts"][0]["text"],
            usage.get("promptTokenCount", 0),
            usage.get("candidatesTokenCount", 0),
        )


class OllamaProvider(Provider):
    name = "ollama"

    def _send(self, prompt: str) -> tuple[str, int, int]:
        r = httpx.post(
            setting("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/chat",
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "format": "json",
                "stream": False,
                "options": {"temperature": 0},
            },
            timeout=max(self.timeout, 60),
        )
        r.raise_for_status()
        body = r.json()
        return (
            body["message"]["content"],
            body.get("prompt_eval_count", 0),
            body.get("eval_count", 0),
        )


def get_provider() -> Provider:
    """LLM_PROVIDER=groq|gemini|ollama|none. A provider without its key acts as none."""
    name = setting("LLM_PROVIDER", "none").lower()
    model = setting("LLM_MODEL") or DEFAULT_MODELS.get(name, "")
    timeout = float(setting("LLM_TIMEOUT_SECONDS", "20"))
    if name == "groq" and setting("GROQ_API_KEY"):
        return GroqProvider(model, timeout)
    if name == "gemini" and setting("GEMINI_API_KEY"):
        return GeminiProvider(model, timeout)
    if name == "ollama":
        return OllamaProvider(model, timeout)
    return Provider()
