"""波形峰值提取:ffmpeg PCM + struct 分桶(Python 3.13 无 audioop)。"""

import json
import math
import struct
import subprocess
from pathlib import Path


def peaks(video_path: Path, cache_path: Path, buckets_per_s: int = 10) -> list:
    """0-100 整数峰值,长度=时长*buckets_per_s;结果 json 缓存。"""
    video_path, cache_path = Path(video_path), Path(cache_path)
    if cache_path.exists():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
            return data["peaks"]
        except (json.JSONDecodeError, KeyError):
            pass

    sample_rate = 8000
    bucket = max(1, sample_rate // buckets_per_s)
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video_path),
         "-f", "s16le", "-ac", "1", "-ar", str(sample_rate), "pipe:1"],
        capture_output=True,
    )
    pcm = proc.stdout
    out = []
    for start in range(0, len(pcm), bucket * 2):
        chunk = pcm[start:start + bucket * 2]
        n = len(chunk) // 2
        if not n:
            break
        vals = struct.unpack(f"<{n}h", chunk)
        rms = math.sqrt(sum(v * v for v in vals) / n)
        out.append(min(100, int(rms / 327.68)))  # s16 满幅≈32767 → 100
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps({"peaks": out}), encoding="utf-8")
    return out
