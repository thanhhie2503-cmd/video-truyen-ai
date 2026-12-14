"""Viết kịch bản (câu chuyện + danh sách cảnh) bằng Claude.

Không có khóa API? Dùng prompts/viet_kich_ban.md: dán vào claude.ai, nhận về JSON,
lưu vào stories/<ten>.json là chạy được.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .util import ROOT, load_channel, save_json, slugify

STORY_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "narration": {"type": "string"},
                    "image_prompt": {"type": "string"},
                    "characters": {"type": "array", "items": {"type": "string"}},
                    "overlay_label": {"type": "string"},
                    "overlay_value": {"type": "string"},
                },
                "required": ["narration", "image_prompt", "characters",
                             "overlay_label", "overlay_value"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "summary", "scenes"],
    "additionalProperties": False,
}


def build_prompt(topic: str, n_scenes: int, channel: dict) -> str:
    cast = "\n".join(f"- {name}: {desc}" for name, desc in channel["characters"].items())
    template = (ROOT / "prompts" / "viet_kich_ban.md").read_text(encoding="utf-8")
    return (template
            .replace("{{CHU_DE}}", topic)
            .replace("{{SO_CANH}}", str(n_scenes))
            .replace("{{NHAN_VAT}}", cast))


def generate_story(topic: str, n_scenes: int = 60, out: Path | None = None) -> Path:
    try:
        import anthropic
    except ImportError as e:
        raise SystemExit("Chưa cài thư viện anthropic: pip install anthropic") from e
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        print("Lưu ý: chưa thấy ANTHROPIC_API_KEY trong .env, thử dùng thông tin đăng nhập khác...")

    channel = load_channel()
    client = anthropic.Anthropic()
    print(f"Đang viết kịch bản {n_scenes} cảnh cho chủ đề: {topic}")

    with client.beta.messages.stream(
        model="claude-opus-5-5",
        max_tokens=64000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={
            "effort": "high",
            "format": {"type": "json_schema", "schema": STORY_SCHEMA},
        },
        messages=[{"role": "user", "content": build_prompt(topic, n_scenes, channel)}],
    ) as stream:
        response = stream.get_final_message()

    if response.stop_reason == "refusal":
        raise SystemExit("Claude từ chối chủ đề này. Hãy thử chủ đề khác.")
    if response.stop_reason == "max_tokens":
        raise SystemExit("Kịch bản quá dài, bị cắt. Hãy giảm số cảnh (--scenes).")

    text = next(b.text for b in response.content if b.type == "text")
    data = json.loads(text)
    data["topic"] = topic

    out = out or ROOT / "stories" / f"{slugify(data['title'])}.json"
    save_json(out, data)
    print(f"Đã lưu kịch bản: {out}  ({len(data['scenes'])} cảnh)")
    return out
