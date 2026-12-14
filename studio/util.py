"""Hàm dùng chung: đọc cấu hình, tìm font, chạy ffmpeg."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FONT_CANDIDATES = [
    # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSans-Bold.ttf",
    # Windows
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    # macOS
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]


def load_env() -> None:
    """Đọc file .env (nếu có) vào biến môi trường, không cần thư viện ngoài."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if v.strip() and not os.environ.get(k.strip()):
            os.environ[k.strip()] = v.strip()


def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_json(path: Path, data: dict) -> None:
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_channel() -> dict:
    return load_json(ROOT / "channel.json")


def find_font(preferred: str = "") -> str:
    for p in ([preferred] if preferred else []) + FONT_CANDIDATES + [str(ROOT / "assets" / "font.ttf")]:
        if p and Path(p).exists():
            return p
    raise SystemExit(
        "Không tìm thấy font hỗ trợ tiếng Việt. Hãy đặt một file .ttf vào assets/font.ttf "
        "hoặc khai báo đường dẫn trong channel.json (subtitle.font)."
    )


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:60] or "truyen"


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise SystemExit(f"Chưa cài {tool}. Xem hướng dẫn cài ffmpeg trong README.md.")


def run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("Lệnh lỗi:\n" + " ".join(cmd) + "\n\n" + proc.stderr[-3000:])


def media_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def scene_name(i: int) -> str:
    return f"scene_{i:03d}"


def project_dir(story_path: Path) -> Path:
    """Mỗi câu chuyện có một thư mục riêng trong projects/<tên>/."""
    story_path = Path(story_path)
    if story_path.parent.parent.name == "projects":
        return story_path.parent
    data = load_json(story_path)
    d = ROOT / "projects" / slugify(data.get("title", story_path.stem))
    d.mkdir(parents=True, exist_ok=True)
    target = d / "story.json"
    if not target.exists():
        shutil.copy(story_path, target)
    return d
