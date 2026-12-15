"""Ghép ảnh + giọng đọc + phụ đề + ô số tiền thành video hoàn chỉnh."""
from __future__ import annotations

import math
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .images import existing_image
from .util import find_font, media_duration, run, scene_name


# ---------- phụ đề ----------

def split_chunks(text: str, max_chars: int) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text.strip()) if s.strip()]
    chunks: list[str] = []
    for s in sentences:
        if len(s) <= max_chars:
            chunks.append(s)
            continue
        cur = ""
        for part in re.split(r"(?<=[,;:])\s+", s):
            if len(part) > max_chars:  # câu quá dài không có dấu phẩy -> cắt theo từ
                for word in part.split():
                    if cur and len(cur) + len(word) + 1 > max_chars:
                        chunks.append(cur)
                        cur = word
                    else:
                        cur = f"{cur} {word}".strip()
            elif cur and len(cur) + len(part) + 1 > max_chars:
                chunks.append(cur)
                cur = part
            else:
                cur = f"{cur} {part}".strip()
        if cur:
            chunks.append(cur)
    return chunks or [text]


def wrap_px(text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if font.getlength(trial) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_subtitle(text: str, size: tuple[int, int], cfg: dict, font_path: str) -> Image.Image:
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    scale = min(w, h) / 1080
    size_px = int(cfg["size"] * scale)
    font = ImageFont.truetype(font_path, size_px)
    lines = wrap_px(text, font, int(w * 0.86))
    line_h = int(size_px * 1.25)
    # khung dọc: đặt phụ đề cao hơn để không bị giao diện TikTok che
    margin = cfg.get("bottom_margin_vertical", 420) if h > w else cfg["bottom_margin"]
    y = h - int(margin * scale) - line_h * len(lines)
    stroke = max(3, size_px // 11)
    for line in lines:
        lw = font.getlength(line)
        d.text(((w - lw) / 2, y), line, font=font, fill="white",
               stroke_width=stroke, stroke_fill=(20, 20, 20))
        y += line_h
    return img


# ---------- ô số tiền + watermark ----------

def draw_caption(d: ImageDraw.ImageDraw, text: str, size: tuple[int, int], font_path: str) -> None:
    """Chữ lớn giữa màn hình (câu chốt, tiêu đề)."""
    w, h = size
    scale = min(w, h) / 1080
    font = ImageFont.truetype(font_path, int(72 * scale))
    lines = wrap_px(text, font, int(w * 0.8))
    lh = int(72 * scale * 1.3)
    top = (h * 0.80 if h > w else h * 0.42) - lh * len(lines) / 2  # khung dọc: dưới nhân vật
    pad = int(30 * scale)
    widest = max(font.getlength(x) for x in lines)
    d.rounded_rectangle(((w - widest) / 2 - pad, top - pad, (w + widest) / 2 + pad,
                         top + lh * len(lines) + pad), radius=int(24 * scale), fill=(0, 0, 0, 170))
    for k, line in enumerate(lines):
        d.text(((w - font.getlength(line)) / 2, top + k * lh), line, font=font,
               fill=(255, 220, 90), stroke_width=max(3, int(4 * scale)), stroke_fill=(0, 0, 0))


def draw_overlay(label: str, value: str, watermark: str, size: tuple[int, int],
                 cfg: dict, font_path: str, caption: str = "") -> Image.Image:
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    scale = min(w, h) / 1080
    if label or value:
        f_label = ImageFont.truetype(font_path, int(cfg["label_size"] * scale))
        f_value = ImageFont.truetype(font_path, int(cfg["value_size"] * scale))
        pad = int(18 * scale)
        x0 = int(40 * scale)
        y0 = int(h * 0.09) if h > w else int(36 * scale)  # khung dọc: tránh thanh trên của TikTok
        tw = max(f_label.getlength(label or " "), f_value.getlength(value or " "))
        lh = int(cfg["label_size"] * scale * 1.3)
        vh = int(cfg["value_size"] * scale * 1.25)
        box = (x0, y0, x0 + tw + 2 * pad, y0 + lh + vh + 2 * pad)
        d.rounded_rectangle(box, radius=int(10 * scale), fill=(0, 0, 0, 175))
        d.text((x0 + pad, y0 + pad), label, font=f_label, fill=(230, 230, 230))
        d.text((x0 + pad, y0 + pad + lh), value, font=f_value, fill="white")
    if caption:
        draw_caption(d, caption, size, font_path)
    if watermark:
        f_wm = ImageFont.truetype(font_path, int(26 * scale))
        tw = f_wm.getlength(watermark)
        wm_y = h * 0.095 if h > w else h - 50 * scale  # khung dọc: góc trên bên phải
        d.text((w - tw - 30 * scale, wm_y), watermark, font=f_wm,
               fill=(255, 255, 255, 200), stroke_width=2, stroke_fill=(0, 0, 0, 160))
    return img


# ---------- dựng từng cảnh ----------

def render_scene(i: int, image: Path, audio: Path, chunks: list[str], overlay_png: Path,
                 build: Path, channel: dict, font_path: str) -> Path:
    v = channel["video"]
    W, H, fps = v["width"], v["height"], v["fps"]
    pad = channel.get("_story_padding", v.get("scene_padding", 0.35))
    dur = media_duration(audio) + pad
    n = math.ceil(dur * fps)
    Z = channel.get("_story_zoom", v.get("zoom", 1.08))

    # xen kẽ zoom vào / zoom ra cho đỡ nhàm
    z_expr = f"1+({Z}-1)*on/{n}" if i % 2 else f"{Z}-({Z}-1)*on/{n}"
    bg = (f"[0:v]scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
          f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={fps},"
          f"setsar=1[bg]")

    inputs = ["-i", str(image), "-i", str(overlay_png)]
    filters = [bg, "[bg][1:v]overlay=0:0[v0]"]

    # thời gian từng đoạn phụ đề tỉ lệ theo số ký tự
    speech = dur - pad
    total = sum(len(c) for c in chunks)
    t = 0.0
    last = "v0"
    for k, chunk in enumerate(chunks):
        png = build / f"{scene_name(i)}_sub{k}.png"
        draw_subtitle(chunk, (W, H), channel["subtitle"], font_path).save(png)
        inputs += ["-i", str(png)]
        seg = speech * len(chunk) / total
        end = dur if k == len(chunks) - 1 else t + seg
        filters.append(f"[{last}][{k+2}:v]overlay=0:0:enable='between(t,{t:.3f},{end:.3f})'[v{k+1}]")
        last = f"v{k+1}"
        t += seg

    a_idx = len(chunks) + 2
    inputs += ["-i", str(audio)]
    filters.append(f"[{a_idx}:a]aresample=44100,apad[a]")

    out = build / f"{scene_name(i)}.mp4"
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
         "-map", f"[{last}]", "-map", "[a]", "-t", f"{dur:.3f}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-r", str(fps), "-c:a", "aac", "-b:a", "160k", "-ac", "2", str(out)])
    return out


