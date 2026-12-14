"""Đọc lời kể thành giọng nói cho từng cảnh.

provider:
  gemini  - Gemini TTS, giọng rất tự nhiên, có gói miễn phí (cần GEMINI_API_KEY).
            Mỗi nhân vật (trường "speaker") có giọng riêng (story "voices" / channel "speaker_voices").
            Hết lượt miễn phí ở một model thì tự chuyển sang model TTS khác.
            Tùy chọn "gemini_batch": true = đọc nhiều cảnh một lần rồi tự cắt (tiết kiệm lượt,
            nhưng điểm cắt đôi khi lệch).
  edge    - Microsoft Edge TTS, miễn phí, giọng Việt tự nhiên (cần internet)
  silent  - không đọc, tạo khoảng lặng theo độ dài câu (để thử nhanh)
"""
from __future__ import annotations

import asyncio
import re
import subprocess
from pathlib import Path

from .util import media_duration, run, scene_name

BATCH_CHARS = 1800  # số ký tự tối đa mỗi lần gọi Gemini (khi bật "gemini_batch")


def _silent(text: str, out: Path) -> None:
    seconds = max(2.0, len(text) / 15)  # ~15 ký tự/giây ~ tốc độ đọc
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
         "-t", f"{seconds:.2f}", "-q:a", "9", "-acodec", "libmp3lame", str(out)])


async def _edge(text: str, out: Path, voice: str, rate: str) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(out))


# ---------- Gemini: đọc theo lô rồi cắt ----------

