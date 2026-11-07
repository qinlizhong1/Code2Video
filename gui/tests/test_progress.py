import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from progress import parse_line


def test_storyboard_chunk():
    assert parse_line("== Storyboard chunk 3 done: 9/55 sections") == {
        "type": "chunk", "done": 9, "total": 55
    }


def test_section_debug():
    assert parse_line("🔧 概率论思想:从直觉到贝叶斯 Debugging section_6 (attempt 2/10)") == {
        "type": "section_debug", "section": "section_6", "attempt": 2, "max": 10
    }


def test_section_done():
    assert parse_line("✅ 概率论思想:从直觉到贝叶斯 section_6 finished") == {
        "type": "section_done", "section": "section_6"
    }


def test_render_ok():
    assert parse_line("✅ section_5 video rendered successfully: /path/Section5Scene.mp4") == {
        "type": "render_ok", "section": "section_5", "path": "/path/Section5Scene.mp4"
    }


def test_voice_done():
    assert parse_line("  section_1: 配音完成 (26.1s)") == {
        "type": "voice_done", "section": "section_1", "seconds": 26.1
    }


def test_video_done():
    assert parse_line("🎉 Video generated success: /path/x.mp4") == {
        "type": "video_done", "path": "/path/x.mp4"
    }


def test_final_done():
    assert parse_line("成片: /path/y.mp4 (133.5s)") == {
        "type": "final_done", "path": "/path/y.mp4"
    }


def test_noise_returns_none():
    assert parse_line("[11/07/26 05:13:43] INFO     HTTP Request: POST") is None
    assert parse_line("Batch 1 completed") is None
