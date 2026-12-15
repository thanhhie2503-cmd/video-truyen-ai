"""Tạo ảnh cho từng cảnh.

provider:
  drawn        - tự vẽ tranh hoạt hình bằng code (miễn phí, nhân vật giống hệt nhau mọi cảnh);
                 mỗi cảnh cần trường "draw" (xem studio/drawn.py)
  placeholder  - ảnh tạm có chữ mô tả, để thử dựng video ngay (không cần khóa API)
  manual       - xuất file prompts.txt; bạn tự tạo ảnh bằng ChatGPT/Gemini/Midjourney...
                 rồi lưu vào images/scene_001.png, scene_002.png ...
  openai       - gpt-image-1 (cần OPENAI_API_KEY)
  gemini       - Gemini image (cần GEMINI_API_KEY và tài khoản đã bật thanh toán)
Nếu có ảnh nhân vật mẫu (character_reference) thì openai/gemini sẽ dùng nó để giữ nhân vật giống nhau.
"""
from __future__ import annotations

import base64
import hashlib
import io
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .util import ROOT, find_font, scene_name


def full_prompt(scene: dict, channel: dict, story: dict | None = None) -> str:
    chars = {**channel["characters"], **((story or {}).get("characters") or {})}
    cast = [f"{n}: {chars[n]}" for n in scene.get("characters", []) if n in chars]
    parts = [scene["image_prompt"]]
    if cast:
        parts.append("Characters (keep exactly this look): " + " | ".join(cast))
    v = channel.get("video", {})
    orient = ("vertical 9:16 portrait composition, subject centered"
              if v.get("height", 0) > v.get("width", 1) else "wide 16:9 composition")
    style = (story or {}).get("art_style") or channel["art_style"]
    parts.append("Style: " + style + ", " + orient)
    return "\n".join(parts)


def existing_image(img_dir: Path, i: int) -> Path | None:
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        p = img_dir / f"{scene_name(i)}{ext}"
        if p.exists():
            return p
    return None


# ---------- providers ----------

def _placeholder(prompt: str, i: int, size: tuple[int, int]) -> Image.Image:
    w, h = size
    hue = int(hashlib.md5(prompt.encode()).hexdigest()[:6], 16)
    c1 = ((hue >> 16) % 120 + 80, (hue >> 8) % 120 + 100, hue % 120 + 90)
    img = Image.new("RGB", size, c1)
    d = ImageDraw.Draw(img)
    for y in range(h):  # gradient nhẹ
        k = y / h
        d.line([(0, y), (w, y)], fill=tuple(int(c * (1 - 0.35 * k)) for c in c1))
    font = ImageFont.truetype(find_font(), 44)
    small = ImageFont.truetype(find_font(), 30)
    d.text((w * 0.1, h * 0.3), f"CẢNH {i}", font=font, fill="white")
    body = textwrap.fill(prompt.split("\n")[0], 70)
    d.multiline_text((w * 0.1, h * 0.3 + 80), body, font=small, fill="white", spacing=10)
    return img


def _aspect(size: tuple[int, int]) -> str:
    w, h = size
    return "9:16" if h > w else ("1:1" if h == w else "16:9")


def _gemini(prompt: str, ref: Path | None, size: tuple[int, int], model: str) -> Image.Image:
    from .gemini import image
    data = image(prompt, _aspect(size), model, ref.read_bytes() if ref else None)
    return Image.open(io.BytesIO(data))


def _openai(prompt: str, ref: Path | None, size: tuple[int, int]) -> Image.Image:
    from openai import OpenAI
    client = OpenAI()
    dim = "1024x1536" if size[1] > size[0] else "1536x1024"
    if ref:
        with open(ref, "rb") as f:
            r = client.images.edit(model="gpt-image-1", image=[f], prompt=prompt, size=dim)
    else:
        r = client.images.generate(model="gpt-image-1", prompt=prompt, size=dim)
    return Image.open(io.BytesIO(base64.b64decode(r.data[0].b64_json)))


# ---------- main ----------

def make_images(proj: Path, story: dict, channel: dict, provider: str | None = None,
                only_missing: bool = True) -> None:
    provider = provider or channel["image"]["provider"]
    img_dir = proj / "images"
    img_dir.mkdir(exist_ok=True)
    size = (channel["video"]["width"], channel["video"]["height"])

    ref = channel["image"].get("character_reference") or ""
    ref_path = (ROOT / ref) if ref else None
    if ref_path and not ref_path.exists():
        ref_path = None

    # luôn xuất file prompt để có thể tạo ảnh thủ công
    lines = []
    for i, sc in enumerate(story["scenes"], 1):
        lines.append(f"===== {scene_name(i)}.png =====\n{full_prompt(sc, channel, story)}\n")
    (proj / "prompts.txt").write_text("\n".join(lines), encoding="utf-8")

    if provider == "drawn":
        from .drawn import make_drawn
        make_drawn(proj, story, channel, only_missing, existing_image)
        return

    if provider == "manual":
        missing = [i for i in range(1, len(story["scenes"]) + 1) if not existing_image(img_dir, i)]
        print(f"Đã ghi {proj/'prompts.txt'}. Còn thiếu {len(missing)} ảnh trong {img_dir}.")
        if missing:
            print("Thiếu:", ", ".join(scene_name(i) for i in missing[:20]),
                  "..." if len(missing) > 20 else "")
        return

    for i, sc in enumerate(story["scenes"], 1):
        if only_missing and existing_image(img_dir, i):
            continue
        prompt = full_prompt(sc, channel, story)
        print(f"[{i}/{len(story['scenes'])}] tạo ảnh ({provider})...")
        if provider == "placeholder":
            img = _placeholder(sc["image_prompt"], i, size)
        elif provider == "openai":
            img = _openai(prompt, ref_path, size)
        elif provider == "gemini":
            img = _gemini(prompt, ref_path, size,
                          channel["image"].get("gemini_model", "gemini-3.1-flash-image"))
        else:
            raise SystemExit(f"provider ảnh không hợp lệ: {provider}")
        img.convert("RGB").save(img_dir / f"{scene_name(i)}.png")
    print(f"Xong ảnh: {img_dir}")
