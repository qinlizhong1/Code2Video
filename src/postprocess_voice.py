#!/usr/bin/env python3
"""Add Chinese TTS narration and burned-in subtitles to a generated Code2Video case.

Usage:
    python postprocess_voice.py <case_dir> [--script X.json] [--voice zh-CN-XiaoxiaoNeural]

Line text source priority: --script arg > case_dir/narration_script.json (script-driven
run) > storyboard.json lecture_lines. Per-line TTS audio is silence-trimmed before
timeline assembly so subtitles track actual speech onsets (±50ms).
"""

import argparse
import asyncio
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

GAP_MS = 350
SUB_LINGER_S = 0.3


def ffprobe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def run_ffmpeg(args, **kw):
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + args, check=True, **kw)


def tts_line(text: str, out_path: Path, voice: str) -> None:
    async def _synth():
        import edge_tts
        await edge_tts.Communicate(text, voice).save(str(out_path))
    asyncio.run(_synth())


def _cache_key(text: str, voice: str) -> str:
    return hashlib.sha256((text + voice).encode()).hexdigest()[:16]


def tts_line_cached(text: str, out_path: Path, voice: str, cache_dir: Path = None) -> None:
    if cache_dir is not None:
        cached = Path(cache_dir) / f"{_cache_key(text, voice)}.mp3"
        if cached.exists():
            shutil.copyfile(cached, out_path)
            return
    tts_line(text, out_path, voice)
    if cache_dir is not None:
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out_path, Path(cache_dir) / f"{_cache_key(text, voice)}.mp3")


def trim_silence(seg, silence_thresh=-40, margin_ms=80):
    """edge-tts mp3s carry ~0.2s head / ~0.5s tail silence; measure speech only."""
    from pydub.silence import detect_leading_silence

    start = max(0, detect_leading_silence(seg, silence_threshold=silence_thresh) - margin_ms)
    end = max(0, detect_leading_silence(seg.reverse(), silence_threshold=silence_thresh) - margin_ms)
    trimmed = seg[start:len(seg) - end] if (start + end) < len(seg) else seg
    return trimmed


def build_section_audio(lines, work_dir: Path, voice: str, cache_dir: Path = None):
    """Synthesize lines, trim silence, join with gaps.

    Returns (wav_path, [(start_ms, speech_ms) per line], total_ms).
    """
    from pydub import AudioSegment

    parts = []
    timeline = []
    cursor = 0
    silence = AudioSegment.silent(duration=GAP_MS)
    for i, line in enumerate(lines):
        mp3 = work_dir / f"line_{i}.mp3"
        tts_line_cached(line, mp3, voice, cache_dir=cache_dir)
        seg = trim_silence(AudioSegment.from_file(str(mp3)))
        timeline.append((cursor, len(seg)))
        parts.append(seg)
        cursor += len(seg)
        if i < len(lines) - 1:
            parts.append(silence)
            cursor += GAP_MS
    audio = sum(parts[1:], parts[0]) if parts else AudioSegment.silent(duration=0)
    wav = work_dir / "narration.wav"
    audio.export(str(wav), format="wav")
    return wav, timeline, len(audio)


def find_section_video(case_dir: Path, section_id: str) -> Path:
    scene = f"{section_id.title().replace('_', '')}Scene.mp4"
    for quality in ("480p15", "720p30", "1080p60"):
        p = case_dir / "media" / "videos" / section_id / quality / scene
        if p.exists():
            return p
    raise FileNotFoundError(f"video for {section_id} not found under {case_dir}/media/videos")


