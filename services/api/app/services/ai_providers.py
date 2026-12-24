from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import httpx

from app.core.security import decrypt_secret
from app.models.entities import AIProvider


DEFAULT_BASE_URLS = {
    "gemini": "https://generativelanguage.googleapis.com",
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://127.0.0.1:11434",
    "comfyui": "http://127.0.0.1:8188",
}


def _normalize_base_url(key: str, raw_url: str | None) -> str:
    url = (raw_url or "").strip().rstrip("/")
    if not url:
        return DEFAULT_BASE_URLS.get(key, "")
    if not url.startswith(("http://", "https://")):
        scheme = "http://" if url.startswith(("127.0.0.1", "localhost")) else "https://"
        url = f"{scheme}{url}"
    if key == "gemini":
        url = re.sub(r"/v1beta(?:/models.*)?$", "", url)
    return url


def _get_api_key(provider: AIProvider) -> str | None:
    if not provider.encrypted_secret:
        return None
    return decrypt_secret(provider.encrypted_secret)


async def test_provider_connection(provider: AIProvider) -> tuple[bool, str]:
    key = provider.provider_key
    api_key = _get_api_key(provider)
    base_url = _normalize_base_url(key, provider.base_url)

    if key == "edge_tts":
        try:
            import edge_tts  # noqa: F401
            return True, "Edge TTS is installed and ready (free, no API key required)."
        except ImportError:
            return False, "edge-tts package is not installed on the backend."

    if key in {"openai", "gemini", "groq", "openrouter"} and not api_key:
        return False, "API key is not configured."

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            if key == "gemini":
                url = f"{base_url or 'https://generativelanguage.googleapis.com'}/v1beta/models"
                res = await client.get(url, params={"key": api_key})
                if res.status_code == 200:
                    count = len(res.json().get("models", []))
                    return True, f"Connected to Google Gemini ({count} models available)."
                return False, f"Gemini returned HTTP {res.status_code}: {res.text[:200]}"

            if key in {"openai", "groq", "openrouter"}:
                url = f"{base_url}/models"
                res = await client.get(url, headers={"Authorization": f"Bearer {api_key}"})
                if res.status_code == 200:
                    return True, f"Connected to {provider.display_name} successfully."
                return False, f"{provider.display_name} returned HTTP {res.status_code}: {res.text[:200]}"

            if key == "ollama":
                url = f"{base_url or 'http://127.0.0.1:11434'}/api/tags"
                res = await client.get(url)
                if res.status_code == 200:
                    models = [m.get("name") for m in res.json().get("models", [])]
                    return True, f"Connected to local Ollama ({len(models)} models installed)."
                return False, f"Ollama returned HTTP {res.status_code}."

            if key == "comfyui":
                url = f"{base_url or 'http://127.0.0.1:8188'}/system_stats"
                res = await client.get(url)
                if res.status_code == 200:
                    return True, "Connected to local ComfyUI."
                return False, f"ComfyUI returned HTTP {res.status_code}."

    except httpx.ConnectError:
        return False, f"Could not connect to {provider.display_name} ({base_url}). Is the service running?"
    except Exception as exc:
        return False, f"Connection error: {exc}"

    return False, f"Unsupported provider: {key}"