def render(proj: Path, story: dict, channel: dict, start: int = 1, end: int | None = None) -> Path:
    build = proj / "build"
    build.mkdir(exist_ok=True)
    W, H = channel["video"]["width"], channel["video"]["height"]
    sub_font = find_font(channel["subtitle"].get("font", ""))
    ov_font = find_font(channel["overlay"].get("font", ""))
    scenes = story["scenes"]
    end = end or len(scenes)

    if "scene_padding" in story:
        channel = {**channel, "_story_padding": story["scene_padding"]}
    if "zoom" in story:  # 1.0 = ảnh tĩnh, không zoom
        channel = {**channel, "_story_zoom": story["zoom"]}
    label = value = ""
    clips = []
    for i, sc in enumerate(scenes, 1):
        # ô số tiền giữ nguyên cho tới khi cảnh mới đổi; "-" để ẩn
        if sc.get("overlay_value") == "-":
            label = value = ""
        elif sc.get("overlay_label") or sc.get("overlay_value"):
            label = sc.get("overlay_label") or label
            value = sc.get("overlay_value") or value
        if i < start or i > end:
            continue

        image = existing_image(proj / "images", i)
        audio = proj / "audio" / f"{scene_name(i)}.mp3"
        if not image:
            raise SystemExit(f"Thiếu ảnh {scene_name(i)} trong {proj/'images'}")
        if not audio.exists():
            raise SystemExit(f"Thiếu giọng đọc {audio}. Chạy bước voice trước.")

        ov = build / f"{scene_name(i)}_overlay.png"
        draw_overlay(label, value, channel["video"].get("watermark", ""), (W, H),
                     channel["overlay"], ov_font, sc.get("caption", "")).save(ov)
        chunks = split_chunks(sc["narration"], channel["subtitle"]["max_chars_per_chunk"])
        if sc.get("caption"):  # câu đã hiện chữ lớn giữa màn hình thì không lặp ở phụ đề
            chunks = [" "]
        if sc.get("speaker") and story.get("show_speaker", True) and chunks[0].strip():
            chunks[0] = f"{sc['speaker']}: {chunks[0]}"
        print(f"[{i}/{len(scenes)}] dựng cảnh...")
        clips.append(render_scene(i, image, audio, chunks, ov, build, channel, sub_font))

    # nối các cảnh
    lst = build / "concat.txt"
    lst.write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
    joined = build / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])

    final = proj / "final.mp4"
    music = channel["video"].get("music") or ""
    music_path = Path(music) if music else None
    if music_path and not music_path.is_absolute():
        music_path = Path(__file__).resolve().parent.parent / music_path
    if music_path and music_path.exists():
        vol = channel["video"].get("music_volume", 0.12)
        run(["ffmpeg", "-y", "-i", str(joined), "-stream_loop", "-1", "-i", str(music_path),
             "-filter_complex",
             f"[1:a]volume={vol}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]",
             "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
             str(final)])
    else:
        joined.replace(final)
    print(f"\nHOÀN THÀNH: {final}  ({media_duration(final):.0f} giây)")
    return final
