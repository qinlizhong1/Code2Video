"""词级时间戳:偏移补偿/缓存回读/回写 timeline;音频合成本身走 slow 真网测试。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "src"))

from postprocess_voice import compensate_words, trim_silence_timed
from timeline import merge_scene, record_audio_actual, scene_entry


def _seg_with_head(head_ms, total_ms=2000):
    from pydub import AudioSegment
    from pydub.generators import Sine
    tone = Sine(440).to_audio_segment(duration=total_ms - head_ms).apply_gain(-6)
    return AudioSegment.silent(duration=head_ms) + tone


def test_trim_silence_timed_reports_head():
    seg, head_ms = trim_silence_timed(_seg_with_head(300))
    assert abs(head_ms - (300 - 80)) <= 60      # margin 80ms
    assert abs(len(seg) - (2000 - 300)) <= 120  # 尾部无静音


def test_compensate_words_shifts_by_head():
    words = [{"t": "CPU", "s": 0.25, "e": 0.5}]
    out = compensate_words(words, head_ms=220)
    assert abs(out[0]["s"] - 0.03) < 0.01 and out[0]["t"] == "CPU"


def test_record_audio_actual_writes_words(tmp_path):
    p = tmp_path / "timeline.json"
    merge_scene(p, "manim", 15, scene_entry("s1", "t", ["a"], [30], 39))
    record_audio_actual(p, "s1", [(0.0, 2.0)], 2.2,
                        words=[[{"t": "a", "s": 0.1, "e": 1.9}]])
    assert json.loads(p.read_text(encoding="utf-8"))["scenes"][0]["words"][0][0]["t"] == "a"


@pytest.mark.slow
def test_tts_line_words_real(tmp_path):
    from postprocess_voice import tts_line_words
    out = tmp_path / "w.mp3"
    words = tts_line_words("CPU 首先检查 L1 Cache", "zh-CN-XiaoxiaoNeural", out)
    assert out.exists() and out.stat().st_size > 2000
    texts = [w["t"] for w in words]
    assert any("CPU" in t or t == "CPU" for t in texts), words
    assert all(w["e"] > w["s"] >= 0 for w in words)
    # 二次调用走词表缓存,结果一致
    a = tts_line_words("CPU 首先检查 L1 Cache", "zh-CN-XiaoxiaoNeural", tmp_path / "w2.mp3",
                       cache_dir=tmp_path)
    b = tts_line_words("CPU 首先检查 L1 Cache", "zh-CN-XiaoxiaoNeural", tmp_path / "w3.mp3",
                       cache_dir=tmp_path)
    assert a == b
