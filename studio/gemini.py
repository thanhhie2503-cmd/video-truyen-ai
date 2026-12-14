"""Gọi Gemini API trực tiếp qua HTTP (không cần cài thư viện google-genai)."""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class DailyQuota(Exception):
    """Hết lượt dùng trong ngày của một model."""


def generate(model: str, body: dict, retries: int = 6) -> dict:
    headers = {"Content-Type": "application/json"}
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if key:
        headers["x-goog-api-key"] = key
    req = urllib.request.Request(f"{BASE}/{model}:generateContent",
                                 data=json.dumps(body).encode(), headers=headers)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")
            if e.code == 429 and "limit: 0" in msg:
                raise SystemExit(
                    f"Gói Gemini của bạn không cho dùng model {model} (giới hạn = 0). "
                    "Cần bật thanh toán (billing) trong Google AI Studio, hoặc dùng --image-provider manual."
                ) from e
            if e.code == 429 and "per day" in msg:
                raise DailyQuota(model)
            if e.code in (429, 500, 503) and attempt < retries - 1:
                wait = 20 * (attempt + 1)
                print(f"  Gemini bận/giới hạn ({e.code}), chờ {wait}s rồi thử lại...")
                time.sleep(wait)
                continue
            raise RuntimeError(f"Gemini lỗi {e.code}: {msg[:500]}") from e
    raise RuntimeError("Gemini không phản hồi")


def inline_bytes(resp: dict) -> tuple[bytes, str]:
    for cand in resp.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            data = part.get("inlineData")
            if data and data.get("data"):
                return base64.b64decode(data["data"]), data.get("mimeType", "")
    raise RuntimeError("Gemini không trả về dữ liệu (có thể nội dung bị từ chối): "
                       + json.dumps(resp)[:300])


def image(prompt: str, aspect: str, model: str, ref_png: bytes | None = None) -> bytes:
    parts: list[dict] = [{"text": prompt}]
    if ref_png:
        parts.append({"inlineData": {"mimeType": "image/png",
                                     "data": base64.b64encode(ref_png).decode()}})
    resp = generate(model, {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseModalities": ["IMAGE"],
                             "imageConfig": {"aspectRatio": aspect}},
    })
    return inline_bytes(resp)[0]


_EXHAUSTED: set[str] = set()  # model đã hết lượt trong lần chạy này

TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts",
              "gemini-3.1-flash-tts-preview", "gemini-3.8-flash-lite-tts",
              "gemini-2.5-pro-preview-tts"]


def tts(text: str, voice: str | dict[str, str], model: str = "", style: str = "") -> bytes:
    """Trả về file WAV. voice là tên giọng, hoặc {nhãn người nói: giọng} cho hội thoại 2 người.
    Hết lượt trong ngày ở model này thì tự chuyển sang model TTS khác."""
    prompt = f"{style}\n{text}" if style else text
    if isinstance(voice, dict):
        speech = {"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": [
            {"speaker": spk, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v}}}
            for spk, v in voice.items()]}}
    else:
        speech = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech}}
    models = [model] + [m for m in TTS_MODELS if m != model] if model else TTS_MODELS
    for m in models:
        if m in _EXHAUSTED:
            continue
        try:
            resp = generate(m, body)
            break
        except DailyQuota:
            _EXHAUSTED.add(m)
            print(f"  {m}: hết lượt hôm nay, thử model khác...")
    else:
        raise SystemExit("Đã hết lượt đọc giọng miễn phí hôm nay ở mọi model Gemini. "
                         "Thử lại ngày mai, bật thanh toán, hoặc dùng --voice-provider edge.")
    data, mime = inline_bytes(resp)
    if data[:4] != b"RIFF":  # PCM thô 24kHz -> bọc header WAV
        import io
        import wave
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(data)
        data = buf.getvalue()
    return data
