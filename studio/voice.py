"""Đọc lời kể thành giọng nói cho từng cảnh.

provider:
  edge    - Microsoft Edge TTS, miễn phí, giọng Việt tự nhiên (cần internet)
  silent  - không đọc, tạo khoảng lặng theo độ dài câu (để thử nhanh)
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from .util import run, scene_name


def _silent(text: str, out: Path) -> None:
    seconds = max(2.0, len(text) / 15)  # ~15 ký tự/giây ~ tốc độ đọc
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
         "-t", f"{seconds:.2f}", "-q:a", "9", "-acodec", "libmp3lame", str(out)])


async def _edge(text: str, out: Path, voice: str, rate: str) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(out))


def make_voice(proj: Path, story: dict, channel: dict, provider: str | None = None,
               only_missing: bool = True) -> None:
    cfg = channel["voice"]
    provider = provider or cfg["provider"]
    audio_dir = proj / "audio"
    audio_dir.mkdir(exist_ok=True)
    for i, sc in enumerate(story["scenes"], 1):
        out = audio_dir / f"{scene_name(i)}.mp3"
        if only_missing and out.exists():
            continue
        print(f"[{i}/{len(story['scenes'])}] giọng đọc ({provider})...")
        if provider == "silent":
            _silent(sc["narration"], out)
        elif provider == "edge":
            try:
                import edge_tts  # noqa: F401
            except ImportError as e:
                raise SystemExit("Chưa cài edge-tts: pip install edge-tts") from e
            asyncio.run(_edge(sc["narration"], out, cfg["name"], cfg.get("rate", "+0%")))
        else:
            raise SystemExit(f"provider giọng không hợp lệ: {provider}")
    print(f"Xong giọng đọc: {audio_dir}")