def process_section(case_dir: Path, section: dict, lines: list, voice: str, work_root: Path, cache_dir: Path = None):
    """Returns (voiced_mp4_path, srt_entries, final_duration_s)."""
    from pydub import AudioSegment

    sid = section["id"]
    video = find_section_video(case_dir, sid)
    work = work_root / sid
    work.mkdir(parents=True, exist_ok=True)

    wav, timeline, audio_ms = build_section_audio(lines, work, voice, cache_dir=cache_dir)
    video_s = ffprobe_duration(video)
    audio_s = audio_ms / 1000.0

    voiced = work / "voiced.mp4"
    if audio_s > video_s + 0.05:
        freeze = audio_s - video_s
        run_ffmpeg(["-i", str(video),
                    "-vf", f"tpad=stop_mode=clone:stop_duration={freeze:.3f},format=yuv420p",
                    "-r", "15", "-c:v", "libx264", "-an", str(work / "extended.mp4")])
        video_src = work / "extended.mp4"
    else:
        video_src = video

    if audio_s < video_s - 0.05:
        padded = AudioSegment.silent(duration=int(video_s * 1000), frame_rate=24000)
        padded = padded.overlay(AudioSegment.from_file(str(wav)).set_frame_rate(24000))
        wav = work / "narration_padded.wav"
        padded.export(str(wav), format="wav")

    run_ffmpeg(["-i", str(video_src), "-i", str(wav),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                str(voiced)])

    final_s = ffprobe_duration(voiced)
    entries = []
    for i, (start_ms, speech_ms) in enumerate(timeline):
        start = start_ms / 1000.0
        end = start + speech_ms / 1000.0 + SUB_LINGER_S
        if i + 1 < len(timeline):
            end = min(end, timeline[i + 1][0] / 1000.0 - 0.05)
        entries.append([start, min(end, final_s), lines[i]])
    return voiced, entries, final_s


def fmt_ts(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, rem = divmod(ms, 3600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def load_line_sources(case_dir: Path, script_arg: str):
    path = Path(script_arg) if script_arg else case_dir / "narration_script.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        print(f"📜 讲稿来源: {path}")
        return {s["id"]: s["lines"] for s in data["sections"]}
    print("📜 讲稿来源: storyboard.json lecture_lines(未找到讲稿文件)")
    sb = json.loads((case_dir / "storyboard.json").read_text(encoding="utf-8"))
    return {s["id"]: s["lecture_lines"] for s in sb["sections"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case_dir", type=Path)
    ap.add_argument("--script", default=None, help="narration script JSON (default: case_dir/narration_script.json)")
    ap.add_argument("--voice", default="zh-CN-XiaoxiaoNeural")
    ap.add_argument("--subtitle-font", default="PingFang SC")
    ap.add_argument("--tts-cache", type=Path, default=None, help="shared per-line TTS cache dir (keyed by text+voice)")
    args = ap.parse_args()

    case_dir = args.case_dir.resolve()
    storyboard = json.loads((case_dir / "storyboard.json").read_text(encoding="utf-8"))
    sections = storyboard["sections"]
    topic = json.loads((case_dir / "outline.json").read_text(encoding="utf-8"))["topic"]
    line_sources = load_line_sources(case_dir, args.script)
    work_root = case_dir / "voice_work"
    work_root.mkdir(exist_ok=True)

    all_entries = []
    voiced_paths = []
    offset = 0.0
    for section in sections:
        lines = line_sources.get(section["id"]) or section.get("lecture_lines", [])
        voiced, entries, final_s = process_section(case_dir, section, lines, args.voice, work_root, cache_dir=args.tts_cache)
        voiced_paths.append(voiced)
        for start, end, text in entries:
            all_entries.append((offset + start, offset + end, text))
        offset += final_s
        print(f"  {section['id']}: 配音完成 ({final_s:.1f}s)")

    concat_list = work_root / "list.txt"
    concat_list.write_text("".join(f"file '{p}'\n" for p in voiced_paths))
    merged = work_root / "merged_voiced.mp4"
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(concat_list),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(merged)])

    out_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in topic)
    srt_path = case_dir / f"{out_name}.zh.srt"
    with srt_path.open("w", encoding="utf-8") as f:
        for i, (start, end, text) in enumerate(all_entries, 1):
            f.write(f"{i}\n{fmt_ts(start)} --> {fmt_ts(end)}\n{text}\n\n")

    final = case_dir / f"{out_name}_voiced_subbed.mp4"
    style = (f"FontName={args.subtitle_font},FontSize=16,PrimaryColour=&H00FFFFFF,"
             "OutlineColour=&H00000000,BorderStyle=1,Outline=1,Shadow=0,MarginV=18")
    run_ffmpeg(["-i", str(merged),
                "-vf", f"subtitles={srt_path}:fontsdir=/System/Library/Fonts:force_style='{style}'",
                "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "copy", str(final)])

    print(f"\n字幕: {srt_path}")
    print(f"成片: {final} ({ffprobe_duration(final):.1f}s)")


if __name__ == "__main__":
    sys.exit(main())
