#!/usr/bin/env python3
"""
yt_transcript.py — 把 YouTube 影片連結轉成逐字稿。

用法：
    python yt_transcript.py "https://youtu.be/xxxx"
    python yt_transcript.py "https://www.youtube.com/watch?v=xxxx" --whisper
    python yt_transcript.py URL --lang zh-TW en --out ./transcripts

流程：
    1. 先抓 YouTube 現有字幕（手動字幕優先，再退到自動字幕）。
    2. 抓不到字幕時，若加了 --whisper（或字幕完全不存在），
       會用 yt-dlp 下載音訊，再用 faster-whisper 做語音辨識。

輸出：
    <out>/<video_id>.txt   純文字逐字稿
    <out>/<video_id>.srt   帶時間戳的字幕檔

安裝：
    pip install -r requirements.txt
    （Whisper 路線另需 ffmpeg，請先安裝到系統 PATH）
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

DEFAULT_LANGS = ["zh-TW", "zh-Hant", "zh", "zh-Hans", "en"]


def video_id_from_url(url: str) -> str:
    patterns = [
        r"(?:v=|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})",
        r"youtu\.be/([A-Za-z0-9_-]{11})",
        r"^([A-Za-z0-9_-]{11})$",
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    sys.exit(f"無法從連結解析出影片 ID：{url}")


def fmt_ts(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_outputs(segments: list[dict], out_dir: Path, vid: str, source: str) -> None:
    """segments: [{'start': float, 'duration': float, 'text': str}, ...]"""
    out_dir.mkdir(parents=True, exist_ok=True)
    txt = out_dir / f"{vid}.txt"
    srt = out_dir / f"{vid}.srt"

    with txt.open("w", encoding="utf-8") as f:
        f.write(f"# https://youtu.be/{vid}\n# 來源：{source}\n\n")
        for seg in segments:
            line = seg["text"].replace("\n", " ").strip()
            if line:
                f.write(line + "\n")

    with srt.open("w", encoding="utf-8") as f:
        for i, seg in enumerate(segments, 1):
            start = seg["start"]
            end = start + (seg.get("duration") or 2)
            f.write(f"{i}\n{fmt_ts(start)} --> {fmt_ts(end)}\n{seg['text'].strip()}\n\n")

    print(f"完成：{txt}\n      {srt}")


# ---------- 路線 1：抓 YouTube 現有字幕 ----------
def fetch_captions(vid: str, langs: list[str]) -> tuple[list[dict], str] | None:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        from youtube_transcript_api._errors import (
            NoTranscriptFound,
            TranscriptsDisabled,
        )
    except ImportError:
        sys.exit("缺少套件，請先執行：pip install youtube-transcript-api")

    api = YouTubeTranscriptApi()
    try:
        listing = api.list(vid)
    except TranscriptsDisabled:
        print("此影片已關閉字幕。")
        return None
    except Exception as e:  # IP 被擋、影片不存在等
        print(f"無法取得字幕清單：{type(e).__name__}: {str(e).splitlines()[0]}")
        return None

    chosen = None
    try:
        chosen = listing.find_manually_created_transcript(langs)
        kind = "手動字幕"
    except NoTranscriptFound:
        try:
            chosen = listing.find_generated_transcript(langs)
            kind = "自動字幕"
        except NoTranscriptFound:
            # 任何語言都好，之後再翻譯
            for t in listing:
                chosen = t
                kind = "自動字幕" if t.is_generated else "手動字幕"
                break

    if chosen is None:
        print("此影片沒有任何字幕軌。")
        return None

    if chosen.language_code not in langs and chosen.is_translatable:
        try:
            chosen = chosen.translate(langs[0])
            kind += f"（由 {chosen.language_code} 翻譯為 {langs[0]}）"
        except Exception:
            pass

    fetched = chosen.fetch()
    segments = [
        {"start": s.start, "duration": s.duration, "text": s.text}
        for s in fetched.snippets
    ]
    return segments, f"YouTube {kind}，語言 {chosen.language_code}"


# ---------- 路線 2：下載音訊 + Whisper ----------
def whisper_transcribe(vid: str, work_dir: Path, model_size: str, lang: str | None):
    try:
        import yt_dlp
    except ImportError:
        sys.exit("缺少套件，請先執行：pip install yt-dlp")
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("缺少套件，請先執行：pip install faster-whisper")

    work_dir.mkdir(parents=True, exist_ok=True)
    audio_path = work_dir / f"{vid}.m4a"
    if not audio_path.exists():
        print("下載音訊中…")
        opts = {
            "format": "bestaudio[ext=m4a]/bestaudio/best",
            "outtmpl": str(work_dir / f"{vid}.%(ext)s"),
            "quiet": True,
            "no_warnings": True,
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "m4a"}],
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([f"https://www.youtube.com/watch?v={vid}"])

    print(f"載入 Whisper 模型（{model_size}）並辨識中，可能需要幾分鐘…")
    model = WhisperModel(model_size, device="auto", compute_type="auto")
    segs, info = model.transcribe(
        str(audio_path),
        language=lang,
        vad_filter=True,
        initial_prompt="以下是繁體中文的逐字稿。" if (lang or "").startswith("zh") else None,
    )
    segments = [
        {"start": s.start, "duration": s.end - s.start, "text": s.text}
        for s in segs
    ]
    return segments, f"faster-whisper {model_size}，偵測語言 {info.language}"


def main() -> None:
    ap = argparse.ArgumentParser(description="YouTube 連結 → 逐字稿")
    ap.add_argument("url", help="YouTube 影片連結或 11 碼影片 ID")
    ap.add_argument("--lang", nargs="+", default=DEFAULT_LANGS,
                    help=f"字幕語言優先順序，預設 {' '.join(DEFAULT_LANGS)}")
    ap.add_argument("--out", default="transcripts", help="輸出資料夾")
    ap.add_argument("--whisper", action="store_true",
                    help="略過 YouTube 字幕，直接用 Whisper 做語音辨識")
    ap.add_argument("--model", default="medium",
                    help="Whisper 模型大小：tiny/base/small/medium/large-v3（預設 medium）")
    ap.add_argument("--whisper-lang", default=None,
                    help="指定語音語言，例如 zh；不給則自動偵測")
    args = ap.parse_args()

    vid = video_id_from_url(args.url)
    out_dir = Path(args.out)

    result = None
    if not args.whisper:
        result = fetch_captions(vid, args.lang)
        if result is None:
            print("改用 Whisper 語音辨識…")

    if result is None:
        result = whisper_transcribe(vid, out_dir / "_audio", args.model, args.whisper_lang)

    segments, source = result
    write_outputs(segments, out_dir, vid, source)


if __name__ == "__main__":
    main()