def _silences(wav: Path) -> list[tuple[float, float]]:
    err = subprocess.run(["ffmpeg", "-i", str(wav), "-af", "silencedetect=noise=-40dB:d=0.2",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return list(zip(starts, ends))


def _cut_points(wav: Path, texts: list[str]) -> list[float]:
    """Chọn N-1 khoảng lặng làm điểm cắt sao cho độ dài từng cảnh khớp nhất với số ký tự
    (quy hoạch động), ưu tiên khoảng lặng dài (thường là chỗ chuyển câu/người nói)."""
    n = len(texts)
    if n == 1:
        return []
    total = media_duration(wav)
    cands = [((s + e) / 2, e - s) for s, e in _silences(wav) if 0.3 < (s + e) / 2 < total - 0.3]
    weights = [len(t) + 8 for t in texts]  # +8: mỗi câu có chút thời gian lấy hơi
    rate = total / sum(weights)
    exp = [w * rate for w in weights]
    if len(cands) < n - 1:  # không đủ khoảng lặng: cắt theo tỉ lệ
        acc, cuts = 0.0, []
        for e in exp[:-1]:
            acc += e
            cuts.append(acc)
        return cuts

    def seg_cost(dur: float, k: int) -> float:
        return ((dur - exp[k]) / exp[k]) ** 2

    def gap_bonus(length: float) -> float:
        return 0.6 * min(length, 1.0)

    INF = float("inf")
    m = len(cands)
    # dp[k][j]: cắt thứ k (0-based) đặt tại ứng viên j
    dp = [[INF] * m for _ in range(n - 1)]
    back = [[-1] * m for _ in range(n - 1)]
    for j, (t, g) in enumerate(cands):
        dp[0][j] = seg_cost(t, 0) - gap_bonus(g)
    for k in range(1, n - 1):
        for j in range(k, m):
            t, g = cands[j]
            best, arg = INF, -1
            for i in range(k - 1, j):
                if dp[k - 1][i] == INF:
                    continue
                c = dp[k - 1][i] + seg_cost(t - cands[i][0], k)
                if c < best:
                    best, arg = c, i
            if arg >= 0:
                dp[k][j] = best - gap_bonus(g)
                back[k][j] = arg
    best, arg = INF, -1
    for j in range(n - 2, m):
        if dp[n - 2][j] < INF:
            c = dp[n - 2][j] + seg_cost(total - cands[j][0], n - 1)
            if c < best:
                best, arg = c, j
    idx = [arg]
    for k in range(n - 2, 0, -1):
        idx.append(back[k][idx[-1]])
    return [cands[j][0] for j in reversed(idx)]


def _trim_to_mp3(src: Path, out: Path, start: float, end: float | None) -> None:
    cmd = ["ffmpeg", "-y", "-i", str(src), "-ss", f"{start:.3f}"]
    if end is not None:
        cmd += ["-to", f"{end:.3f}"]
    cmd += ["-af", "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                   "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                   "apad=pad_dur=0.05",
            "-ar", "44100", "-b:a", "160k", str(out)]
    run(cmd)


def _gemini_batches(scenes: list[tuple[int, dict]], audio_dir: Path, cfg: dict,
                    story: dict) -> None:
    from .gemini import tts

    voices = {**cfg.get("speaker_voices", {}), **story.get("voices", {})}
    speakers = [s for s in dict.fromkeys(sc.get("speaker", "") for _, sc in scenes) if s]
    batch_mode = cfg.get("gemini_batch", False)
    multi = batch_mode and len(speakers) == 2
    labels = {spk: f"Speaker{n+1}" for n, spk in enumerate(speakers)} if multi else {}

    if not batch_mode or len(speakers) > 2:
        # mặc định: mỗi cảnh một lần gọi -> câu luôn khớp cảnh, giọng đúng nhân vật
        batches = [[item] for item in scenes]
    else:
        batches: list[list[tuple[int, dict]]] = [[]]
        for item in scenes:
            size = sum(len(sc["narration"]) for _, sc in batches[-1])
            if batches[-1] and size + len(item[1]["narration"]) > BATCH_CHARS:
                batches.append([])
            batches[-1].append(item)

    default_voice = cfg.get("gemini_voice", "Charon")
    for b, batch in enumerate(batches, 1):
        first, last = batch[0][0], batch[-1][0]
        print(f"  Gemini đọc cảnh {first}–{last} (lô {b}/{len(batches)})...")
        if multi:
            text = "\n".join(f"{labels[sc['speaker']]}: {sc['narration']}" for _, sc in batch)
            voice: str | dict = {labels[s]: voices.get(s, default_voice) for s in speakers}
            style = story.get("voice_style") or cfg.get("gemini_dialogue_style",
                            "TTS the following Vietnamese conversation naturally, "
                            "with a short pause between each line:")
        else:
            spk = batch[0][1].get("speaker", "")
            text = "\n\n".join(sc["narration"] for _, sc in batch)
            voice = voices.get(spk, default_voice)
            style = (story.get("speaker_styles", {}).get(spk) or story.get("voice_style")
                     or cfg.get("gemini_style", ""))
            if len(batch) > 1:
                style = (style + " Pause briefly between paragraphs.").strip()
        # giữ file gốc của lô: xóa scene_XXX.mp3 rồi chạy lại là cắt lại, không tốn lượt đọc
        wav = audio_dir / f"_batch_{first:03d}_{last:03d}.wav"
        if not wav.exists():
            wav.write_bytes(tts(text, voice, cfg.get("gemini_model", ""), style))

        cuts = _cut_points(wav, [sc["narration"] for _, sc in batch])
        bounds = [0.0] + cuts
        for k, (i, _sc) in enumerate(batch):
            end = cuts[k] if k < len(cuts) else None
            _trim_to_mp3(wav, audio_dir / f"{scene_name(i)}.mp3", bounds[k], end)


def make_voice(proj: Path, story: dict, channel: dict, provider: str | None = None,
               only_missing: bool = True) -> None:
    cfg = channel["voice"]
    provider = provider or cfg["provider"]
    audio_dir = proj / "audio"
    audio_dir.mkdir(exist_ok=True)
    todo = [(i, sc) for i, sc in enumerate(story["scenes"], 1)
            if not (only_missing and (audio_dir / f"{scene_name(i)}.mp3").exists())]
    if not todo:
        print("Giọng đọc đã đủ.")
        return

    if provider == "gemini":
        _gemini_batches(todo, audio_dir, cfg, story)
    else:
        for i, sc in todo:
            out = audio_dir / f"{scene_name(i)}.mp3"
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
