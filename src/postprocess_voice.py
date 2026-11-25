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

from timeline import record_audio_actual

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
    return trim_silence_timed(seg, silence_thresh, margin_ms)[0]


def trim_silence_timed(seg, silence_thresh=-40, margin_ms=80):
    """同 trim_silence,但额外返回头部裁剪毫秒数(词级时间戳补偿用)。"""
    from pydub.silence import detect_leading_silence

    start = max(0, detect_leading_silence(seg, silence_threshold=silence_thresh) - margin_ms)
    end = max(0, detect_leading_silence(seg.reverse(), silence_threshold=silence_thresh) - margin_ms)
    trimmed = seg[start:len(seg) - end] if (start + end) < len(seg) else seg
    return trimmed, start


def compensate_words(words: list, head_ms: float) -> list:
    """把 edge-tts 词边界(相对合成起点)平移到裁剪后的语音时间轴。"""
    shift = head_ms / 1000.0
    return [{"t": w["t"], "s": max(0.0, round(w["s"] - shift, 3)),
             "e": max(0.0, round(w["e"] - shift, 3))} for w in words]


def tts_line_words(text: str, voice: str, out_path: Path, cache_dir: Path = None) -> list:
    """合成一行并返回词级时间戳 [{"t","s","e"}](相对合成起点,未做裁剪补偿)。

    与 tts_line_cached 共用 mp3 键;词表缓存为同键 .words.json。
    """
    key = _cache_key(text, voice)
    words_path = Path(cache_dir) / f"{key}.words.json" if cache_dir else None

    def _cached():
        if cache_dir is None:
            return None
        mp3 = Path(cache_dir) / f"{key}.mp3"
        if mp3.exists() and words_path.exists():
            shutil.copyfile(mp3, out_path)
            return json.loads(words_path.read_text(encoding="utf-8"))
        if mp3.exists():
            # 老缓存只有音频:命中音频不重合成,词级降级为空(可选增强)
            shutil.copyfile(mp3, out_path)
            return []
        return None

    hit = _cached()
    if hit is not None:
        return hit

    async def _synth():
        import edge_tts
        # 7.3.1 默认 SentenceBoundary;词级必须显式开。chunk 为 dict,
        # WordBoundary 的 offset/duration 单位是 100ns。
        words, buf = [], bytearray()
        async for chunk in edge_tts.Communicate(text, voice, boundary="WordBoundary").stream():
            if chunk["type"] == "audio":
                buf.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"t": chunk["text"],
                              "s": round(chunk["offset"] / 1e7, 3),
                              "e": round((chunk["offset"] + chunk["duration"]) / 1e7, 3)})
        Path(out_path).write_bytes(bytes(buf))
        return words

    words = asyncio.run(_synth())
    if cache_dir is not None:
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out_path, Path(cache_dir) / f"{key}.mp3")
        words_path.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return words


def build_section_audio(lines, work_dir: Path, voice: str, cache_dir: Path = None):
    """Synthesize lines, trim silence, join with gaps.

    Returns (wav_path, [(start_ms, speech_ms) per line], total_ms, words_per_line).
    """
    from pydub import AudioSegment

    parts = []
    timeline = []
    words_all = []
    cursor = 0
    silence = AudioSegment.silent(duration=GAP_MS)
    for i, line in enumerate(lines):
        mp3 = work_dir / f"line_{i}.mp3"
        raw_words = tts_line_words(line, voice, mp3, cache_dir=cache_dir)
        seg, head_ms = trim_silence_timed(AudioSegment.from_file(str(mp3)))
        timeline.append((cursor, len(seg)))
        words_all.append(compensate_words(raw_words, head_ms))
        parts.append(seg)
        cursor += len(seg)
        if i < len(lines) - 1:
            parts.append(silence)
            cursor += GAP_MS
    audio = sum(parts[1:], parts[0]) if parts else AudioSegment.silent(duration=0)
    wav = work_dir / "narration.wav"
    audio.export(str(wav), format="wav")
    return wav, timeline, len(audio), words_all


def find_section_video(case_dir: Path, section_id: str) -> Path:
    scene = f"{section_id.title().replace('_', '')}Scene.mp4"
    # 三引擎锁 15fps,真实目录是 720p15/1080p15;旧 30/60 帧目录仅作历史兜底
    for quality in ("1080p15", "720p15", "1080p60", "720p30", "480p15"):
        p = case_dir / "media" / "videos" / section_id / quality / scene
        if p.exists():
            return p
    # Critic 优化会把正片 rename 进 optimized_videos/(管线内存知情,独立进程只认磁盘)——兜底
    optimized = case_dir / "optimized_videos" / f"{section_id}_optimized.mp4"
    if optimized.exists():
        return optimized
    raise FileNotFoundError(f"video for {section_id} not found under {case_dir}/media/videos")


def process_section(case_dir: Path, section: dict, lines: list, voice: str, work_root: Path, cache_dir: Path = None):
    """Returns (voiced_mp4_path, srt_entries, final_duration_s, words_per_line)."""
    from pydub import AudioSegment

    sid = section["id"]
    video = find_section_video(case_dir, sid)
    work = work_root / sid
    work.mkdir(parents=True, exist_ok=True)

    wav, timeline, audio_ms, words = build_section_audio(lines, work, voice, cache_dir=cache_dir)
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
    return voiced, entries, final_s, words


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
        voiced, entries, final_s, words = process_section(case_dir, section, lines, args.voice, work_root, cache_dir=args.tts_cache)
        if not record_audio_actual(case_dir / "timeline.json", section["id"],
                                   [(e[0], e[1]) for e in entries], final_s, words=words):
            print(f"  {section['id']}: timeline 无此节,跳过 audio_actual 回写")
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
