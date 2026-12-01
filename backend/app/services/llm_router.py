from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional

import httpx

from ..config import runtime_llm_config

logger = logging.getLogger(__name__)


def _extract_json_block(text: str) -> Any:
    """Extract JSON object or array from an LLM response string."""
    text = text.strip()
    # Strip markdown code fences if present
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try locating outermost { ... } or [ ... ]
    obj_start = text.find("{")
    arr_start = text.find("[")
    candidates = []
    if obj_start != -1:
        obj_end = text.rfind("}")
        if obj_end > obj_start:
            candidates.append(text[obj_start : obj_end + 1])
    if arr_start != -1:
        arr_end = text.rfind("]")
        if arr_end > arr_start:
            candidates.append(text[arr_start : arr_end + 1])

    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    raise ValueError("Could not parse JSON from LLM output")


class FreeLLMRouter:
    """Routes prompts across genuinely free-tier / local open-source LLM providers."""

    def active_provider_info(self) -> dict[str, Any]:
        pref = runtime_llm_config.get("llm_provider", "auto")
        has_gemini = bool(runtime_llm_config.get("gemini_api_key", "").strip())
        has_groq = bool(runtime_llm_config.get("groq_api_key", "").strip())
        has_openrouter = bool(runtime_llm_config.get("openrouter_api_key", "").strip())
        ollama_url = runtime_llm_config.get("ollama_base_url", "http://localhost:11434").strip()

        resolved = "deterministic_fallback"
        if pref == "gemini" and has_gemini:
            resolved = f"gemini:{runtime_llm_config.get('gemini_model', 'gemini-2.5-flash')}"
        elif pref == "groq" and has_groq:
            resolved = f"groq:{runtime_llm_config.get('groq_model', 'llama-3.3-70b-versatile')}"
        elif pref == "openrouter" and has_openrouter:
            resolved = f"openrouter:{runtime_llm_config.get('openrouter_model', 'meta-llama/llama-3.3-70b-instruct:free')}"
        elif pref == "ollama":
            resolved = f"ollama:{runtime_llm_config.get('ollama_model', 'llama3.1:8b')}"
        elif pref == "auto":
            if has_gemini:
                resolved = f"gemini:{runtime_llm_config.get('gemini_model', 'gemini-2.5-flash')}"
            elif has_groq:
                resolved = f"groq:{runtime_llm_config.get('groq_model', 'llama-3.3-70b-versatile')}"
            elif has_openrouter:
                resolved = f"openrouter:{runtime_llm_config.get('openrouter_model', 'meta-llama/llama-3.3-70b-instruct:free')}"

        return {
            "configured_preference": pref,
            "resolved_primary": resolved,
            "providers_configured": {
                "gemini": has_gemini,
                "groq": has_groq,
                "openrouter": has_openrouter,
                "ollama_url": ollama_url,
            },
        }

    def _provider_order(self) -> list[str]:
        pref = (runtime_llm_config.get("llm_provider") or "auto").lower()
        if pref == "fallback":
            return []
        if pref in {"gemini", "groq", "openrouter", "ollama"}:
            return [pref]
        return ["gemini", "groq", "openrouter", "ollama"]

    async def _call_gemini(self, system_prompt: str, user_prompt: str, expect_json: bool) -> str:
        api_key = runtime_llm_config.get("gemini_api_key", "").strip()
        if not api_key:
            raise RuntimeError("Gemini API key not configured")
        model = runtime_llm_config.get("gemini_model", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        generation_config: dict[str, Any] = {"temperature": 0.25}
        if expect_json:
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, params={"key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError(f"Gemini returned empty candidates: {data}")
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts)

    async def _call_openai_compat(
        self,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        expect_json: bool,
        extra_headers: Optional[dict[str, str]] = None,
    ) -> str:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        if extra_headers:
            headers.update(extra_headers)
        payload: dict[str, Any] = {
            "model": model,
            "temperature": 0.25,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if expect_json:
            payload["response_format"] = {"type": "json_object"}
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(f"{base_url.rstrip('/')}/chat/completions", headers=headers, json=payload)
            if resp.status_code == 400 and expect_json:
                # Some free models reject response_format=json_object
                payload.pop("response_format", None)
                resp = await client.post(f"{base_url.rstrip('/')}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]

    async def _call_ollama(self, system_prompt: str, user_prompt: str, expect_json: bool) -> str:
        base_url = runtime_llm_config.get("ollama_base_url", "http://localhost:11434").strip()
        model = runtime_llm_config.get("ollama_model", "llama3.1:8b").strip() or "llama3.1:8b"
        payload: dict[str, Any] = {
            "model": model,
            "stream": False,
            "options": {"temperature": 0.25},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if expect_json:
            payload["format"] = "json"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{base_url.rstrip('/')}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["message"]["content"]

    async def complete_json(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[Optional[Any], str]:
        """Try configured free LLM providers and parse JSON; return (None, 'deterministic_fallback') if unavailable."""
        for provider in self._provider_order():
            try:
                if provider == "gemini":
                    if not runtime_llm_config.get("gemini_api_key", "").strip():
                        continue
                    raw = await self._call_gemini(system_prompt, user_prompt, expect_json=True)
                    return _extract_json_block(raw), f"gemini:{runtime_llm_config.get('gemini_model', 'gemini-2.5-flash')}"
                elif provider == "groq":
                    key = runtime_llm_config.get("groq_api_key", "").strip()
                    if not key:
                        continue
                    model = runtime_llm_config.get("groq_model", "llama-3.3-70b-versatile")
                    raw = await self._call_openai_compat(
                        "https://api.groq.com/openai/v1", key, model, system_prompt, user_prompt, expect_json=True
                    )
                    return _extract_json_block(raw), f"groq:{model}"
                elif provider == "openrouter":
                    key = runtime_llm_config.get("openrouter_api_key", "").strip()
                    if not key:
                        continue
                    model = runtime_llm_config.get("openrouter_model", "meta-llama/llama-3.3-70b-instruct:free")
                    raw = await self._call_openai_compat(
                        "https://openrouter.ai/api/v1",
                        key,
                        model,
                        system_prompt,
                        user_prompt,
                        expect_json=True,
                        extra_headers={"HTTP-Referer": "https://signal-stack.local", "X-Title": "Signal Stack"},
                    )
                    return _extract_json_block(raw), f"openrouter:{model}"
                elif provider == "ollama":
                    raw = await self._call_ollama(system_prompt, user_prompt, expect_json=True)
                    return _extract_json_block(raw), f"ollama:{runtime_llm_config.get('ollama_model', 'llama3.1:8b')}"
            except Exception as exc:
                logger.warning("LLM provider %s failed (%s); trying next provider.", provider, exc)
                continue

        return None, "deterministic_fallback"

    async def test_connection(self, provider: Optional[str] = None) -> dict[str, Any]:
        target = provider or runtime_llm_config.get("llm_provider", "auto")
        if target == "auto":
            for p in ["gemini", "groq", "openrouter", "ollama"]:
                res = await self.test_connection(p)
                if res["ok"]:
                    return res
            return {
                "ok": False,
                "provider": "deterministic_fallback",
                "message": "No external free-tier LLM key or local Ollama server responded. Deterministic NLP fallback remains active.",
            }

        try:
            if target == "gemini":
                raw = await self._call_gemini("Reply with valid JSON only.", 'Return {"status":"ok"}', expect_json=True)
                return {"ok": True, "provider": f"gemini:{runtime_llm_config.get('gemini_model')}", "message": f"Connected: {raw[:120]}"}
            if target == "groq":
                key = runtime_llm_config.get("groq_api_key", "").strip()
                raw = await self._call_openai_compat(
                    "https://api.groq.com/openai/v1",
                    key,
                    runtime_llm_config.get("groq_model", "llama-3.3-70b-versatile"),
                    "Reply with valid JSON only.",
                    'Return {"status":"ok"}',
                    expect_json=True,
                )
                return {"ok": True, "provider": f"groq:{runtime_llm_config.get('groq_model')}", "message": f"Connected: {raw[:120]}"}
            if target == "openrouter":
                key = runtime_llm_config.get("openrouter_api_key", "").strip()
                raw = await self._call_openai_compat(
                    "https://openrouter.ai/api/v1",
                    key,
                    runtime_llm_config.get("openrouter_model", "meta-llama/llama-3.3-70b-instruct:free"),
                    "Reply with valid JSON only.",
                    'Return {"status":"ok"}',
                    expect_json=True,
                )
                return {"ok": True, "provider": f"openrouter:{runtime_llm_config.get('openrouter_model')}", "message": f"Connected: {raw[:120]}"}
            if target == "ollama":
                raw = await self._call_ollama("Reply with valid JSON only.", 'Return {"status":"ok"}', expect_json=True)
                return {"ok": True, "provider": f"ollama:{runtime_llm_config.get('ollama_model')}", "message": f"Connected: {raw[:120]}"}
        except Exception as exc:
            return {"ok": False, "provider": target, "message": str(exc)}

        return {"ok": False, "provider": target, "message": "Unknown provider"}


llm_router = FreeLLMRouter()