async def translate_with_provider(
    provider: AIProvider,
    text: str,
    source_language: str,
    target_language: str,
    glossary: str | None = None,
) -> tuple[str, str]:
    """Translate text using the configured AI provider. Returns (translated_text, model_used)."""
    key = provider.provider_key
    api_key = _get_api_key(provider)
    base_url = _normalize_base_url(key, provider.base_url)
    model = provider.default_model

    glossary_block = (
        f"\nApply this custom glossary strictly where terms appear:\n{glossary.strip()}\n"
        if glossary and glossary.strip()
        else ""
    )

    system_prompt = (
        "You are an expert audiovisual translator for video dubbing and subtitles. "
        "Translate the user's text naturally and concisely, preserving speaker tone, "
        "cultural nuance, and any SRT/VTT timestamps or numbering exactly as formatted. "
        "Return ONLY the translated output with no extra commentary."
        f"{glossary_block}"
    )
    user_prompt = (
        f"Source language: {source_language}\n"
        f"Target language: {target_language}\n\n"
        f"Text to translate:\n{text}"
    )

    async with httpx.AsyncClient(timeout=60.0) as client:
        if key == "gemini":
            if not api_key:
                raise ValueError("Google Gemini API key is missing.")
            model_name = model or "gemini-2.5-flash"
            url = (
                f"{base_url or 'https://generativelanguage.googleapis.com'}"
                f"/v1beta/models/{model_name}:generateContent"
            )
            res = await client.post(
                url,
                params={"key": api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": 0.3},
                },
            )
            if res.status_code != 200:
                raise RuntimeError(f"Gemini error ({res.status_code}): {res.text[:300]}")
            data = res.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise RuntimeError("Gemini returned no translation candidates.")
            parts = candidates[0].get("content", {}).get("parts", [])
            translated = "".join(p.get("text", "") for p in parts).strip()
            return translated, model_name

        if key in {"openai", "groq", "openrouter"}:
            if not api_key:
                raise ValueError(f"{provider.display_name} API key is missing.")
            model_name = model or (
                "gpt-4o-mini" if key == "openai" else "llama-3.3-70b-versatile"
            )
            res = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model_name,
                    "temperature": 0.3,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            if res.status_code != 200:
                raise RuntimeError(f"{provider.display_name} error ({res.status_code}): {res.text[:300]}")
            data = res.json()
            translated = data["choices"][0]["message"]["content"].strip()
            return translated, model_name

        if key == "ollama":
            model_name = model or "llama3.2"
            res = await client.post(
                f"{base_url or 'http://127.0.0.1:11434'}/api/chat",
                json={
                    "model": model_name,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            if res.status_code != 200:
                raise RuntimeError(f"Ollama error ({res.status_code}): {res.text[:300]}")
            translated = res.json()["message"]["content"].strip()
            return translated, model_name

    raise ValueError(f"Provider '{key}' does not support text translation.")


async def transcribe_audio_with_provider(
    provider: AIProvider,
    audio_path: Path,
    source_language: str = "auto",
) -> tuple[list[dict], str]:
    """Transcribe an audio file into timestamped segments [{start, end, text}]."""
    key = provider.provider_key
    api_key = _get_api_key(provider)
    base_url = _normalize_base_url(key, provider.base_url)

    if not api_key:
        raise ValueError(f"{provider.display_name} API key is required for transcription.")

    async with httpx.AsyncClient(timeout=120.0) as client:
        if key == "gemini":
            model_name = provider.default_model or "gemini-2.5-flash"
            audio_b64 = base64.b64encode(audio_path.read_bytes()).decode("ascii")
            mime = "audio/mpeg" if audio_path.suffix.lower() == ".mp3" else "audio/wav"
            lang_hint = f"The spoken language is {source_language}." if source_language != "auto" else "Detect the spoken language automatically."
            prompt = (
                f"Transcribe all spoken dialogue in this audio accurately. {lang_hint} "
                "Return ONLY a valid JSON array of objects with keys: "
                '"start" (seconds as float), "end" (seconds as float), "text" (string). '
                "Do not include markdown code fences."
            )
            url = (
                f"{base_url or 'https://generativelanguage.googleapis.com'}"
                f"/v1beta/models/{model_name}:generateContent"
            )
            res = await client.post(
                url,
                params={"key": api_key},
                json={
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {"text": prompt},
                                {"inlineData": {"mimeType": mime, "data": audio_b64}},
                            ],
                        }
                    ],
                    "generationConfig": {"temperature": 0.1},
                },
            )
            if res.status_code != 200:
                raise RuntimeError(f"Gemini transcription error ({res.status_code}): {res.text[:300]}")
            parts = res.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            raw_text = "".join(p.get("text", "") for p in parts).strip()
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE | re.DOTALL).strip()
            parsed = json.loads(raw_text)
            segments = [
                {
                    "start": float(seg.get("start", 0.0)),
                    "end": float(seg.get("end", 0.0)),
                    "text": str(seg.get("text", "")).strip(),
                }
                for seg in parsed
                if str(seg.get("text", "")).strip()
            ]
            return segments, model_name

        if key in {"groq", "openai"}:
            model_name = "whisper-large-v3-turbo" if key == "groq" else "whisper-1"
            url = f"{base_url}/audio/transcriptions"
            data = {"model": model_name, "response_format": "verbose_json"}
            if source_language != "auto":
                data["language"] = source_language
            with audio_path.open("rb") as f:
                res = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {api_key}"},
                    data=data,
                    files={"file": (audio_path.name, f, "audio/mpeg")},
                )
            if res.status_code != 200:
                raise RuntimeError(f"{provider.display_name} transcription error ({res.status_code}): {res.text[:300]}")
            body = res.json()
            segs = body.get("segments") or []
            if not segs and body.get("text"):
                return [{"start": 0.0, "end": 5.0, "text": body["text"].strip()}], model_name
            return [
                {
                    "start": round(float(s.get("start", 0.0)), 2),
                    "end": round(float(s.get("end", 0.0)), 2),
                    "text": str(s.get("text", "")).strip(),
                }
                for s in segs
                if str(s.get("text", "")).strip()
            ], model_name

    raise ValueError(f"Provider '{key}' does not support audio transcription.")


async def generate_json_with_provider(
    provider: AIProvider,
    system_prompt: str,
    user_prompt: str,
) -> tuple[dict | list, str]:
    """Call an LLM provider and parse JSON output."""
    key = provider.provider_key
    api_key = _get_api_key(provider)
    base_url = _normalize_base_url(key, provider.base_url)
    model = provider.default_model

    async with httpx.AsyncClient(timeout=60.0) as client:
        if key == "gemini":
            if not api_key:
                raise ValueError("Google Gemini API key is missing.")
            model_name = model or "gemini-2.5-flash"
            url = (
                f"{base_url or 'https://generativelanguage.googleapis.com'}"
                f"/v1beta/models/{model_name}:generateContent"
            )
            res = await client.post(
                url,
                params={"key": api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
                },
            )
            if res.status_code != 200:
                raise RuntimeError(f"Gemini error ({res.status_code}): {res.text[:300]}")
            parts = res.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            raw = "".join(p.get("text", "") for p in parts).strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
            return json.loads(raw), model_name

        if key in {"openai", "groq", "openrouter"}:
            if not api_key:
                raise ValueError(f"{provider.display_name} API key is missing.")
            model_name = model or ("gpt-4o-mini" if key == "openai" else "llama-3.3-70b-versatile")
            res = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model_name,
                    "temperature": 0.4,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            if res.status_code != 200:
                raise RuntimeError(f"{provider.display_name} error ({res.status_code}): {res.text[:300]}")
            raw = res.json()["choices"][0]["message"]["content"].strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
            return json.loads(raw), model_name

        if key == "ollama":
            model_name = model or "llama3.2"
            res = await client.post(
                f"{base_url or 'http://127.0.0.1:11434'}/api/chat",
                json={
                    "model": model_name,
                    "stream": False,
                    "format": "json",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            if res.status_code != 200:
                raise RuntimeError(f"Ollama error ({res.status_code}): {res.text[:300]}")
            raw = res.json()["message"]["content"].strip()
            return json.loads(raw), model_name

    raise ValueError(f"Provider '{key}' does not support JSON generation.")
