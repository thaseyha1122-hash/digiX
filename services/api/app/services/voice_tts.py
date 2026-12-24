from __future__ import annotations

from pathlib import Path

import edge_tts

DEFAULT_VOICES = [
    {"short_name": "km-KH-SreymomNeural", "locale": "km-KH", "gender": "Female", "label": "Khmer — Sreymom (Female)"},
    {"short_name": "km-KH-PisethNeural", "locale": "km-KH", "gender": "Male", "label": "Khmer — Piseth (Male)"},
    {"short_name": "en-US-JennyNeural", "locale": "en-US", "gender": "Female", "label": "English (US) — Jenny (Female)"},
    {"short_name": "en-US-GuyNeural", "locale": "en-US", "gender": "Male", "label": "English (US) — Guy (Male)"},
    {"short_name": "en-US-AriaNeural", "locale": "en-US", "gender": "Female", "label": "English (US) — Aria (Female)"},
    {"short_name": "zh-CN-XiaoxiaoNeural", "locale": "zh-CN", "gender": "Female", "label": "Chinese — Xiaoxiao (Female)"},
    {"short_name": "zh-CN-YunxiNeural", "locale": "zh-CN", "gender": "Male", "label": "Chinese — Yunxi (Male)"},
    {"short_name": "th-TH-PremwadeeNeural", "locale": "th-TH", "gender": "Female", "label": "Thai — Premwadee (Female)"},
    {"short_name": "vi-VN-HoaiMyNeural", "locale": "vi-VN", "gender": "Female", "label": "Vietnamese — HoaiMy (Female)"},
    {"short_name": "ja-JP-NanamiNeural", "locale": "ja-JP", "gender": "Female", "label": "Japanese — Nanami (Female)"},
    {"short_name": "ko-KR-SunHiNeural", "locale": "ko-KR", "gender": "Female", "label": "Korean — SunHi (Female)"},
    {"short_name": "fr-FR-DeniseNeural", "locale": "fr-FR", "gender": "Female", "label": "French — Denise (Female)"},
]


async def synthesize_speech(
    text: str,
    voice: str,
    output_path: Path,
    rate: str = "+0%",
    pitch: str = "+0Hz",
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(output_path))
