"""Dòng lệnh:

  python -m studio story "Chủ đề..." --scenes 60     # Claude viết kịch bản -> stories/<ten>.json
  python -m studio images stories/<ten>.json         # tạo ảnh
  python -m studio voice  stories/<ten>.json         # tạo giọng đọc
  python -m studio render stories/<ten>.json         # dựng video
  python -m studio all    stories/<ten>.json         # chạy cả 3 bước trên
"""
from __future__ import annotations

import argparse
from pathlib import Path

from .util import load_channel, load_env, load_json, project_dir, require_ffmpeg


def main() -> None:
    load_env()
    p = argparse.ArgumentParser(prog="python -m studio", description="Xưởng làm video kể chuyện")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("story", help="viết kịch bản bằng Claude")
    s.add_argument("topic")
    s.add_argument("--scenes", type=int, default=60, help="số cảnh (~6 giây/cảnh)")

    for name in ("images", "voice", "render", "all"):
        c = sub.add_parser(name)
        c.add_argument("story", type=Path, help="file kịch bản .json hoặc thư mục projects/<ten>")
        c.add_argument("--image-provider", help="placeholder | manual | openai | gemini")
        c.add_argument("--voice-provider", help="edge | silent")
        c.add_argument("--redo", action="store_true", help="tạo lại kể cả khi đã có file")
        c.add_argument("--from", dest="start", type=int, default=1, help="dựng từ cảnh số")
        c.add_argument("--to", dest="end", type=int, help="dựng tới cảnh số")

    a = p.parse_args()

    if a.cmd == "story":
        from .story import generate_story
        generate_story(a.topic, a.scenes)
        return

    require_ffmpeg()
    path = a.story / "story.json" if a.story.is_dir() else a.story
    proj = project_dir(path)
    story = load_json(proj / "story.json")
    channel = load_channel()
    print(f"Dự án: {proj}")

    if a.cmd in ("images", "all"):
        from .images import make_images
        make_images(proj, story, channel, a.image_provider, only_missing=not a.redo)
    if a.cmd in ("voice", "all"):
        from .voice import make_voice
        make_voice(proj, story, channel, a.voice_provider, only_missing=not a.redo)
    if a.cmd in ("render", "all"):
        from .render import render
        render(proj, story, channel, a.start, a.end)


if __name__ == "__main__":
    main()
